# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử danh sách tài khoản demo mở bằng mã PIN (ADR 0113): tắt khi không có mã, mã sai được tính và báo số
# lượt còn, đủ lượt thì khóa tạm kể cả mã đúng, khóa tăng dần tới trần, mã đúng xóa đếm, phản hồi không được
# lưu đệm, danh sách chỉ gồm tài khoản demo đang bật kèm vai trò cao nhất và nhãn OTP. CSDL và Keycloak thay
# bằng bản giả.

import dataclasses
import time

import pytest
from fastapi.testclient import TestClient

from app import config, db, demo_otp, demo_routes, login_admin, user_keycloak
from app.demo_pin import ATTEMPTS_PER_LOCK, PinGate
from app.main import app

client = TestClient(app)
ROWS = [
    ("user.khac", "don-vi-khac", "Đơn vị khác", True, ["user"], False, False),
    ("user.a", "xa-a", "Xã Thanh Đông", False, ["user"], False, True),
    ("manager.a", "xa-a", "Xã Thanh Đông", False, ["manager", "user"], False, True),
    ("admin2.a", "xa-a", "Xã Thanh Đông", False, ["tenant_admin", "user"], True, True),
    ("admin.tinh", "tinh-mau", "Tỉnh Thanh Lam", True, ["tenant_admin", "user"], False, True),
]


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch) -> Clock:
    tick = Clock()
    monkeypatch.setattr(demo_routes, "gate", PinGate("2468", tick))
    secret = "mat-khau-demo"  # noqa: S105 (mật khẩu giả)
    monkeypatch.setattr(
        demo_routes, "settings", dataclasses.replace(demo_routes.settings, demo_password=secret)
    )
    monkeypatch.setattr(user_keycloak, "demo_subs", lambda: {"s1", "s2"})
    monkeypatch.setattr(db, "_read", lambda query, what: ROWS)
    monkeypatch.setattr(login_admin, "configured", lambda: True)
    monkeypatch.setattr(login_admin, "group_id", lambda tenant: f"g-{tenant}")
    monkeypatch.setattr(
        login_admin, "group_roles", lambda group: {"otp_required"} if group == "g-don-vi-khac" else set()
    )
    return tick


def _post(pin: str):
    return client.post("/v1/demo-accounts", json={"pin": pin})


def test_off_without_pin(monkeypatch):
    monkeypatch.setattr(demo_routes, "gate", PinGate(""))
    state = client.get("/v1/demo-accounts")
    assert state.status_code == 200 and state.json() == {"enabled": False, "pin": False}
    assert state.headers["cache-control"] == "no-store"
    assert _post("1234").status_code == 404


def test_right_pin_lists_demo_accounts(clock):
    assert client.get("/v1/demo-accounts").json() == {"enabled": True, "pin": True}
    response = _post("2468")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["password"] == "mat-khau-demo"  # noqa: S105 (mật khẩu giả)
    # Org chạy bản cài trước, đơn vị gốc trước đơn vị con, vai trò cao trước; org khác xếp cuối.
    assert [a["username"] for a in body["accounts"]] == [
        "admin.tinh",
        "admin2.a",
        "manager.a",
        "user.a",
        "user.khac",
    ]
    found = {a["username"]: (a["role"], a["otp"], a["root"], a["unit"]) for a in body["accounts"]}
    assert found == {
        "admin.tinh": ("tenant_admin", False, True, "Tỉnh Thanh Lam"),
        "manager.a": ("manager", True, False, "Xã Thanh Đông"),
        "user.a": ("user", False, False, "Xã Thanh Đông"),
        "admin2.a": ("tenant_admin", True, False, "Xã Thanh Đông"),
        "user.khac": ("user", True, True, "Đơn vị khác"),
    }


def test_wrong_pin_counts_then_locks(clock):
    for left in range(ATTEMPTS_PER_LOCK - 1, 0, -1):
        response = _post("0000")
        assert response.status_code == 403
        assert f"còn {left} lần" in response.json()["error"]
    assert _post("0000").status_code == 429
    # Đang khóa thì mã đúng cũng chờ, và không lộ danh sách.
    locked = _post("2468")
    assert locked.status_code == 429 and "1 phút" in locked.json()["error"]
    clock.now += 61
    assert _post("2468").status_code == 200


def test_lock_grows_and_caps():
    tick = Clock()
    gate = PinGate("2468", tick)
    waits = []
    for _ in range(8):
        for _ in range(ATTEMPTS_PER_LOCK):
            outcome, _, wait = gate.check("0000")
        assert outcome == "locked"
        waits.append(wait)
        tick.now += wait + 1
    assert waits == [60, 120, 240, 480, 960, 1800, 1800, 1800]


