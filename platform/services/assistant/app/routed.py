# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Màn hình hỏi chung (ADR 0099): POST /v1/assistant/routed-questions nhận một câu hỏi gõ ở mục trợ lý có cả
# văn bản lẫn dữ liệu, chọn đường (routing.py), rồi cho câu đi đúng đường cũ: hỏi văn bản qua pipeline.py, hỏi
# dữ liệu qua intent_flow.py (ASSISTANT_DATA_MODE=intents) hay data_question.py. Văn bản được hỏi và bảng được
# phép đọc từ mục menu bằng token người hỏi, không từ thân yêu cầu. Mỗi phần ghi nhật ký câu hỏi và dòng giám
# sát của chính đường đó (journal.py, runs.py, ADR 0091), như khi hỏi ở mục riêng; không có bảng nhật ký mới.

import logging
import time
from collections.abc import Callable

from fastapi import APIRouter

from . import (
    conversations,
    data_question,
    data_run,
    intent_flow,
    journal,
    library,
    pipeline,
    routing,
    runs,
    semantic_layer,
)
from .config import settings
from .deps import UNEXPECTED, CallerDep, ModelDep, elapsed_ms, question_text
from .errors import Denied
from .model import Model
from .retrieval import Caller
from .routed_schemas import RoutedAnswer, RoutedQuestion
from .schemas import Answer, DataAnswer, DataQuestion, ErrorBody, Question

log = logging.getLogger("assistant.routed")
router = APIRouter()

NO_ITEM = "Đơn vị của bạn không có mục menu trợ lý {app}/{item}."
LATE = "Hết thời gian trả lời sau khi chọn đường; hỏi lại, hay bấm hỏi riêng trong văn bản."

# Đồng hồ đặt tên riêng để kiểm thử hạn chung mà không phải chờ thật, như intent_flow.clock.
clock = time.monotonic


@router.post(
    "/v1/assistant/routed-questions",
    response_model=RoutedAnswer,
    responses={code: {"model": ErrorBody} for code in (400, 401, 403, 404, 500, 502, 503, 504)},
)
def routed_questions(request: RoutedQuestion, caller: CallerDep, chosen: ModelDep) -> RoutedAnswer:
    """Hỏi văn bản, dữ liệu hay cả hai ở một mục trợ lý; dịch vụ chọn đường, người hỏi đổi được bằng `route`.

    Với ASSISTANT_DATA_MODE=intents và gói có lớp ngữ nghĩa, đường theo `kind` của ý định mô hình dịch; không
    thì văn bản trước. Mỗi phần là đúng phản hồi của đường riêng (`Answer`, `DataAnswer`), kể cả lời từ chối
    K1, K2, K3 của bộ luật (ADR 0084).
    """
    typed = question_text(request.question)
    # Một hạn chung cho mọi lượt mô hình của câu hỏi (bản dịch, câu dữ liệu, câu văn bản): mỗi lượt một hạn
    # đầy đủ thì tổng vượt thời gian chờ của cổng.
    deadline = clock() + settings.timeout_seconds
    config = data_run.item_config(caller, request.app, request.item) or {}
    offer = routing.Offer(documents=bool(config.get("documents")), data=isinstance(config.get("data"), dict))
    if not (offer.documents or offer.data):
        raise Denied(404, NO_ITEM.format(app=request.app, item=request.item))
    asked = DataQuestion(
        question=typed,
        app=request.app,
        item=request.item,
        pin=request.pin,
        conversation_id=request.conversation_id,
    )
    # Câu hỏi tiếp (ADR 0101) được viết lại trước khi chọn đường, nên đường, bộ luật, mô hình và nhật ký đều
    # thấy câu đầy đủ. Hội thoại của màn hình này nằm ở loại `data` của gói: bảng trí nhớ chỉ có hai loại, và
    # mã cuộc hội thoại riêng của màn hình giữ câu trước của nó tách khỏi màn hình khác. Câu kèm `pin` là câu
    # đầy đủ của lượt trước, giao diện gửi lại sau nút hỏi lại K1: viết lại lần nữa có thể đổi nghĩa, nhớ thêm
    # thì lặp câu.
    resolved = None
    if request.pin is None:
        asked, resolved = conversations.resolve(caller, asked, typed, chosen)
    text = resolved or typed
    data_request = asked.model_copy(update={"question": text, "conversation_id": None})
    translation = None
    if request.pin is not None:
        route, by = routing.chosen(offer, "data"), "user"
    elif request.route is not None:
        route, by = routing.chosen(offer, request.route), "user"
    elif (single := routing.only(offer)) is not None:
        route, by = single, "item"
    elif settings.data_mode == "intents" and semantic_layer.load(caller).get(request.app) is not None:
        titles = tuple(d.title for d in library.shelf(caller, request.app, config["documents"]))
        translation = _translate(caller, data_request, text, chosen, titles)
        route, by = routing.by_intent(translation.first), "intent"
    else:
        route, by = routing.FALLBACK, "fallback"
    # Phần dữ liệu chạy trước: theo ý định nó không gọi mô hình nữa, còn phần văn bản dùng nốt hạn chung.
    data = _data(caller, data_request, text, chosen, translation) if route != "documents" else None
    documents = None
    question = (
        Question(question=text, app=request.app, documents=config["documents"]) if offer.documents else None
    )
    if question is not None and route in ("documents", "both"):
        # Chưa lượt mô hình nào chạy thì phần văn bản nhận hạn đầy đủ như route riêng.
        shared = deadline if translation is not None or data is not None else None
        documents = _documents(caller, question, chosen, shared)
    answer = RoutedAnswer(route=route, routed_by=by, documents=documents, data=data, understood_as=resolved)
    # Chỉ khi mô hình chọn đường: đường người hỏi bấm là ý của họ. Không dịch ý định thì hỏi dữ liệu là một
    # lượt mô hình viết câu (có thể hai), và CI không có mô hình.
    if by == "intent" and route != "both":
        answer = _other_route(caller, answer, offer, question, data_request, text, chosen, deadline)
    if request.pin is None:
        conversations.remember(caller, asked, typed, resolved)
    return answer


