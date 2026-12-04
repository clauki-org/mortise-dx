# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử API của trang "Đăng nhập" qua route (ADR 0079): 403 trước mọi lời gọi Keycloak cho người không phải
# quản trị org và cho đơn vị của org khác; chỉ gán, gỡ vai trò trên group; mỗi lần đổi một dòng nhật ký ghi
# đúng điều đã xảy ra; ghi nhật ký lỗi thì trả Keycloak về như cũ; đổi có rủi ro cho chính người đổi cần xác
# nhận. Keycloak và CSDL được thay bằng bản giả.

import dataclasses

import httpx
import pytest
from fastapi.testclient import TestClient

from app import keycloak, login_admin, login_store
from app.auth import caller_from_token
from app.login_policy import OTP_ROLE, PASSKEY_ROLE, Unit
from app.main import app
from app.policy import Caller, Denied

ADMIN_TINH = Caller(
    sub="s-tinh",
    username="admin.tinh",
    tenant="tinh-mau",
    roles=frozenset({"user", "tenant_admin"}),
    methods=frozenset({"pwd"}),
)
ORGS = {
    "tinh-mau": [
        Unit("tinh-mau", "Tỉnh Thanh Lam", None),
        Unit("xa-a", "Xã Thanh Đông", "tinh-mau"),
        Unit("xa-b", "Xã Thanh Tây", "tinh-mau"),
    ],
    "don-vi-khac": [Unit("don-vi-khac", "Đơn vị khác", None)],
}


@pytest.fixture
def stack(monkeypatch) -> dict:
    state: dict = {
        "caller": ADMIN_TINH,
        "roles": {"tinh-mau": set(), "xa-a": set(), "xa-b": set(), "don-vi-khac": {OTP_ROLE}},
        "credentials": {"password", "otp"},
        "keycloak": [],
        "records": [],
        "fail_record": False,
        "fail_role": None,
    }

    def org_units(root):
        # Tenant con không phải gốc: truy vấn thật trả rỗng.
        return ORGS.get(root, [])

    def set_group_role(group, role, on):
        state["keycloak"].append(("set", group, role, on))
        if role == state["fail_role"]:
            raise Denied(502, "Keycloak lỗi")
        (state["roles"][group].add if on else state["roles"][group].discard)(role)

    def record_change(tenant, root, actor, actor_name, before, after):
        if state["fail_record"]:
            raise Denied(503, "CSDL lỗi")
        state["records"].append((tenant, root, actor_name, before, after))

    def read(name):
        def call(*args):
            state["keycloak"].append((name, *args))
            return {
                "group_id": lambda t: t if t in state["roles"] else None,
                "group_roles": lambda g: frozenset(state["roles"][g]),
                "credential_types": lambda u: frozenset(state["credentials"]),
            }[name](*args)

        return call

    monkeypatch.setattr(login_store, "org_units", org_units)
    monkeypatch.setattr(login_store, "record_change", record_change)
    monkeypatch.setattr(login_store, "changes", lambda root: [])
    for name in ("group_id", "group_roles", "credential_types"):
        monkeypatch.setattr(login_admin, name, read(name))
    monkeypatch.setattr(login_admin, "set_group_role", set_group_role)
    monkeypatch.setattr(
        keycloak, "holders", lambda tenant, role: frozenset({"m1"}) if tenant == "xa-a" else None
    )
    app.dependency_overrides[caller_from_token] = lambda: state["caller"]
    yield state
    app.dependency_overrides.clear()


client = TestClient(app)


def post(tenant: str, **body):
    return client.post(f"/v1/workflow/login-policies/{tenant}", json={"otp": "all", "passkey": False, **body})


def test_org_admin_lists_every_unit_of_the_org(stack):
    response = client.get("/v1/workflow/login-policies")
    assert response.status_code == 200
    units = {unit["tenant"]: unit for unit in response.json()["units"]}
    assert set(units) == {"tinh-mau", "xa-a", "xa-b"}
    assert units["tinh-mau"]["own"] and units["tinh-mau"]["children"] == 2
    assert units["xa-a"]["approvers"] == 1 and units["xa-b"]["approvers"] is None
    assert response.json()["me"] == {
        "otp_configured": True,
        "password_configured": True,
        "via_passkey": False,
    }


