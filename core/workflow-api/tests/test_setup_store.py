# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm phần CSDL và quy tắc của trang thiết lập (ADR 0109) mà không cần CSDL: một kết nối giả ghi lại câu lệnh
# để thấy giao dịch hoàn tất mở bằng core.setup_begin, gọi Keycloak trước câu ghi đầu tiên, COMMIT một lần;
# lỗi CSDL sau khi tạo tài khoản thì xóa tài khoản và không COMMIT; dòng đang bị giữ (55P03) thành 409. Băm mã
# khớp cách scripts/setup-code.sh băm; thứ tự bật tắt gói theo gói cần. Tài khoản chỉ được bật sau COMMIT; lỗi
# bất kỳ trước COMMIT (không chỉ lỗi CSDL) thì xóa bù; bật lỗi sau COMMIT thì trả tài khoản đang tắt.

import hashlib

import pytest
from pg8000.exceptions import DatabaseError

from app import db, setup_store
from app.policy import Denied
from app.setup_rules import App, code_hash, plan_apps
from app.user_keycloak import Account

ADMIN = Account(
    "00000000-0000-4000-8000-000000000001", "org", "admin.x", "X", ("tenant_admin",), False, False
)


class FakeConnection:
    def __init__(self, begin=("ok", "org"), fail_on=None, lock=False, error=None):
        self.begin, self.fail_on, self.lock = begin, fail_on, lock
        self.error = error or DatabaseError({"C": "23514", "M": "lỗi giả"})
        self.sql: list[str] = []
        self.closed = False

    def run(self, sql, **params):
        self.sql.append(sql.split("(")[0].strip())
        if self.lock and "setup_begin" in sql:
            raise DatabaseError({"C": "55P03", "M": "could not obtain lock"})
        if self.fail_on and self.fail_on in sql:
            raise self.error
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


def complete(dropped, calls=None, enable=None, conn=None):
    def create(root):
        if calls is not None:
            calls.append(("create", root))
        return ADMIN

    def enabled(sub):
        if conn is not None:
            # Lúc bật, giao dịch đã COMMIT.
            assert conn.sql[-1] == "COMMIT"
        (enable or (lambda s: None))(sub)
        if calls is not None:
            calls.append(("enable", sub))

    return setup_store.complete(
        code_hash("X"), "Org", lambda apps: [("a", True)], create, dropped.append, enabled
    )


def test_completion_is_one_transaction_with_keycloak_before_writes(connection):
    conn = connection["conn"] = FakeConnection()
    calls: list = []
    dropped: list = []
    account = complete(dropped, calls, conn=conn)
    assert account.enabled and account.sub == ADMIN.sub
    assert calls == [("create", "org"), ("enable", ADMIN.sub)]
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


def test_any_error_before_commit_drops_the_account(connection):
    conn = connection["conn"] = FakeConnection(fail_on="core.users", error=RuntimeError("lỗi lạ"))
    dropped: list = []
    calls: list = []
    with pytest.raises(RuntimeError):
        complete(dropped, calls)
    assert dropped == [ADMIN.sub]
    assert ("enable", ADMIN.sub) not in calls
    assert "COMMIT" not in conn.sql and conn.closed


def test_failed_drop_does_not_hide_the_original_error(connection):
    connection["conn"] = FakeConnection(fail_on="setup_finish")

    def drop(sub):
        raise RuntimeError("Keycloak không trả lời")

    with pytest.raises(Denied) as error:
        setup_store.complete(
            code_hash("X"), "Org", lambda apps: [], lambda root: ADMIN, drop, lambda sub: None
        )
    assert error.value.status == 503


def test_enable_failure_after_commit_returns_a_disabled_account(connection):
    conn = connection["conn"] = FakeConnection()
    tries: list = []

    def enable(sub):
        tries.append(sub)
        raise RuntimeError("Keycloak không trả lời")

    account = complete([], enable=enable, conn=conn)
    assert not account.enabled
    assert len(tries) == 2
    assert conn.sql.count("COMMIT") == 1
