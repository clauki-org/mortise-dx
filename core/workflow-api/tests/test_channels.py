# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử API "Cài đặt thông báo" (ADR 0085) qua route: địa chỉ chỉ lấy từ claim đã xác minh, không bật được
# email khi không có địa chỉ, mọi câu dùng tenant và sub của token, địa chỉ đẩy lạ bị từ chối trước khi ghi.
# CSDL được thay bằng bản giả.

import pytest
from fastapi.testclient import TestClient

from app import channel_store, webpush
from app.auth import caller_from_claims, caller_from_token
from app.main import app
from app.policy import Caller

CALLER = Caller(
    sub="s-1", username="manager.a", tenant="xa-a", roles=frozenset({"user"}), email="manager.a@demo.invalid"
)
P256DH = "B" + "A" * 86
AUTH = "MDEyMzQ1Njc4OWFiY2RlZg"


@pytest.fixture
def stack(monkeypatch):
    state = {"caller": CALLER, "calls": []}

    def record(name):
        def call(*args):
            state["calls"].append((name, *args))
            return ("manager.a@demo.invalid", True) if name == "settings_of" else False

        return call

    for name in ("settings_of", "choose_email", "subscribe", "unsubscribe", "subscribed"):
        monkeypatch.setattr(channel_store, name, record(name))
    monkeypatch.setattr(webpush, "configured", lambda: True)
    monkeypatch.setattr(webpush, "public_key", lambda: "PUBLIC")
    monkeypatch.setattr(webpush, "check_keys", lambda p, a: None)
    app.dependency_overrides[caller_from_token] = lambda: state["caller"]
    yield state
    app.dependency_overrides.clear()


def test_settings_use_the_token_address(stack):
    response = TestClient(app).get("/v1/workflow/notification-settings")
    assert response.status_code == 200
    assert response.json()["email"]["address"] == "manager.a@demo.invalid"
    assert response.json()["push"] == {"key": "PUBLIC", "subscribed": False}
    assert stack["calls"][0] == ("settings_of", "xa-a", "s-1", "manager.a@demo.invalid")


def test_email_cannot_be_turned_on_without_an_address(stack):
    stack["caller"] = Caller(sub="s-2", username="u", tenant="xa-a", roles=frozenset({"user"}))
    client = TestClient(app)
    assert client.put("/v1/workflow/notification-settings", json={"email": True}).status_code == 409
    assert client.put("/v1/workflow/notification-settings", json={"email": False}).status_code == 204
    assert stack["calls"] == [("choose_email", "xa-a", "s-2", None, False)]


def test_unknown_push_service_is_refused_before_writing(stack):
    body = {"endpoint": "https://intranet.local/x", "keys": {"p256dh": P256DH, "auth": AUTH}}
    assert TestClient(app).put("/v1/workflow/push-subscriptions", json=body).status_code == 400
    assert stack["calls"] == []


def test_push_subscription_is_stored_for_the_caller(stack):
    body = {"endpoint": "https://fcm.googleapis.com/fcm/send/x", "keys": {"p256dh": P256DH, "auth": AUTH}}
    client = TestClient(app)
    assert client.put("/v1/workflow/push-subscriptions", json=body).status_code == 204
    assert (
        client.request(
            "DELETE", "/v1/workflow/push-subscriptions", json={"endpoint": body["endpoint"]}
        ).status_code
        == 204
    )
    assert [c[:3] for c in stack["calls"]] == [("subscribe", "xa-a", "s-1"), ("unsubscribe", "xa-a", "s-1")]


@pytest.mark.parametrize(
    ("claims", "expected"),
    [
        ({"email": "a@b.vn", "email_verified": True}, "a@b.vn"),
        ({"email": "a@b.vn", "email_verified": False}, None),
        ({"email": "a@b.vn"}, None),
        ({}, None),
    ],
)
def test_only_verified_email_claims_count(claims, expected):
    base = {"sub": "s", "tenant": ["xa-a"], "realm_access": {"roles": ["user"]}}
    assert caller_from_claims({**base, **claims}, None, frozenset()).email == expected
