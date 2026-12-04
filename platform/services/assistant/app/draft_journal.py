# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Nhật ký bản nháp gói (ADR 0071, ADR 0115): mỗi lần soạn một dòng trong platform.assistant_package_drafts,
# gồm nhu cầu, đường dẫn tệp và số lỗi, không gồm nội dung tệp. Ghi bằng journal.write như nhật ký câu hỏi:
# không ghi được thì draft_routes.py không trả bản nháp.

from . import journal
from .config import settings
from .draft_schemas import PackageDraft
from .retrieval import Caller

INSERT_DRAFT = """
INSERT INTO platform.assistant_package_drafts
    (tenant_id, asked_by, need, outcome, reason, files, problem_count, model, model_provider, model_host,
    attempts, duration_ms)
VALUES (:tenant, :sub, :need, :outcome, :reason, CAST(:files AS text[]), :problem_count, :model,
    :model_provider, :model_host, :attempts, :duration_ms)
"""


def record_draft(
    caller: Caller,
    need: str,
    duration_ms: int,
    draft: PackageDraft | None,
    failure: str = "",
    attempts: int | None = None,
) -> None:
    """Ghi một lần soạn bản nháp: `draft` là bản nháp hay lời từ chối; None kèm `failure` khi lỗi chặn trả
    lời, khi đó `attempts` là số lượt mô hình đã trả trước lỗi."""
    params = {
        "tenant": caller.tenant,
        "sub": caller.sub,
        "need": need,
        "outcome": draft.outcome if draft else "failed",
        "reason": draft.reason if draft else failure,
        "files": [f.path for f in draft.files] if draft else [],
        "problem_count": len(draft.problems) if draft else 0,
        # Từ cấu hình như record(): dòng lỗi trước khi gọi được mô hình vẫn ghi yêu cầu lẽ ra đi tới đâu.
        "model": settings.model,
        "model_provider": settings.llm_provider,
        "model_host": settings.llm_host,
        "attempts": draft.attempts if draft else attempts,
        "duration_ms": duration_ms,
    }
    journal.write(caller, params, INSERT_DRAFT)
