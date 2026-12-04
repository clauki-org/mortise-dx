# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử lịch sử trò chuyện soạn bản nháp gói (ADR 0115) bằng kết nối CSDL giả như test_memory.py: câu ghi
# mang tenant, `sub`, tin vừa gõ và nguyên bản nháp rồi xóa dòng quá hạn; câu đọc lọc theo tenant, `sub` và
# hạn giữ; chỉ quản trị đơn vị đọc được; mã của người khác là 404; lỗi CSDL khi đọc là 503; hạn giữ 0 tắt
# lịch sử mà không mở kết nối.

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import draft_history, draft_routes, drafts
from app.auth import caller_from_token
from app.draft_schemas import PackageDraft
from app.main import app
from app.retrieval import Caller
from tests.passages import USER_A
from tests.test_memory import FakeConnection

ADMIN = Caller(sub="admin-a", tenant="xa-a", token="token-of-admin-a", roles=("user", "tenant_admin"))  # noqa: S106
CONVERSATION = uuid4()
DRAFT = PackageDraft(
    outcome="drafted",
    reason=None,
    package="xe-cong",
    files=[{"path": "model.yaml", "content": "id: xe-cong\n"}],
    problems=[],
    concerns=[],
    to_write=[],
    reply="Đã soạn sổ xe công.",
    model=None,
    attempts=1,
)
EARLY = datetime(2026, 12, 1, 8, tzinfo=UTC)
LATE = datetime(2026, 12, 2, 8, tzinfo=UTC)
client = TestClient(app)


@pytest.fixture
def connection(monkeypatch):
    def install(**options) -> FakeConnection:
        fake = FakeConnection(**options)
        monkeypatch.setattr(draft_history.memory.journal, "_connect", lambda: fake)
        return fake

    return install


@pytest.fixture
def caller(monkeypatch):
    def install(who: Caller = ADMIN) -> None:
        monkeypatch.setitem(app.dependency_overrides, caller_from_token, lambda: who)

    install()
    return install


def test_remember_writes_the_typed_message_and_the_whole_draft_then_purges(connection):
    fake = connection()
    draft_history.remember(ADMIN, CONVERSATION, "Cần sổ xe công", DRAFT)
    (insert, params), (purge, days) = fake.runs
    assert insert.startswith("INSERT INTO platform.assistant_draft_turns")
    assert (params["tenant"], params["sub"], params["conversation"]) == ("xa-a", "admin-a", str(CONVERSATION))
    assert params["message"] == "Cần sổ xe công"
    assert PackageDraft.model_validate_json(params["draft"]) == DRAFT
    assert purge.startswith("DELETE") and days == {"days": draft_history.settings.memory_days}


def test_a_database_error_while_writing_does_not_raise(connection):
    connection(fail=True)
    draft_history.remember(ADMIN, CONVERSATION, "Cần sổ xe công", DRAFT)


def test_list_groups_by_conversation_newest_first_with_first_message_and_last_package(connection, caller):
    other = str(uuid4())
    fake = connection(
        rows=[
            (str(CONVERSATION), "Cần sổ xe công", "xe-cong", EARLY),
            (other, "Cần sổ phòng họp", None, EARLY),
            (str(CONVERSATION), "Thêm trường màu xe", None, LATE.replace(hour=7)),
            (other, "Thêm sức chứa", "phong-hop", LATE),
        ]
    )
    response = client.post("/v1/assistant/package-drafts/history")
    assert response.status_code == 200
    found = response.json()["conversations"]
    assert [(c["conversation_id"], c["title"], c["turns"], c["package"]) for c in found] == [
        (other, "Cần sổ phòng họp", 2, "phong-hop"),
        (str(CONVERSATION), "Cần sổ xe công", 2, "xe-cong"),
    ]
    ((sql, params),) = fake.runs
    assert "tenant_id = :tenant AND asked_by = :sub" in sql and "make_interval(days => CAST(:days" in sql
    assert "draft->>'package'" in sql
    assert (params["tenant"], params["sub"]) == ("xa-a", "admin-a")


def test_one_conversation_returns_its_turns_with_the_drafts(connection, caller):
    fake = connection(rows=[("Cần sổ xe công", DRAFT.model_dump_json(), EARLY)])
    response = client.post(f"/v1/assistant/package-drafts/history/{CONVERSATION}")
    assert response.status_code == 200
    body = response.json()
    assert body["conversation_id"] == str(CONVERSATION)
    (turn,) = body["turns"]
    assert turn["message"] == "Cần sổ xe công"
    assert PackageDraft.model_validate(turn["draft"]) == DRAFT
    ((sql, params),) = fake.runs
    assert "conversation_id = CAST(:conversation AS uuid)" in sql and "asked_by = :sub" in sql
    assert (params["tenant"], params["sub"], params["conversation"]) == ("xa-a", "admin-a", str(CONVERSATION))


def test_a_stored_draft_that_no_longer_fits_is_skipped(connection, caller):
    connection(rows=[("cũ", '{"outcome": "partial"}', EARLY), ("mới", DRAFT.model_dump_json(), LATE)])
    response = client.post(f"/v1/assistant/package-drafts/history/{CONVERSATION}")
    assert [t["message"] for t in response.json()["turns"]] == ["mới"]


def test_a_conversation_of_someone_else_is_not_found(connection, caller):
    connection(rows=[])
    response = client.post(f"/v1/assistant/package-drafts/history/{CONVERSATION}")
    assert (response.status_code, response.json()["error"]) == (404, draft_routes.NOT_FOUND)


@pytest.mark.parametrize("path", ["", f"/{CONVERSATION}"])
def test_only_tenant_admin_reads_the_history(connection, caller, path):
    fake = connection()
    caller(USER_A)
    response = client.post(f"/v1/assistant/package-drafts/history{path}")
    assert response.status_code == 403
    assert drafts.NOT_ADMIN in response.text
    assert fake.runs == []


@pytest.mark.parametrize("path", ["", f"/{CONVERSATION}"])
def test_database_error_while_reading_is_a_503(connection, caller, path):
    connection(fail=True)
    assert client.post(f"/v1/assistant/package-drafts/history{path}").status_code == 503


def test_retention_zero_turns_history_off_without_a_connection(connection, caller, monkeypatch):
    fake = connection()
    monkeypatch.setattr(draft_history, "settings", replace(draft_history.settings, memory_days=0))
    assert client.post("/v1/assistant/package-drafts/history").json() == {"conversations": []}
    assert client.post(f"/v1/assistant/package-drafts/history/{CONVERSATION}").status_code == 404
    assert fake.runs == []