def _other_route(
    caller: Caller,
    answer: RoutedAnswer,
    offer: routing.Offer,
    question: Question | None,
    request: DataQuestion,
    text: str,
    model: Model,
    deadline: float,
) -> RoutedAnswer:
    """Đường đã chọn không có căn cứ (routing.lacks_basis): hỏi đường kia một lần trong cùng hạn chung,
    với nhiều nhất một lượt mô hình. Đường kia cũng không có căn cứ, lỗi hay hết hạn thì giữ nguyên câu trả
    lời đầu; có câu trả lời hay lời từ chối theo quyền thì hiện cả hai phần, `fallback_from` nói đường đã thử
    trước."""
    first = answer.documents if answer.route == "documents" else answer.data
    other = "data" if answer.route == "documents" else "documents"
    if not routing.lacks_basis(first) or not offer.has(other) or deadline - clock() <= 0:
        return answer
    try:
        if other == "documents" and question is not None:
            found = _documents(caller, question, model, deadline)
        # Bản dịch đầu theo prompt chọn đường để trống thực thể khi chọn văn bản: dịch lại một lần chỉ cho dữ
        # liệu. Bật hai lần dịch (T1) thì lượt hỏi thêm cần hai lượt mô hình, nên không hỏi thêm.
        elif settings.intent_twice:
            return answer
        else:
            translation = _translate(caller, request, text, model, None, deadline)
            found = _data(caller, request, text, model, translation, explained=False)
    except Denied:
        # Lỗi đã có dòng nhật ký và dòng giám sát của chính đường đó (_logged).
        return answer
    if routing.lacks_basis(found):
        return answer
    return answer.model_copy(update={other: found, "route": other, "fallback_from": answer.route})


def _translate(
    caller: Caller,
    request: DataQuestion,
    text: str,
    model: Model,
    titles: tuple[str, ...] | None,
    deadline: float | None = None,
) -> intent_flow.Translation:
    """`titles`: tên văn bản của mục, cho bước chọn đường; None là dịch chỉ cho dữ liệu (lượt hỏi thêm)."""
    progress = intent_flow.Progress()

    def write(result, ms, failure):
        # Bản dịch thành công được ghi cùng phần dữ liệu; ở đây chỉ ghi khi lỗi chặn mọi đường.
        if result is None:
            journal.record_intent_question(caller, request, ms, None, progress, failure)

    return _logged(
        caller, "data", lambda: intent_flow.translate(caller, request, text, model, titles, deadline), write
    )


def _data(
    caller: Caller,
    request: DataQuestion,
    text: str,
    model: Model,
    translation: intent_flow.Translation | None,
    explained: bool = True,
) -> DataAnswer:
    if settings.data_mode == "intents":
        progress = intent_flow.Progress()
        return _logged(
            caller,
            "data",
            lambda: intent_flow.ask(caller, request, text, model, progress, translation, explained),
            lambda result, ms, failure: journal.record_intent_question(
                caller, request, ms, result, progress, failure
            ),
        )
    written = data_question.Progress()

    def write(result, ms, failure):
        if result is None:
            journal.record_data_question(caller, request, ms, None, failure, written.query, written.attempts)
        else:
            journal.record_data_question(caller, request, ms, result)

    return _logged(caller, "data", lambda: data_question.ask(caller, request, text, model, written), write)


def _documents(caller: Caller, question: Question, model: Model, deadline: float | None) -> Answer:
    def work() -> Answer:
        # Hết hạn ở trong phần được ghi, để lượt 504 này có dòng nhật ký và dòng giám sát như mọi lỗi 5xx.
        timeout = None if deadline is None else deadline - clock()
        if timeout is not None and timeout <= 0:
            raise Denied(504, LATE)
        return pipeline.ask(caller, question, model, timeout)

    return _logged(
        caller,
        "documents",
        work,
        lambda result, ms, failure: journal.record(caller, question, ms, result, failure),
    )


def _logged[T](
    caller: Caller, kind: runs.Kind, work: Callable[[], T], write: Callable[[T | None, int, str], None]
) -> T:
    """Chạy một phần, ghi nhật ký câu hỏi (`write`) và dòng giám sát như route riêng của nó: lỗi đầu vào (4xx)
    không ghi, lỗi phía máy chủ ghi kèm lý do, lỗi không lường trước thành 500."""
    started = time.monotonic()
    try:
        result = work()
    except Denied as error:
        if error.status >= 500:
            write(None, elapsed_ms(started), error.reason)
            _run(caller, kind, started, "error", runs.error_code(error.status))
        raise
    except Exception as error:
        log.exception("Lỗi không lường trước ở màn hình hỏi chung")
        write(None, elapsed_ms(started), UNEXPECTED)
        _run(caller, kind, started, "error", "unexpected")
        raise Denied(500, UNEXPECTED) from error
    write(result, elapsed_ms(started), "")
    if isinstance(result, Answer | DataAnswer):
        _run(caller, kind, started, *runs.classify(result))
    return result


def _run(caller: Caller, kind: runs.Kind, started: float, outcome: str, code: str | None) -> None:
    # Dòng giám sát chỉ là số thống kê: lỗi ghi vào log, không đổi phản hồi (như runs._safely).
    try:
        runs.record(caller, kind, True, elapsed_ms(started), outcome, code)
    except Exception:
        log.exception("Không ghi được dòng giám sát trợ lý")