def test_right_pin_clears_stray_misses_but_keeps_lock_rounds():
    tick = Clock()
    gate = PinGate("2468", tick)
    for _ in range(ATTEMPTS_PER_LOCK - 1):
        gate.check("0000")
    assert gate.check("2468")[0] == "ok"
    assert gate.check("0000") == ("wrong", ATTEMPTS_PER_LOCK - 1, 0)
    # Đủ một vòng thì khóa 1 phút; nhập đúng sau đó không đưa vòng sau về lại 1 phút.
    for _ in range(ATTEMPTS_PER_LOCK - 1):
        outcome, _, wait = gate.check("0000")
    assert (outcome, wait) == ("locked", 60)
    tick.now += 61
    assert gate.check("2468")[0] == "ok"
    for _ in range(ATTEMPTS_PER_LOCK):
        outcome, _, wait = gate.check("0000")
    assert (outcome, wait) == ("locked", 120)


def test_pin_must_be_four_digits(clock):
    for pin in ("123", "12345", "abcd", " 2468"):
        assert _post(pin).status_code == 422
    # Thân sai dạng không tốn lượt.
    assert clock and demo_routes.gate.check("0000")[1] == ATTEMPTS_PER_LOCK - 1


def test_pin_install_needs_pin_and_missing_pin_costs_nothing(clock):
    missing = client.post("/v1/demo-accounts", json={})
    assert missing.status_code == 403 and "Cần mã PIN" in missing.json()["error"]
    assert demo_routes.gate.check("0000")[1] == ATTEMPTS_PER_LOCK - 1


def test_local_install_opens_without_pin(clock, monkeypatch):
    monkeypatch.setattr(demo_routes, "gate", PinGate(""))
    local = dataclasses.replace(demo_routes.settings, demo_local=True)
    monkeypatch.setattr(demo_routes, "settings", local)
    assert client.get("/v1/demo-accounts").json() == {"enabled": True, "pin": False}
    response = client.post("/v1/demo-accounts", json={})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["password"] == "mat-khau-demo"  # noqa: S105 (mật khẩu giả)
    assert "user.a" in [a["username"] for a in response.json()["accounts"]]
    # Không có mật khẩu demo thì không có gì để điền: tắt như bản cài thường.
    monkeypatch.setattr(demo_routes, "settings", dataclasses.replace(local, demo_password=""))
    assert client.get("/v1/demo-accounts").json() == {"enabled": False, "pin": False}
    assert client.post("/v1/demo-accounts", json={}).status_code == 404


def test_local_install_with_pin_still_asks_for_it(clock, monkeypatch):
    monkeypatch.setattr(demo_routes, "settings", dataclasses.replace(demo_routes.settings, demo_local=True))
    assert client.get("/v1/demo-accounts").json() == {"enabled": True, "pin": True}
    assert client.post("/v1/demo-accounts", json={}).status_code == 403


@pytest.mark.parametrize(
    ("url", "bind", "local"),
    [
        ("http://localhost:9080", "127.0.0.1", True),
        ("http://tinh.localhost:9080/", "127.0.0.1", True),
        ("http://dmt.localhost:9180", "localhost", True),
        ("http://127.0.0.1:9180", "::1", True),
        ("http://localhost:9080", "0.0.0.0", False),  # noqa: S104 (bind mọi địa chỉ thì không cục bộ)
        ("http://localhost:9080", "", False),
        ("https://tinh.4-193-205-145.sslip.io", "127.0.0.1", False),
        ("http://localhost.example.com", "127.0.0.1", False),
        ("http://evil-localhost:9080", "127.0.0.1", False),
    ],
)
def test_local_only_needs_loopback_url_and_bind(url, bind, local):
    assert config._local_only(url, bind) is local


def test_otp_code_matches_rfc_6238():
    # Vectơ thử của RFC 6238 (SHA1): 8 số là 94287082 ở giây 59, 6 số cuối là mã của Keycloak.
    assert demo_otp.code("12345678901234567890", 59) == "287082"
    assert demo_otp.code("12345678901234567890", 1111111109) == "081804"


def test_otp_only_on_local_install_without_pin(clock, monkeypatch):
    secret = "khoa-otp-demo"  # noqa: S105 (khóa giả)
    with_secret = dataclasses.replace(demo_routes.settings, demo_otp_secret=secret)
    monkeypatch.setattr(demo_routes, "settings", with_secret)
    # Bản cài có mã PIN (clock đặt mã 2468) hay không chạy riêng trên máy này: không điền OTP.
    assert client.post("/v1/demo-accounts/otp").status_code == 404
    monkeypatch.setattr(demo_routes, "gate", PinGate(""))
    monkeypatch.setattr(demo_routes, "settings", dataclasses.replace(with_secret, demo_local=True))
    response = client.post("/v1/demo-accounts/otp")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert response.json()["code"] in {demo_otp.code(secret), demo_otp.code(secret, time.time() - 1)}
    # Thiếu khóa OTP thì không có gì để điền.
    monkeypatch.setattr(
        demo_routes, "settings", dataclasses.replace(with_secret, demo_local=True, demo_otp_secret="")
    )
    assert client.post("/v1/demo-accounts/otp").status_code == 404
