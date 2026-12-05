# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Hội thoại của trợ lý (ADR 0101): nối trí nhớ (memory.py) và lượt viết lại câu hỏi tiếp (followup.py) vào
# route hỏi văn bản, hỏi dữ liệu của main.py, và hai route để người hỏi xem, xóa lịch sử của chính mình. Route
# hỏi chỉ đổi chữ của câu hỏi trước khi đi đường cũ: yêu cầu còn nguyên token, gói, mục menu, văn bản và lựa
# chọn đã bấm của lượt này, nên câu hỏi tiếp được xét quyền từ đầu như câu mới. Hai route lịch sử chỉ nhận
# POST như mọi đường dưới /v1/assistant ở cổng.

from collections import defaultdict

from fastapi import APIRouter

from . import followup, memory
from .deps import CallerDep
from .errors import Denied
from .model import Model
from .retrieval import Caller
from .schemas import (
    Conversation,
    Conversations,
    ConversationTurn,
    DataQuery,
    DataQuestion,
    ErrorBody,
    ForgetRequest,
    Forgotten,
    Question,
)

router = APIRouter()

UNAVAILABLE = "Không đọc được lịch sử hội thoại; báo người vận hành kiểm tra `make ps`."


def _where(request: Question | DataQuestion | DataQuery) -> tuple[memory.Kind, str]:
    # Lịch sử tách theo loại trợ lý và gói: câu trước của mục hỏi văn bản không làm ngữ cảnh cho mục hỏi dữ
    # liệu.
    return ("documents" if isinstance(request, Question) else "data"), request.app


def resolve[Asked: (Question, DataQuestion)](
    caller: Caller, request: Asked, text: str, model: Model
) -> tuple[Asked, str | None]:
    """Yêu cầu sẽ chạy, chữ thay bằng câu đầy đủ nếu viết lại được, và câu đầy đủ đó (None: nguyên văn)."""
    if request.conversation_id is None or not memory.enabled():
        return request, None
    kind, app = _where(request)
    earlier = memory.previous(caller, request.conversation_id, kind, app)
    resolved = followup.rewrite(model, earlier, text)
    if resolved is None:
        return request, None
    return request.model_copy(update={"question": resolved}), resolved


def remember(
    caller: Caller, request: Question | DataQuestion | DataQuery, typed: str, resolved: str | None
) -> None:
    """Ghi câu vừa hỏi vào cuộc hội thoại; gọi sau câu trả lời hay lời từ chối, không ghi câu lỗi."""
    if request.conversation_id is None or not memory.enabled():
        return
    kind, app = _where(request)
    memory.remember(caller, request.conversation_id, kind, app, typed, resolved)


@router.post(
    "/v1/assistant/conversations",
    response_model=Conversations,
    responses={code: {"model": ErrorBody} for code in (401, 403, 503)},
)
def conversations(caller: CallerDep) -> Conversations:
    """Lịch sử hội thoại của người hỏi còn trong hạn giữ: câu đã gõ, câu đầy đủ, không có câu trả lời."""
    if not memory.enabled():
        return Conversations(conversations=[])
    try:
        rows = memory.turns(caller)
    except memory.MemoryUnavailable as error:
        raise Denied(503, UNAVAILABLE) from error
    grouped: dict[tuple, list[memory.Turn]] = defaultdict(list)
    for row in rows:
        grouped[(row.conversation_id, row.kind, row.app)].append(row)
    found = [
        Conversation(
            conversation_id=key[0],
            kind=key[1],
            app=key[2],
            turns=[
                ConversationTurn(question=t.question, resolved=t.resolved, asked_at=t.asked_at) for t in turns
            ],
        )
        for key, turns in grouped.items()
    ]
    found.sort(key=lambda c: c.turns[-1].asked_at, reverse=True)
    return Conversations(conversations=found)


@router.post(
    "/v1/assistant/conversations/forget",
    response_model=Forgotten,
    responses={code: {"model": ErrorBody} for code in (400, 401, 403, 503)},
)
def forget(request: ForgetRequest, caller: CallerDep) -> Forgotten:
    """Xóa một cuộc hội thoại hay mọi cuộc của người hỏi; mã không có hay của người khác cũng trả 0.

    Chỉ xóa trí nhớ hội thoại; nhật ký câu hỏi (ADR 0021) vẫn giữ câu hỏi theo quy định của nó."""
    try:
        return Forgotten(removed=memory.forget(caller, request.conversation_id))
    except memory.MemoryUnavailable as error:
        raise Denied(503, UNAVAILABLE) from error
