# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Route soạn bản nháp gói (ADR 0071, ADR 0115): nhận nhu cầu của quản trị đơn vị, trả bản nháp của drafts.py
# và ghi một dòng nhật ký (draft_journal.py) cho mọi lần soạn, kể cả lần lỗi phía máy chủ. Lần soạn có mã cuộc
# trò chuyện còn được giữ trong lịch sử (draft_history.py); hai route lịch sử chỉ nhận POST như mọi đường dưới
# /v1/assistant ở cổng. main.py gắn router này vào ứng dụng.

import logging
import time
from uuid import UUID

from fastapi import APIRouter

from . import draft_history, draft_journal, drafts, memory
from .deps import UNEXPECTED, CallerDep, ModelDep, elapsed_ms
from .draft_schemas import (
    DraftConversation,
    DraftConversations,
    DraftConversationSummary,
    DraftRequest,
    DraftTurn,
    PackageDraft,
)
from .errors import Denied
from .retrieval import Caller
from .runs import monitored
from .schemas import ErrorBody

router = APIRouter()
log = logging.getLogger("assistant")

UNAVAILABLE = "Không đọc được lịch sử trò chuyện; báo người vận hành kiểm tra `make ps`."
NOT_FOUND = "Không có cuộc trò chuyện này trong lịch sử của bạn; có thể đã quá hạn giữ."


@router.post(
    "/v1/assistant/package-drafts",
    response_model=PackageDraft,
    responses={code: {"model": ErrorBody} for code in (400, 401, 403, 500, 502, 503, 504)},
)
@monitored("drafts")
def package_drafts(request: DraftRequest, caller: CallerDep, chosen: ModelDep) -> PackageDraft:
    """Soạn bản nháp model.yaml cho một nhu cầu; chỉ quản trị đơn vị (tenant_admin).

    Mô hình chỉ nhận nhu cầu, tài liệu nền tảng, contracts/model.schema.json và một model.yaml mẫu, không nhận
    dữ liệu nào của đơn vị. Bản nháp được kiểm như make model-gen kiểm (schema rồi luật chéo của bộ sinh); có
    lỗi thì mô hình sửa một lần. Không ghi gì vào apps/. Mô hình nói không soạn được thì `outcome` là
    `refused`; vẫn còn lỗi thì `invalid` kèm lỗi và bản nháp cuối (mã 200). Mỗi lần soạn được ghi nhật ký kèm
    nhu cầu, đường dẫn tệp, số lỗi, mô hình và số lượt, không kèm nội dung tệp. Có `conversation_id` thì tin
    vừa gõ và bản nháp được giữ trong lịch sử của người gửi tới hết ASSISTANT_MEMORY_DAYS.
    """
    started = time.monotonic()
    # Nhật ký ghi đúng chữ mô hình nhận, gồm cả các tin trước còn vừa ngân sách.
    need = drafts.conversation(request.earlier, request.need.strip())
    progress = drafts.Progress()
    try:
        answer = drafts.draft(caller, request, chosen, progress)
    except Denied as error:
        if error.status >= 500:
            draft_journal.record_draft(
                caller, need, elapsed_ms(started), None, error.reason, progress.attempts
            )
        raise
    except Exception as error:
        log.exception("Lỗi không lường trước khi soạn bản nháp gói")
        draft_journal.record_draft(caller, need, elapsed_ms(started), None, UNEXPECTED, progress.attempts)
        raise Denied(500, UNEXPECTED) from error
    draft_journal.record_draft(caller, need, elapsed_ms(started), answer)
    # Sau nhật ký: không ghi được nhật ký thì không trả bản nháp, nên lịch sử không giữ bản nháp chưa trả.
    if request.conversation_id is not None and draft_history.enabled():
        draft_history.remember(caller, request.conversation_id, request.need.strip(), answer)
    return answer


def _admin(caller: Caller) -> None:
    # Cùng luật với route soạn: lịch sử chứa bản nháp cấu hình, chỉ quản trị đơn vị xem.
    if drafts.ADMIN_ROLE not in caller.roles:
        raise Denied(403, drafts.NOT_ADMIN)


@router.post(
    "/v1/assistant/package-drafts/history",
    response_model=DraftConversations,
    responses={code: {"model": ErrorBody} for code in (401, 403, 503)},
)
def draft_conversations(caller: CallerDep) -> DraftConversations:
    """Cuộc trò chuyện soạn bản nháp của chính người gọi còn trong hạn giữ, mới nhất trước; không có tệp."""
    _admin(caller)
    if not draft_history.enabled():
        return DraftConversations(conversations=[])
    try:
        found = draft_history.summaries(caller)
    except memory.MemoryUnavailable as error:
        raise Denied(503, UNAVAILABLE) from error
    return DraftConversations(
        conversations=[
            DraftConversationSummary(
                conversation_id=s.conversation_id,
                title=s.title,
                turns=s.turns,
                package=s.package,
                last_at=s.last_at,
            )
            for s in found
        ]
    )


@router.post(
    "/v1/assistant/package-drafts/history/{conversation_id}",
    response_model=DraftConversation,
    responses={code: {"model": ErrorBody} for code in (401, 403, 404, 503)},
)
def draft_conversation(conversation_id: UUID, caller: CallerDep) -> DraftConversation:
    """Các lần soạn của một cuộc trò chuyện của chính người gọi, kèm bản nháp; mã của người khác trả 404."""
    _admin(caller)
    if not draft_history.enabled():
        raise Denied(404, NOT_FOUND)
    try:
        found = draft_history.turns(caller, conversation_id)
    except memory.MemoryUnavailable as error:
        raise Denied(503, UNAVAILABLE) from error
    if not found:
        raise Denied(404, NOT_FOUND)
    return DraftConversation(
        conversation_id=conversation_id,
        turns=[DraftTurn(message=t.message, draft=t.draft, asked_at=t.asked_at) for t in found],
    )
