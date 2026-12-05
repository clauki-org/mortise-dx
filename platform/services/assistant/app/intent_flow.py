# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đường hỏi dữ liệu theo ý định (ADR 0084), chạy khi ASSISTANT_DATA_MODE=intents thay cho data_question.py:
# kiểm mục menu như ADR 0027, đọc lớp ngữ nghĩa và tên đơn vị bằng token người hỏi, mô hình dịch câu hỏi thành
# ý định (intent_model.py), bộ luật quyết định (intent_rules.py), mã dựng và chạy câu (intent_query.py), rồi
# câu trả lời theo mẫu (intent_answer.py). Lời dịch xong và nhả lượt trước khi đọc dữ liệu, nên ý định không
# phụ thuộc dòng nào. Sau câu theo mẫu, mô hình có thể được xin một lời giải thích (explain.py, ADR 0100): nó
# chỉ thấy những gì câu trả lời đã hiện, và đoạn chỉ được thêm khi qua bước kiểm. Tiến độ (ý định, mã luật,
# câu đã dựng) ghi vào `Progress` để main.py ghi nhật ký cả khi lỗi giữa chừng.

import time
from dataclasses import dataclass, field
from functools import cache

from . import data_run, explain, intent_answer, intent_model, intent_query, semantic_layer
from .config import settings
from .errors import Denied
from .intent_rules import Pin, Units, decide, differs
from .model import Model, one_turn
from .retrieval import Caller
from .schemas import DataAnswer, DataQuestion
from .semantic_layer import Package
from .semantic_view import intent_schema

NO_LAYER = "Gói {app} chưa khai lớp ngữ nghĩa cho trợ lý hỏi dữ liệu; báo người quản trị cài lại gói."
FAILED = "Câu truy vấn trợ lý dựng không chạy được; báo người vận hành xem log của assistant."
BREACH = "Dữ liệu trả về lệch phạm vi tài khoản nên không có dữ liệu nào được hiện; báo người vận hành."


# Đồng hồ đặt tên riêng để kiểm thử hạn chung mà không phải chờ thật.
clock = time.monotonic


@dataclass
class Progress:
    intent: dict | None = None
    codes: list[str] = field(default_factory=list)
    decision: str | None = None
    query: str | None = None
    # Số dòng đã đọc: câu trả lời một con số không có bảng, nên không đếm được từ phản hồi.
    rows: int | None = None


def _asked_label(package, intent: dict | None, pin: Pin | None) -> str:
    # Nhãn cho nút "Chỉ các ... giao cho bạn": thực thể đã ghim nếu có, không thì thực thể mô hình chọn.
    asked = package.entities.get(
        (pin.entity if pin and pin.entity else None) or (intent or {}).get("entity") or ""
    )
    return asked.label if asked else "dòng"


@dataclass(frozen=True)
class Translation:
    """Ý định mô hình dịch và hạn chung bắt đầu từ lượt dịch; màn hình hỏi chung (ADR 0099) dịch một lần để
    chọn đường rồi đưa cùng bản dịch vào `ask`, không dịch lại. Lời giải thích (ADR 0100) dùng nốt hạn này."""

    package: Package
    first: dict | None
    second: dict | None
    deadline: float


def translate(
    caller: Caller,
    request: DataQuestion,
    text: str,
    model: Model,
    documents: tuple[str, ...] | None = None,
    deadline: float | None = None,
) -> Translation:
    """`documents`: tên văn bản của mục trợ lý hỏi cả văn bản, nên `kind` của ý định có thêm `documents` và
    `both`. `deadline`: hạn chung đã bắt đầu từ trước (lượt hỏi thêm của màn hình hỏi chung)."""
    data_run.data_config(caller, request.app, request.item)
    package = semantic_layer.load(caller).get(request.app)
    if package is None:
        raise Denied(404, NO_LAYER.format(app=request.app))
    schema = intent_schema(package, documents is not None)
    # Hai lần dịch (T1) chung một hạn như lượt viết và lượt sửa của data_question.py: mỗi lần một hạn đầy đủ
    # thì tổng vượt thời gian chờ của cổng.
    deadline = clock() + settings.timeout_seconds if deadline is None else deadline
    with one_turn():
        first = intent_model.translate(model, package, text, schema, deadline - clock(), documents)
        second = None
        if settings.intent_twice and first is not None and deadline - clock() > 0:
            second = intent_model.translate(model, package, text, schema, deadline - clock(), documents)
    return Translation(package, first, second, deadline)


def _as_data(intent: dict | None) -> dict | None:
    # `both` chỉ chọn thêm đường văn bản; phần dữ liệu qua đúng các luật như `data`, không luật nào được nới.
    return {**intent, "kind": "data"} if intent and intent["kind"] == "both" else intent


def ask(
    caller: Caller,
    request: DataQuestion,
    text: str,
    model: Model,
    progress: Progress,
    translation: Translation | None = None,
    explained: bool = True,
) -> DataAnswer:
    """`explained`: được xin lời giải thích (ADR 0100); lượt hỏi thêm của màn hình hỏi chung không xin, để mỗi
    câu hỏi tốn thêm nhiều nhất một lượt mô hình."""
    done = translation or translate(caller, request, text, model)
    package, first, second = done.package, _as_data(done.first), _as_data(done.second)
    progress.intent = done.first
    units = Units(intent_query.unit_name(caller), cache(lambda: intent_query.unit_names(caller, package)))
    pin = Pin(**request.pin.model_dump()) if request.pin else None
    disagree = settings.intent_twice and first is not None and differs(first, second)
    decision = decide(package, caller.roles, first, text, units, pin, disagree)
    progress.codes, progress.decision = list(decision.codes), decision.kind
    if decision.plan is None:
        label = _asked_label(package, first, pin)
        return intent_answer.refusal(decision, package, units.own, label, model.info, caller.roles)
    progress.query = intent_query.build(decision.plan)
    try:
        result = intent_query.run(caller, package, decision.plan)
    except intent_query.QueryFailed as error:
        progress.codes.append("E1")
        raise Denied(502, FAILED) from error
    except intent_query.ScopeBreach as error:
        progress.codes.append("E2")
        raise Denied(502, BREACH) from error
    progress.rows = len(result.rows)
    answer = intent_answer.compose(
        decision.plan, result, package, units.own, model.info, progress.codes, caller.roles
    )
    progress.decision = answer.decision.kind
    if explained and explain.wanted(package, answer):
        # Cùng hạn chung với lượt dịch: tổng thời gian chờ mô hình vẫn dưới thời gian chờ của cổng.
        found, code = explain.explain(model, text, answer, package, units.own, done.deadline - clock())
        answer.explanation = found
        progress.codes.append(code)
        answer.decision.codes.append(code)
    return answer
