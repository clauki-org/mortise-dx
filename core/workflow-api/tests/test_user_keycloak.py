# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm bản thật của user_keycloak.py (ADR 0097) trên Keycloak giả: đúng đường của API quản trị, tài khoản mới
# nằm sẵn trong group của tenant, sub đọc từ Location, mật khẩu tạm đặt với temporary, vai trò chỉ thêm và gỡ
# đúng tên, danh bạ đọc vai trò hiệu lực và bỏ vai trò có sẵn của Keycloak. Lỗi kết nối không mang mật khẩu
# vào lời báo.

import dataclasses
import json

import httpx
import pytest

from app import user_keycloak
from app.config import settings
from app.policy import Denied

SUB = "00000000-0000-4000-8000-000000000001"
BASE = "/admin/realms/mortise"


@pytest.fixture
def kc(monkeypatch) -> list:
    calls: list = []
    roles = {"available": [{"id": "r-m", "name": "manager"}, {"id": "r-t", "name": "tenant_admin"}]}

    def handle(request: httpx.Request) -> httpx.Response:
        path, method = request.url.path, request.method
        json_body = request.headers.get("content-type", "").startswith("application/json")
        body = json.loads(request.content) if json_body else None
        calls.append((method, path, body))
        if path.endswith("/token"):
            return httpx.Response(200, json={"access_token": "t", "expires_in": 300})
        if method == "POST" and path == f"{BASE}/users":
            return httpx.Response(201, headers={"Location": f"http://kc{BASE}/users/{SUB}"})
        if path == f"{BASE}/clients":
            return httpx.Response(200, json=[{"id": "web"}])
        if path.endswith("/role-mappings/realm/available"):
            return httpx.Response(200, json=roles["available"])
        if path.endswith("/role-mappings/realm/composite"):
            names = ["user", "manager", "default-roles-mortise", "offline_access"]
            return httpx.Response(200, json=[{"name": n} for n in names])
        if path.endswith("/role-mappings/realm"):
            return httpx.Response(200 if method == "GET" else 204, json=[{"id": "r-m", "name": "manager"}])
        if path.endswith("/role-mappings/clients/web/available"):
            return httpx.Response(200, json=[{"id": "c-otp", "name": "otp_required"}])
        if path.endswith("/role-mappings/clients/web"):
            return httpx.Response(200 if method == "GET" else 204, json=[])
        if path.endswith("/groups"):
            return httpx.Response(200, json=[{"path": "/xa-a"}])
        if path == f"{BASE}/users/{SUB}" and method == "GET":
            return httpx.Response(
                200, json={"id": SUB, "username": "user.a2", "firstName": "A2", "enabled": True}
            )
        return httpx.Response(204)

    mock = httpx.Client(base_url="http://kc", transport=httpx.MockTransport(handle))
    monkeypatch.setattr(user_keycloak, "_client", mock)
    monkeypatch.setattr(user_keycloak, "_token", None)
    monkeypatch.setattr(user_keycloak, "_web_client_id", None)
    configured = dataclasses.replace(settings, user_admin_secret="s")  # noqa: S106
    monkeypatch.setattr(user_keycloak, "settings", configured)
    return calls


def writes(calls: list) -> list:
    return [(m, p, b) for m, p, b in calls if m != "GET" and not p.endswith("/token")]


def test_create_puts_user_in_tenant_group_and_reads_sub(kc):
    assert user_keycloak.create("user.a2", "Cán bộ A2", None, "xa-a") == SUB
    [(method, path, body)] = writes(kc)
    assert (method, path, body["groups"], body["firstName"]) == (
        "POST",
        f"{BASE}/users",
        ["/xa-a"],
        "Cán bộ A2",
    )


def test_password_is_temporary(kc):
    user_keycloak.set_password(SUB, "abcdefghjkmnpq")
    [(method, path, body)] = writes(kc)
    assert (method, path) == ("PUT", f"{BASE}/users/{SUB}/reset-password")
    assert body == {"type": "password", "value": "abcdefghjkmnpq", "temporary": True}


def test_roles_add_and_remove_only_named_roles(kc):
    user_keycloak.change_roles(SUB, frozenset({"manager"}), frozenset({"manager"}))
    assert writes(kc) == [
        ("POST", f"{BASE}/users/{SUB}/role-mappings/realm", [{"id": "r-m", "name": "manager"}]),
        ("DELETE", f"{BASE}/users/{SUB}/role-mappings/realm", [{"id": "r-m", "name": "manager"}]),
    ]


def test_otp_flag_is_a_mortise_web_client_role(kc):
    user_keycloak.set_otp(SUB, True)
    [(method, path, body)] = writes(kc)
    assert (method, path, body) == (
        "POST",
        f"{BASE}/users/{SUB}/role-mappings/clients/web",
        [{"id": "c-otp", "name": "otp_required"}],
    )


def test_set_enabled_sends_the_whole_user_back(kc):
    user_keycloak.set_enabled(SUB, False)
    [(method, path, body)] = writes(kc)
    assert (method, path, body["enabled"], body["username"]) == (
        "PUT",
        f"{BASE}/users/{SUB}",
        False,
        "user.a2",
    )


def test_target_and_account(kc):
    assert user_keycloak.target(SUB).groups == {"xa-a"}
    account = user_keycloak.account(SUB, "xa-a")
    assert (account.username, account.display_name, account.roles) == ("user.a2", "A2", ("manager", "user"))
    assert account.otp_required is False and account.enabled is True
    assert writes(kc) == []


def test_connection_error_does_not_leak_the_password(monkeypatch, kc):
    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot send {request.content!r}")

    monkeypatch.setattr(
        user_keycloak, "_client", httpx.Client(base_url="http://kc", transport=httpx.MockTransport(broken))
    )
    with pytest.raises(Denied) as error:
        user_keycloak.set_password(SUB, "secret-temporary")
    assert error.value.status == 503 and "secret-temporary" not in error.value.reason
