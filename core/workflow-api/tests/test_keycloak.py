# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử cách workflow-api hỏi Keycloak ai trong tenant giữ vai trò nào (ADR 0073): group đúng tên tenant,
# mọi trang thành viên, vai trò hiệu lực (composite) của từng người, bỏ tài khoản bị tắt, nhớ trong TTL, token
# hết hạn thì xin lại một lần, chưa có secret thì trả None. HTTP tới Keycloak được thay bằng
# httpx.MockTransport.

import dataclasses

import httpx
import pytest

from app import keycloak
from app.policy import Denied


@pytest.fixture
def server(monkeypatch):
    state = {"calls": [], "tokens": 0, "expired": False, "members": 3}

    def handle(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        state["calls"].append(path)
        if path.endswith("/token"):
            state["tokens"] += 1
            return httpx.Response(200, json={"access_token": f"tok{state['tokens']}", "expires_in": 300})
        if state["expired"]:
            state["expired"] = False
            return httpx.Response(401)
        if path.endswith("/groups"):
            if request.url.params["search"] != "xa-a":
                return httpx.Response(200, json=[])
            return httpx.Response(200, json=[{"id": "g0", "name": "xa-a-cu"}, {"id": "g1", "name": "xa-a"}])
        if path.endswith("/g1/members"):
            first = int(request.url.params["first"])
            users = [{"id": f"u{i}", "enabled": i != 1} for i in range(state["members"])]
            return httpx.Response(200, json=users[first : first + int(request.url.params["max"])])
        if path.endswith("/role-mappings/realm/composite"):
            user = path.split("/")[-4]
            roles = ["user", "manager"] if user == "u0" else ["user"]
            return httpx.Response(200, json=[{"name": r} for r in roles])
        return httpx.Response(404)

    monkeypatch.setattr(
        keycloak, "_client", httpx.Client(base_url="http://kc", transport=httpx.MockTransport(handle))
    )
    monkeypatch.setattr(keycloak, "settings", dataclasses.replace(keycloak.settings, keycloak_secret="s"))  # noqa: S106 (secret giả)
    monkeypatch.setattr(keycloak, "_token", None)
    monkeypatch.setattr(keycloak, "_members", {})
    return state


def test_holders_use_effective_roles_of_enabled_members(server):
    assert keycloak.holders("xa-a", "manager") == frozenset({"u0"})
    assert keycloak.members("xa-a") == {"u0": frozenset({"user", "manager"}), "u2": frozenset({"user"})}
    # Lần hỏi thứ hai trong TTL không gọi lại Keycloak.
    assert server["calls"].count("/admin/realms/mortise/groups") == 1


def test_every_page_of_members_is_read(server, monkeypatch):
    monkeypatch.setattr(keycloak, "PAGE", 2)
    server["members"] = 5
    assert set(keycloak.members("xa-a")) == {"u0", "u2", "u3", "u4"}


def test_expired_token_is_renewed_once(server):
    keycloak.members("xa-a")
    keycloak._members.clear()
    server["expired"] = True
    assert keycloak.holders("xa-a", "manager") == frozenset({"u0"})
    assert server["tokens"] == 2


def test_unknown_tenant_has_no_members(server):
    assert keycloak.members("xa-z") == {}


def test_refused_reads_explain_the_fix(server, monkeypatch):
    monkeypatch.setattr(
        keycloak,
        "_client",
        httpx.Client(base_url="http://kc", transport=httpx.MockTransport(lambda r: httpx.Response(403))),
    )
    with pytest.raises(Denied, match="make env"):
        keycloak.members("xa-a")


def test_without_secret_nothing_is_asked(monkeypatch):
    monkeypatch.setattr(keycloak, "settings", dataclasses.replace(keycloak.settings, keycloak_secret=""))
    assert keycloak.members("xa-a") is None
    assert keycloak.holders("xa-a", "manager") is None
