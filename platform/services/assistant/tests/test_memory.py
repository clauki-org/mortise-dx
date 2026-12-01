# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử trí nhớ hội thoại (ADR 0101) bằng kết nối CSDL giả: mọi câu đọc, xóa mang tenant và `sub` của token
# và câu SQL lọc theo cả hai; câu đọc loại câu quá hạn giữ; lỗi CSDL khi hỏi không chặn câu trả lời nhưng khi
# xem, xóa lịch sử thì là 503. Route lịch sử lấy người hỏi từ token, không từ thân yêu cầu, nên mã hội thoại
# của người khác chỉ trả rỗng.

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pg8000.exceptions import DatabaseError

from app import memory
from app.auth import caller_from_token
from app.main import app
from tests.passages import USER_A

USER_B = replace(USER_A, sub="u-b", token="token-of-user-b")  # noqa: S106
OTHER_TENANT = replace(USER_A, tenant="xa-b")
CONVERSATION = uuid4()
client = TestClient(app)


class FakeConnection:
    """Giữ các câu đã chạy; trả `rows` cho câu SELECT và đặt row_count cho câu DELETE."""

    def __init__(self, rows=(), fail: bool = False):
        self.runs: list[tuple[str, dict]] = []
        self.rows, self.fail, self.row_count = list(rows), fail, 0

    def run(self, sql: str, **params):
        self.runs.append((" ".join(sql.split()), params))
        if self.fail:
            raise DatabaseError({"C": "42501", "M": "permission denied"})
        if sql.lstrip().startswith("DELETE"):
            self.row_count = 2
        return self.rows if sql.lstrip().startswith("SELECT") else None

    def close(self):
        pass


@pytest.fixture
def connection(monkeypatch):
    def install(**options) -> FakeConnection:
        fake = FakeConnection(**options)
        monkeypatch.setattr(memory.journal, "_connect", lambda: fake)
        return fake

    return install


def owner_of(params: dict) -> tuple:
    return params["tenant"], params["sub"]


def test_previous_reads_only_own_unexpired_turns(connection):
    fake = connection(rows=[("tháng trước?", "Có mấy cơ sở tháng trước?"), ("Có mấy cơ sở?", None)])
    earlier = memory.previous(USER_A, CONVERSATION, "data", "facilities-commune")
    assert earlier == ["Có mấy cơ sở?", "Có mấy cơ sở tháng trước?"]
    ((sql, params),) = fake.runs
    assert "tenant_id = :tenant AND asked_by = :sub AND" in sql and "make_interval(days => CAST(:days" in sql
    assert owner_of(params) == ("xa-a", "u-a") and params["days"] == memory.settings.memory_days
    assert params["conversation"] == str(CONVERSATION) and params["limit"] == memory.settings.memory_turns


@pytest.mark.parametrize("caller", [USER_B, OTHER_TENANT])
def test_another_user_asks_with_the_same_conversation_id(connection, caller):
    fake = connection()
    assert memory.previous(caller, CONVERSATION, "data", "facilities-commune") == []
    assert owner_of(fake.runs[0][1]) == (caller.tenant, caller.sub)


def test_every_statement_carries_tenant_and_sub(connection):
    fake = connection()
    memory.previous(USER_A, CONVERSATION, "documents", "core")
    memory.remember(USER_A, CONVERSATION, "documents", "core", "tháng trước?", None)
    memory.turns(USER_A)
    memory.forget(USER_A, CONVERSATION)
    memory.forget(USER_A, None)
    for sql, params in fake.runs:
        if sql == " ".join(memory.PURGE.split()):
            # Xóa dòng quá hạn của mọi người: chỉ theo hạn giữ, không đọc dòng nào.
            assert params == {"days": memory.settings.memory_days}
            continue
        assert owner_of(params) == ("xa-a", "u-a")
        assert ":tenant" in sql and ":sub" in sql


def test_remember_stores_question_texts_only(connection):
    fake = connection()
    memory.remember(USER_A, CONVERSATION, "data", "facilities-commune", "tháng trước?", "Có mấy cơ sở?")
    insert, purge = fake.runs
    assert set(insert[1]) == {"tenant", "sub", "conversation", "kind", "app", "question", "resolved"}
    assert purge[0].startswith("DELETE") and "asked_at <=" in purge[0]


def test_database_error_while_asking_is_only_logged(connection):
    connection(fail=True)
    assert memory.previous(USER_A, CONVERSATION, "data", "x") == []
    memory.remember(USER_A, CONVERSATION, "data", "x", "q", None)


@pytest.fixture
def as_user(monkeypatch):
    def install(caller):
        monkeypatch.setitem(app.dependency_overrides, caller_from_token, lambda: caller)

    return install


def test_list_groups_turns_of_the_token_owner(connection, as_user):
    at = datetime(2026, 12, 1, 8, tzinfo=UTC)
    fake = connection(
        rows=[
            (str(CONVERSATION), "data", "x", "Có mấy cơ sở?", None, at),
            (str(CONVERSATION), "data", "x", "tháng trước?", "Có mấy cơ sở tháng trước?", at),
        ]
    )
    as_user(USER_A)
    response = client.post("/v1/assistant/conversations", json={})
    assert response.status_code == 200
    (found,) = response.json()["conversations"]
    assert found["conversation_id"] == str(CONVERSATION) and len(found["turns"]) == 2
    assert found["turns"][1] == {
        "question": "tháng trước?",
        "resolved": "Có mấy cơ sở tháng trước?",
        "asked_at": "2026-12-01T08:00:00Z",
    }
    assert owner_of(fake.runs[0][1]) == ("xa-a", "u-a")


def test_forget_uses_token_owner_and_answers_the_same_for_foreign_ids(connection, as_user):
    fake = connection()
    as_user(USER_B)
    response = client.post("/v1/assistant/conversations/forget", json={"conversation_id": str(CONVERSATION)})
    assert response.status_code == 200 and response.json() == {"removed": 2}
    ((sql, params),) = fake.runs
    assert "conversation_id" in sql and owner_of(params) == ("xa-a", "u-b")


def test_forget_without_id_clears_all_own_conversations(connection, as_user):
    fake = connection()
    as_user(USER_A)
    assert client.post("/v1/assistant/conversations/forget", json={}).status_code == 200
    ((sql, params),) = fake.runs
    assert "conversation_id" not in sql and params == {"tenant": "xa-a", "sub": "u-a"}


def test_forget_rejects_unknown_fields(as_user):
    as_user(USER_A)
    response = client.post("/v1/assistant/conversations/forget", json={"sub": "u-b"})
    assert response.status_code == 400


@pytest.mark.parametrize("path", ["/v1/assistant/conversations", "/v1/assistant/conversations/forget"])
def test_database_error_on_history_is_503(connection, as_user, path):
    connection(fail=True)
    as_user(USER_A)
    response = client.post(path, json={})
    assert response.status_code == 503 and "lịch sử" in response.json()["error"]


def test_list_is_empty_when_memory_is_off(monkeypatch, connection, as_user):
    fake = connection()
    monkeypatch.setattr(memory, "settings", replace(memory.settings, memory_days=0))
    as_user(USER_A)
    assert client.post("/v1/assistant/conversations", json={}).json() == {"conversations": []}
    assert fake.runs == []
