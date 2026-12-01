# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử API của trang "Người dùng" qua route (ADR 0097): 403 trước mọi lời gọi ghi lên Keycloak cho người
# không phải quản trị đơn vị; tài khoản của đơn vị khác nhận cùng lời với tài khoản không có; không tự sửa
# mình; chỉ vai trò trong danh sách cho phép; mỗi lần sửa một dòng nhật ký; ghi nhật ký lỗi thì trả Keycloak
# về như cũ; mật khẩu tạm không vào nhật ký. Keycloak và CSDL được thay bằng bản giả.

import json

import pytest
from fastapi.testclient import TestClient

from app import db, user_keycloak, user_store
from app.auth import caller_from_token
from app.main import app
from app.policy import Caller, Denied
from app.user_keycloak import Account
from app.user_rules import Target

ME = "00000000-0000-4000-8000-00000000000a"
USER = "00000000-0000-4000-8000-000000000001"
OTHER = "00000000-0000-4000-8000-00000000000b"
MISSING = "00000000-0000-4000-8000-0000000000ff"
NEW = "00000000-0000-4000-8000-000000000002"
ADMIN = Caller(sub=ME, username="admin.a", tenant="xa-a", roles=frozenset({"user", "tenant_admin"}))
WRITES = ("create", "delete", "set_password", "change_roles", "set_otp", "set_enabled", "logout")


@pytest.fixture
def kc(monkeypatch) -> dict:
    state: dict = {
        "caller": ADMIN,
        "users": {
            ME: {
                "tenant": "xa-a",
                "name": "admin.a",
                "roles": {"tenant_admin"},
                "otp": False,
                "on": True,
            },
            USER: {"tenant": "xa-a", "name": "user.a", "roles": set(), "otp": False, "on": True},
            OTHER: {"tenant": "xa-b", "name": "user.b", "roles": set(), "otp": False, "on": True},
        },
        "children": {"tinh-mau": {"xa-a", "xa-b"}},
        "calls": [],
        "records": [],
        "fail_record": False,
    }
    users = state["users"]

    def account(sub, tenant):
        u = users[sub]
        return Account(
            sub, tenant, u["name"], u["name"], tuple(sorted({"user", *u["roles"]})), u["otp"], u["on"]
        )

    def write(name, effect):
        def call(*args):
            state["calls"].append((name, *args))
            return effect(*args)

        return call

    def create(username, name, email, tenant):
        users[NEW] = {"tenant": tenant, "name": username, "roles": set(), "otp": False, "on": True}
        return NEW

    def change_roles(sub, add, remove):
        users[sub]["roles"] = (users[sub]["roles"] | add) - remove

    def record(acct, actor, actor_name, action, before, after):
        if state["fail_record"]:
            raise Denied(503, "CSDL lỗi")
        state["records"].append((acct.sub, actor_name, action, before, after))

    monkeypatch.setattr(
        user_keycloak,
        "target",
        lambda sub: Target(sub, frozenset({users[sub]["tenant"]})) if sub in users else None,
    )
    monkeypatch.setattr(user_keycloak, "account", account)
    monkeypatch.setattr(user_keycloak, "direct_roles", lambda sub: frozenset(users[sub]["roles"]))
    effects = {
        "create": create,
        "delete": lambda sub: users.pop(sub),
        "set_password": lambda sub, password: None,
        "change_roles": change_roles,
        "set_otp": lambda sub, on: users[sub].update(otp=on),
        "set_enabled": lambda sub, on: users[sub].update(on=on),
        "logout": lambda sub: None,
    }
    for name in WRITES:
        monkeypatch.setattr(user_keycloak, name, write(name, effects[name]))
    monkeypatch.setattr(db, "children", lambda tenant: frozenset(state["children"].get(tenant, ())))
    monkeypatch.setattr(user_store, "record", record)
    monkeypatch.setattr(user_store, "page", lambda *args: ([], 0))
    app.dependency_overrides[caller_from_token] = lambda: state["caller"]
    yield state
    app.dependency_overrides.clear()


client = TestClient(app)


def writes(state):
    return [c for c in state["calls"] if c[0] in WRITES]


@pytest.mark.parametrize(
    "caller",
    [
        Caller(sub="u", username="user.a", tenant="xa-a", roles=frozenset({"user"})),
        Caller(sub="m", username="manager.a", tenant="xa-a", roles=frozenset({"user", "manager"})),
    ],
)
def test_non_admins_get_403_before_any_keycloak_call(kc, caller):
    kc["caller"] = caller
    assert client.get("/v1/workflow/users").status_code == 403
    assert client.post("/v1/workflow/users", json={"username": "abc", "display_name": "A"}).status_code == 403
    assert (
        client.put(f"/v1/workflow/users/{USER}/roles", json={"roles": [], "otp_required": False}).status_code
        == 403
    )
    assert client.put(f"/v1/workflow/users/{USER}/enabled", json={"enabled": False}).status_code == 403
    assert client.post(f"/v1/workflow/users/{USER}/password").status_code == 403
    assert kc["calls"] == []