@pytest.mark.parametrize(
    "caller",
    [
        Caller(sub="u", username="user.a", tenant="xa-a", roles=frozenset({"user"})),
        Caller(sub="a", username="admin.a", tenant="xa-a", roles=frozenset({"user", "tenant_admin"})),
    ],
)
def test_non_org_admins_get_403_before_any_keycloak_call(stack, caller):
    stack["caller"] = caller
    assert client.get("/v1/workflow/login-policies").status_code == 403
    assert post("xa-a").status_code == 403
    assert stack["keycloak"] == []


def test_admin_tinh_cannot_touch_another_org(stack):
    response = post("don-vi-khac", otp="approvers")
    assert response.status_code == 403
    assert stack["keycloak"] == [] and stack["roles"]["don-vi-khac"] == {OTP_ROLE}


def test_change_writes_only_group_roles_and_one_audit_row(stack):
    response = post("xa-b", passkey=True)
    assert response.status_code == 200
    assert response.json()["after"] == {"otp": "all", "passkey": True}
    assert [c for c in stack["keycloak"] if c[0] == "set"] == [
        ("set", "xa-b", OTP_ROLE, True),
        ("set", "xa-b", PASSKEY_ROLE, True),
    ]
    [(tenant, root, actor, before, after)] = stack["records"]
    assert (tenant, root, actor, before.otp, after.otp, after.passkey) == (
        "xa-b",
        "tinh-mau",
        "admin.tinh",
        "approvers",
        "all",
        True,
    )


def test_same_policy_changes_nothing_and_writes_no_row(stack):
    stack["roles"]["xa-b"] = {OTP_ROLE}
    response = post("xa-b")
    assert response.status_code == 200 and response.json()["changed"] is False
    assert stack["records"] == [] and not [c for c in stack["keycloak"] if c[0] == "set"]


def test_partial_failure_records_what_happened(stack):
    stack["fail_role"] = PASSKEY_ROLE
    assert post("xa-b", passkey=True).status_code == 502
    [(_, _, _, _, after)] = stack["records"]
    assert (after.otp, after.passkey) == ("all", False)


def test_audit_failure_reverts_keycloak(stack):
    stack["fail_record"] = True
    assert post("xa-b").status_code == 503
    assert stack["roles"]["xa-b"] == set()
    assert stack["keycloak"][-1] == ("set", "xa-b", OTP_ROLE, False)


def test_own_unit_otp_without_otp_needs_confirmation(stack):
    stack["credentials"] = {"password"}
    response = post("tinh-mau")
    assert response.status_code == 409 and "chưa cài OTP" in response.json()["error"]
    assert stack["roles"]["tinh-mau"] == set()
    assert post("tinh-mau", confirm_self=True).status_code == 200
    assert stack["roles"]["tinh-mau"] == {OTP_ROLE}


def test_unknown_fields_are_refused(stack):
    assert post("xa-b", users=["u1"]).status_code == 422


def test_login_admin_never_writes_users(monkeypatch):
    # Bản thật của login_admin trên Keycloak giả: mọi lệnh ghi phải là role-mappings của một group.
    writes = []

    def handle(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        if request.method != "GET":
            writes.append((request.method, path))
            return httpx.Response(204)
        if path.endswith("/clients"):
            return httpx.Response(200, json=[{"id": "web"}])
        return httpx.Response(200, json={"id": "r1", "name": OTP_ROLE})

    mock = httpx.Client(base_url="http://kc", transport=httpx.MockTransport(handle))
    monkeypatch.setattr(login_admin, "_client", mock)
    monkeypatch.setattr(login_admin, "_token", None)
    monkeypatch.setattr(login_admin, "_web_client_id", None)
    monkeypatch.setattr(
        login_admin,
        "settings",
        dataclasses.replace(login_admin.settings, login_secret="s"),  # noqa: S106 (secret giả)
    )
    login_admin.set_group_role("g1", OTP_ROLE, True)
    login_admin.set_group_role("g1", OTP_ROLE, False)
    assert writes == [
        ("POST", "/admin/realms/mortise/groups/g1/role-mappings/clients/web"),
        ("DELETE", "/admin/realms/mortise/groups/g1/role-mappings/clients/web"),
    ]
    assert all("/users/" not in path for _, path in writes)


def test_login_admin_without_secret_explains_the_fix(monkeypatch):
    monkeypatch.setattr(login_admin, "settings", dataclasses.replace(login_admin.settings, login_secret=""))
    with pytest.raises(Denied) as refused:
        login_admin.group_id("xa-a")
    assert refused.value.status == 503 and "make seed" in refused.value.reason
