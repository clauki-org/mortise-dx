# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Dòng giám sát trợ lý (ADR 0091): mỗi lượt gọi hỏi văn bản, hỏi dữ liệu hay soạn bản nháp một dòng trong
# platform.assistant_runs, gồm loại trợ lý, kết quả, mã lý do, mô hình và thời gian. Không có câu hỏi, câu trả
# lời, câu truy vấn hay dữ liệu đã đọc: mã lý do suy từ cấu trúc của kết quả, không chép chữ của lý do, vì lý
# do có thể mang nội dung (lỗi của bước kiểm, lý do của guard). main.py và draft_routes.py gắn `monitored` lên
# từng route; route giữ nguyên, nhật ký câu hỏi (journal.py) vẫn là dấu vết bắt buộc.

import functools
import logging
import time
from collections.abc import Callable
from typing import Literal

from . import data_run, journal, pipeline
from .config import settings
from .draft_schemas import PackageDraft
from .errors import Denied
from .retrieval import Caller
from .schemas import Answer, DataAnswer

log = logging.getLogger("assistant.runs")

Kind = Literal["documents", "data", "drafts"]

INSERT_RUN = """
INSERT INTO platform.assistant_runs
    (tenant_id, asked_by, kind, outcome, reason_code, model, model_provider, duration_ms)
VALUES (:tenant, :sub, :kind, :outcome, :reason_code, :model, :model_provider, :duration_ms)
"""

# Lỗi phía máy chủ theo mã HTTP; chữ của lỗi không vào dòng.
_ERROR_CODES = {502: "upstream_error", 503: "unavailable", 504: "timeout"}
_DRAFT_RESULTS = {
    "drafted": ("answered", None),
    "partial": ("answered", "partial_draft"),
    "invalid": ("refused", "invalid_draft"),
    "refused": ("refused", "model_declined"),
}


def classify(result: Answer | DataAnswer | PackageDraft) -> tuple[str, str | None]:
    """Kết quả và mã lý do của một lượt đã trả lời hay từ chối."""
    if isinstance(result, PackageDraft):
        return _DRAFT_RESULTS[result.outcome]
    if isinstance(result, Answer):
        if result.outcome == "answered":
            return "answered", None
        # Không gọi mô hình thì chỉ có thể là không tìm thấy đoạn đủ gần (pipeline.ask).
        if result.model is None:
            return "refused", "no_evidence"
        return "refused", "model_declined" if result.reason == pipeline.DECLINED else "unverified"
    if result.outcome == "data":
        return "answered", None
    if result.refused_by == "rules":
        # Bộ luật của ADR 0084: một mã cho mỗi loại lời từ chối, vì ba loại cần ba việc khác nhau: K1 là câu
        # hỏi chưa rõ (người hỏi bấm nút), K2 là ngoài quyền (đúng như mong đợi hay quyền khai thiếu), K3 là
        # câu chưa hỗ trợ (người viết gói bổ sung lớp ngữ nghĩa). Mã luật chi tiết nằm ở nhật ký câu hỏi.
        kind = result.decision.kind if result.decision else ""
        return "refused", f"rules_{kind.lower()}" if kind in ("K1", "K2", "K3") else "rules_k3"
    if result.refused_by is not None:
        return "refused", "model_declined" if result.refused_by == "model" else result.refused_by
    # Câu mẫu (data_run.answer) không có refused_by: Hasura từ chối có lý do chung, còn lại là guard.
    return "refused", "hasura" if result.reason == data_run.HASURA_REFUSED else "guard"


def error_code(status: int) -> str:
    return _ERROR_CODES.get(status, "unexpected")


def record(
    caller: Caller, kind: Kind, uses_model: bool, duration_ms: int, outcome: str, code: str | None
) -> None:
    """Ghi một dòng giám sát; lỗi ghi chỉ vào log, không đổi phản hồi của người hỏi."""
    params = {
        "tenant": caller.tenant,
        "sub": caller.sub,
        "kind": kind,
        "outcome": outcome,
        "reason_code": code,
        # Mô hình theo cấu hình như nhật ký câu hỏi; câu mẫu của hỏi dữ liệu không qua mô hình nên để trống.
        "model": settings.model if uses_model else None,
        "model_provider": settings.llm_provider if uses_model else None,
        "duration_ms": duration_ms,
    }
    try:
        journal.write(caller, params, INSERT_RUN)
    except Denied as error:
        # Nhật ký câu hỏi đã ghi lượt này (hay đã chặn câu trả lời); dòng giám sát chỉ là số thống kê,
        # thiếu một dòng thì số đếm lệch một, không đáng để người hỏi mất câu trả lời.
        log.warning("Không ghi được dòng giám sát trợ lý: %s", error.reason)


def monitored(kind: Kind, uses_model: bool = True) -> Callable:
    """Gắn lên một route của trợ lý: ghi một dòng giám sát cho lượt trả về hay lỗi phía máy chủ.

    Lỗi đầu vào (4xx) không ghi, cùng cách với nhật ký câu hỏi: đó không phải lượt trợ lý đã xử lý."""

    def wrap(route: Callable) -> Callable:
        @functools.wraps(route)
        def run(*args, **kwargs):
            caller: Caller = kwargs["caller"]
            started = time.monotonic()
            try:
                result = route(*args, **kwargs)
            except Denied as error:
                status = error.status
                if status >= 500:
                    _safely(caller, kind, uses_model, started, lambda: ("error", error_code(status)))
                raise
            _safely(caller, kind, uses_model, started, lambda: classify(result))
            return result

        return run

    return wrap


def _safely(caller: Caller, kind: Kind, uses_model: bool, started: float, outcome: Callable) -> None:
    # Câu trả lời đã có và đã vào nhật ký câu hỏi: kết quả lạ (classify chưa biết) hay lỗi ghi bất kỳ chỉ vào
    # log, không đổi phản hồi hay đè lên lỗi gốc của route.
    try:
        record(caller, kind, uses_model, _elapsed(started), *outcome())
    except Exception:
        log.exception("Không ghi được dòng giám sát trợ lý")


def _elapsed(started: float) -> int:
    return round((time.monotonic() - started) * 1000)