def test_other_unit_user_cannot_be_touched(kc):
    for response in (
        client.put(f"/v1/workflow/users/{OTHER}/roles", json={"roles": ["manager"], "otp_required": False}),
        client.put(f"/v1/workflow/users/{OTHER}/enabled", json={"enabled": False}),
        client.post(f"/v1/workflow/users/{OTHER}/password"),
        client.put(f"/v1/workflow/users/{MISSING}/enabled", json={"enabled": False}),
    ):
        assert response.status_code == 404
        assert response.json()["error"] == "Không tìm thấy tài khoản này trong đơn vị của bạn."
    assert writes(kc) == [] and kc["users"][OTHER]["on"]


def test_cannot_change_own_roles_or_lock_self(kc):
    body = {"roles": ["manager", "tenant_admin"], "otp_required": False}
    assert client.put(f"/v1/workflow/users/{ME}/roles", json=body).status_code == 403
    assert client.put(f"/v1/workflow/users/{ME}/enabled", json={"enabled": False}).status_code == 403
    assert writes(kc) == []


def test_roles_outside_allow_list_are_refused(kc):
    for roles in (["realm-admin"], ["rollup_reader"]):
        response = client.put(
            f"/v1/workflow/users/{USER}/roles", json={"roles": roles, "otp_required": False}
        )
        assert response.status_code == 403
    assert writes(kc) == []


def test_body_cannot_name_a_tenant(kc):
    body = {"username": "abc", "display_name": "A", "tenant": "xa-b"}
    assert client.post("/v1/workflow/users", json=body).status_code == 422
    assert writes(kc) == []


def test_create_returns_password_once_and_logs_without_it(kc):
    body = {"username": "user.a2", "display_name": "Cán bộ A2", "roles": ["manager"]}
    response = client.post("/v1/workflow/users", json=body)
    assert response.status_code == 201
    password = response.json()["password"]
    assert len(password) == 14
    assert response.json()["user"]["roles"] == ["manager", "user"]
    assert ("create", "user.a2", "Cán bộ A2", None, "xa-a") in kc["calls"]
    [(sub, actor, action, before, after)] = kc["records"]
    assert (sub, actor, action, before) == (NEW, "admin.a", "create", None)
    assert password not in json.dumps(kc["records"])


def test_create_is_undone_when_the_log_fails(kc):
    kc["fail_record"] = True
    response = client.post("/v1/workflow/users", json={"username": "user.a2", "display_name": "A2"})
    assert response.status_code == 503 and "password" not in response.json()
    assert NEW not in kc["users"] and ("delete", NEW) in kc["calls"]


def test_set_manager_then_disable(kc):
    response = client.put(
        f"/v1/workflow/users/{USER}/roles", json={"roles": ["user", "manager"], "otp_required": True}
    )
    assert response.status_code == 200 and response.json()["roles"] == ["manager", "user"]
    assert kc["users"][USER]["otp"]
    response = client.put(f"/v1/workflow/users/{USER}/enabled", json={"enabled": False})
    assert response.status_code == 200 and response.json()["enabled"] is False
    assert ("logout", USER) in kc["calls"]
    assert [r[2] for r in kc["records"]] == ["roles", "disable"]
    assert kc["records"][0][3]["roles"] == ["user"] and kc["records"][0][4]["roles"] == ["manager", "user"]


def test_same_state_writes_nothing(kc):
    assert client.put(f"/v1/workflow/users/{USER}/enabled", json={"enabled": True}).status_code == 200
    assert (
        client.put(f"/v1/workflow/users/{USER}/roles", json={"roles": [], "otp_required": False}).status_code
        == 200
    )
    assert writes(kc) == [] and kc["records"] == []


def test_role_change_is_reverted_when_the_log_fails(kc):
    kc["fail_record"] = True
    response = client.put(
        f"/v1/workflow/users/{USER}/roles", json={"roles": ["manager"], "otp_required": False}
    )
    assert response.status_code == 503
    assert kc["users"][USER]["roles"] == set()


def test_reset_returns_a_new_password_and_closes_sessions(kc):
    response = client.post(f"/v1/workflow/users/{USER}/password")
    assert response.status_code == 200
    first = response.json()["password"]
    assert client.post(f"/v1/workflow/users/{USER}/password").json()["password"] != first
    assert ("logout", USER) in kc["calls"]
    assert [r[2] for r in kc["records"]] == ["reset_password", "reset_password"]
    assert first not in json.dumps(kc["records"])


def test_rollup_reader_assignable_only_with_children(kc):
    assert client.get("/v1/workflow/users").json()["assignable"] == ["manager", "tenant_admin"]
    kc["caller"] = Caller(
        sub="t", username="admin.tinh", tenant="tinh-mau", roles=frozenset({"tenant_admin"})
    )
    assert "rollup_reader" in client.get("/v1/workflow/users").json()["assignable"]
