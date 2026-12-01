# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Trí nhớ hội thoại (ADR 0101): câu hỏi của một người trong một cuộc hội thoại, ở
# platform.assistant_conversation_turns. Chỉ lưu chữ người hỏi gõ và câu đầy đủ đã đi qua bộ luật; không lưu
# câu trả lời, dòng dữ liệu, phạm vi hay lựa chọn đã bấm. Mọi câu lệnh đọc, xóa lọc theo tenant và `sub` của
# token đã kiểm (`_owner`), nên mã cuộc hội thoại của người khác chỉ trả rỗng. Câu đã quá
# ASSISTANT_MEMORY_DAYS không bao giờ được đọc, kể cả trước khi bị xóa. Lỗi CSDL chỉ vào log: trí nhớ là tiện
# ích, thiếu nó thì câu hỏi đi như câu mới.

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from uuid import UUID

from pg8000.exceptions import DatabaseError, InterfaceError

from . import journal
from .config import settings
from .retrieval import Caller

log = logging.getLogger("assistant.memory")

Kind = Literal["documents", "data"]

# Hai câu đọc cùng điều kiện đầu: đúng tenant, đúng người, chưa quá hạn giữ.
RECENT = """
SELECT question, resolved FROM platform.assistant_conversation_turns
WHERE tenant_id = :tenant AND asked_by = :sub
    AND asked_at > now() - make_interval(days => CAST(:days AS integer))
    AND conversation_id = CAST(:conversation AS uuid) AND kind = :kind AND app = :app
ORDER BY asked_at DESC LIMIT :limit
"""
LIST = """
SELECT conversation_id::text, kind, app, question, resolved, asked_at
FROM platform.assistant_conversation_turns
WHERE tenant_id = :tenant AND asked_by = :sub
    AND asked_at > now() - make_interval(days => CAST(:days AS integer))
ORDER BY asked_at
"""
INSERT = """
INSERT INTO platform.assistant_conversation_turns
    (tenant_id, asked_by, conversation_id, kind, app, question, resolved)
VALUES (:tenant, :sub, CAST(:conversation AS uuid), :kind, :app, :question, :resolved)
"""
PURGE = """
DELETE FROM platform.assistant_conversation_turns
WHERE asked_at <= now() - make_interval(days => CAST(:days AS integer))
"""
# Xóa không xét hạn giữ: dòng quá hạn của chính người hỏi cũng đi.
FORGET_ALL = "DELETE FROM platform.assistant_conversation_turns WHERE tenant_id = :tenant AND asked_by = :sub"
FORGET_ONE = FORGET_ALL + " AND conversation_id = CAST(:conversation AS uuid)"


@dataclass(frozen=True)
class Turn:
    conversation_id: str
    kind: str
    app: str
    question: str
    resolved: str | None
    asked_at: datetime


def enabled() -> bool:
    return settings.memory_days > 0


def _owner(caller: Caller) -> dict:
    return {"tenant": caller.tenant, "sub": caller.sub, "days": settings.memory_days}


def _run[T](work: Callable[..., T], fallback: T) -> T:
    # Kết nối riêng mỗi lần như nhật ký câu hỏi; không có giao dịch hay người làm vì bảng không gắn nhật ký
    # thay đổi.
    try:
        connection = journal._connect()
    except (InterfaceError, DatabaseError) as error:
        log.warning("Không kết nối được CSDL cho trí nhớ hội thoại: %s", error)
        return fallback
    try:
        return work(connection)
    except (InterfaceError, DatabaseError) as error:
        log.warning("CSDL từ chối câu lệnh của trí nhớ hội thoại: %s", error)
        return fallback
    finally:
        journal._close(connection)


def previous(caller: Caller, conversation: UUID, kind: Kind, app: str) -> list[str]:
    """Câu đã hỏi trước trong cuộc hội thoại, cũ trước mới sau: câu đầy đủ nếu có, không thì chữ đã gõ."""
    params = {
        **_owner(caller),
        "conversation": str(conversation),
        "kind": kind,
        "app": app,
        "limit": settings.memory_turns,
    }
    rows = _run(lambda c: c.run(RECENT, **params), [])
    return [resolved or question for question, resolved in reversed(rows)]


def remember(
    caller: Caller, conversation: UUID, kind: Kind, app: str, question: str, resolved: str | None
) -> None:
    params = {
        "tenant": caller.tenant,
        "sub": caller.sub,
        "conversation": str(conversation),
        "kind": kind,
        "app": app,
        "question": question,
        "resolved": resolved,
    }

    def work(connection) -> None:
        connection.run(INSERT, **params)
        # Xóa dòng quá hạn của mọi người ở mỗi lần ghi: không cần lịch chạy riêng, và chỉ số theo asked_at làm
        # câu này rẻ.
        connection.run(PURGE, days=settings.memory_days)

    _run(work, None)


def turns(caller: Caller) -> list[Turn]:
    rows = _run(lambda c: c.run(LIST, **_owner(caller)), None)
    if rows is None:
        raise MemoryUnavailable
    return [Turn(*row) for row in rows]


def forget(caller: Caller, conversation: UUID | None) -> int:
    """Xóa một cuộc hội thoại hay mọi cuộc của người hỏi; số câu đã xóa, 0 cả khi mã thuộc người khác."""
    owner = {"tenant": caller.tenant, "sub": caller.sub}

    def work(connection) -> int:
        if conversation is None:
            connection.run(FORGET_ALL, **owner)
        else:
            connection.run(FORGET_ONE, **owner, conversation=str(conversation))
        return connection.row_count

    removed = _run(work, None)
    if removed is None:
        raise MemoryUnavailable
    return removed


class MemoryUnavailable(Exception):
    """Đọc hay xóa lịch sử theo yêu cầu của người dùng không chạy được; route trả 503, không trả rỗng."""
