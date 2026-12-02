# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm phần CSDL và quy tắc của trang thiết lập (ADR 0109) mà không cần CSDL: một kết nối giả ghi lại câu lệnh
# để thấy giao dịch hoàn tất mở bằng core.setup_begin, gọi Keycloak trước câu ghi đầu tiên, COMMIT một lần;
# lỗi CSDL sau khi tạo tài khoản thì xóa tài khoản và không COMMIT; dòng đang bị giữ (55P03) thành 409. Băm mã
# khớp cách scripts/setup-code.sh băm; thứ tự bật tắt gói theo gói cần.

import hashlib

import pytest
from pg8000.exceptions import DatabaseError

from app import db, setup_store
from app.policy import Denied
from app.setup_rules import App, code_hash, plan_apps
from app.user_keycloak import Account

ADMIN = Account("00000000-0000-4000-8000-000000000001", "org", "admin.x", "X", ("tenant_admin",), False, True)


class FakeConnection:
    def __init__(self, begin=("ok", "org"), fail_on=None, lock=False):
        self.begin, self.fail_on, self.lock = begin, fail_on, lock
        self.sql: list[str] = []
        self.closed = False

    def run(self, sql, **params):
        self.sql.append(sql.split("(")[0].strip())
        if self.lock and "setup_begin" in sql:
            raise DatabaseError({"C": "55P03", "M": "could not obtain lock"})
        if self.fail_on and self.fail_on in sql:
            raise DatabaseError({"C": "23514", "M": "lỗi giả"})
        if "setup_begin" in sql:
            return [list(self.begin)]
        if "setup_apps" in sql:
            return [["a", "Gói A", None, [], False]]
        return []


@pytest.fixture
def connection(monkeypatch):
    holder = {}

    def connect(verb, what):
        return holder["conn"]

    monkeypatch.setattr(db, "connect", connect)
    monkeypatch.setattr(db, "close", lambda c: setattr(c, "closed", True))
    return holder


def complete(dropped, calls=None):
    def create(root):
        if calls is not None:
            calls.append(("create", root))
        return ADMIN

    return setup_store.complete(code_hash("X"), "Org", lambda apps: [("a", True)], create, dropped.append)


def test_completion_is_one_transaction_with_keycloak_before_writes(connection):
    conn = connection["conn"] = FakeConnection()
    calls: list = []
    dropped: list = []
    assert complete(dropped, calls) == ADMIN
    assert calls == [("create", "org")]
    assert conn.sql[:3] == ["BEGIN", "SELECT * FROM core.setup_begin", "SELECT * FROM platform.setup_apps"]
    assert conn.sql.count("COMMIT") == 1 and conn.sql[-1] == "COMMIT"
    assert "SELECT core.setup_finish" in conn.sql
    assert dropped == [] and conn.closed


def test_database_error_after_keycloak_drops_the_account_and_never_commits(connection):
    conn = connection["conn"] = FakeConnection(fail_on="setup_finish")
    dropped: list = []
    with pytest.raises(Denied) as error:
        complete(dropped)
    assert error.value.status == 503
    assert dropped == [ADMIN.sub]
    assert "COMMIT" not in conn.sql and conn.closed


def test_row_held_by_another_completion_gives_409_before_keycloak(connection):
    connection["conn"] = FakeConnection(lock=True)
    calls: list = []
    with pytest.raises(Denied) as error:
        complete([], calls)
    assert error.value.status == 409
    assert calls == []


@pytest.mark.parametrize(("outcome", "status"), [("done", 410), ("none", 404), ("expired", 403)])
def test_begin_refusal_stops_before_keycloak(connection, outcome, status):
    connection["conn"] = FakeConnection(begin=(outcome, None))
    calls: list = []
    with pytest.raises(Denied) as error:
        complete([], calls)
    assert error.value.status == status
    assert calls == []


def test_code_hash_matches_the_issuing_script():
    # scripts/setup-code.sh băm 20 ký tự chữ hoa không gạch.
    assert code_hash("abcd-efgh jkmn-pqrs-tuvw") == hashlib.sha256(b"ABCDEFGHJKMNPQRSTUVW").hexdigest()


def test_plan_turns_off_users_before_what_they_need_and_on_in_reverse():
    installed = [App("base", "Nền", None, (), True), App("top", "Trên", None, ("base",), True)]
    assert plan_apps(installed, []) == [("top", False), ("base", False)]
    off = [App("base", "Nền", None, (), False), App("top", "Trên", None, ("base",), False)]
    assert plan_apps(off, ["top", "base"]) == [("base", True), ("top", True)]
    assert plan_apps(off, []) == []
