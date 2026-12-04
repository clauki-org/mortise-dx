# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Lịch sử trò chuyện soạn bản nháp gói (ADR 0115, theo cách của ADR 0101): mỗi lần soạn có bản nháp trả
# về một dòng ở platform.assistant_draft_turns, gồm tin vừa gõ và nguyên phản hồi, để quản trị đơn vị mở lại
# cuộc trò chuyện cũ. Mọi câu lệnh lọc theo tenant và `sub` của token đã kiểm, nên mã cuộc trò chuyện của
# người khác chỉ trả rỗng. Dòng đã quá ASSISTANT_MEMORY_DAYS không bao giờ được đọc và bị xóa ở lần ghi sau;
# 0 tắt lịch sử. Kết nối và cách nuốt lỗi CSDL dùng chung với trí nhớ hội thoại (memory._run): ghi lỗi chỉ
# vào log, đọc lỗi thì route trả 503. draft_routes.py gọi.

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from pydantic import ValidationError

from . import memory
from .config import settings
from .draft_schemas import PackageDraft
from .retrieval import Caller

INSERT = """
INSERT INTO platform.assistant_draft_turns (tenant_id, asked_by, conversation_id, message, draft)
VALUES (:tenant, :sub, CAST(:conversation AS uuid), :message, CAST(:draft AS jsonb))
"""
PURGE = """
DELETE FROM platform.assistant_draft_turns
WHERE asked_at <= now() - make_interval(days => CAST(:days AS integer))
"""
# Hai câu đọc cùng điều kiện đầu: đúng tenant, đúng người, chưa quá hạn giữ. Danh sách chỉ đọc mã gói của
# bản nháp, không đọc cả tệp.
LIST = """
SELECT conversation_id::text, message, draft->>'package', asked_at FROM platform.assistant_draft_turns
WHERE tenant_id = :tenant AND asked_by = :sub
    AND asked_at > now() - make_interval(days => CAST(:days AS integer))
ORDER BY asked_at
"""
TURNS = """
SELECT message, draft::text, asked_at FROM platform.assistant_draft_turns
WHERE tenant_id = :tenant AND asked_by = :sub
    AND asked_at > now() - make_interval(days => CAST(:days AS integer))
    AND conversation_id = CAST(:conversation AS uuid)
ORDER BY asked_at
"""


@dataclass(frozen=True)
class Summary:
    conversation_id: str
    title: str
    turns: int
    package: str | None
    last_at: datetime


@dataclass(frozen=True)
class Turn:
    message: str
    draft: PackageDraft
    asked_at: datetime


def enabled() -> bool:
    return settings.memory_days > 0


def _owner(caller: Caller) -> dict:
    return {"tenant": caller.tenant, "sub": caller.sub, "days": settings.memory_days}


def remember(caller: Caller, conversation: UUID, message: str, draft: PackageDraft) -> None:
    """Ghi một lần soạn vào cuộc trò chuyện; lỗi CSDL chỉ vào log, bản nháp vẫn trả về."""
    params = {
        "tenant": caller.tenant,
        "sub": caller.sub,
        "conversation": str(conversation),
        "message": message,
        "draft": draft.model_dump_json(),
    }

    def work(connection) -> None:
        connection.run(INSERT, **params)
        # Xóa dòng quá hạn ở mỗi lần ghi như trí nhớ hội thoại: không cần lịch chạy riêng.
        connection.run(PURGE, days=settings.memory_days)

    memory._run(work, None)


def summaries(caller: Caller) -> list[Summary]:
    """Cuộc trò chuyện của người gọi còn trong hạn giữ, mới nhất trước: tin đầu làm tên, mã gói cuối cùng."""
    rows = memory._run(lambda c: c.run(LIST, **_owner(caller)), None)
    if rows is None:
        raise memory.MemoryUnavailable
    grouped: dict[str, list[tuple]] = {}
    for row in rows:
        grouped.setdefault(row[0], []).append(row)
    found = [
        Summary(
            conversation_id=conversation,
            title=turns[0][1],
            turns=len(turns),
            package=next((t[2] for t in reversed(turns) if t[2]), None),
            last_at=turns[-1][3],
        )
        for conversation, turns in grouped.items()
    ]
    return sorted(found, key=lambda s: s.last_at, reverse=True)


def turns(caller: Caller, conversation: UUID) -> list[Turn]:
    """Các lượt của một cuộc trò chuyện của người gọi, cũ trước; rỗng khi mã không có hay của người khác."""
    params = {**_owner(caller), "conversation": str(conversation)}
    rows = memory._run(lambda c: c.run(TURNS, **params), None)
    if rows is None:
        raise memory.MemoryUnavailable
    found = []
    for message, draft, asked_at in rows:
        # Dòng ghi bằng bản dịch vụ cũ hơn có thể không còn đúng hình PackageDraft; bỏ lượt đó thay vì làm
        # hỏng cả cuộc trò chuyện.
        try:
            found.append(Turn(message, PackageDraft.model_validate_json(draft), asked_at))
        except ValidationError:
            continue
    return found
