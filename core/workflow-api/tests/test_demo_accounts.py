# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử danh sách tài khoản demo mở bằng mã PIN (ADR 0113): tắt khi không có mã, mã sai được tính và báo số
# lượt còn, đủ lượt thì khóa tạm kể cả mã đúng, khóa tăng dần tới trần, mã đúng xóa đếm, phản hồi không được
# lưu đệm, danh sách chỉ gồm tài khoản demo đang bật kèm vai trò cao nhất và nhãn OTP. CSDL và Keycloak thay
# bằng bản giả.

import dataclasses

import pytest
from fastapi.testclient import TestClient

from app import db, demo_routes, login_admin, user_keycloak
from app.demo_pin import ATTEMPTS_PER_LOCK, PinGate
from app.main import app

client = TestClient(app)
ROWS = [
    ("user.k", "tinh-khac", "Tỉnh Bạch Vân", True, ["user"], False, False),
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
        login_admin, "group_roles", lambda group: {"otp_required"} if group == "g-tinh-khac" else set()
    )
    return tick


def _post(pin: str):
    return client.post("/v1/demo-accounts", json={"pin": pin})


def test_off_without_pin(monkeypatch):
    monkeypatch.setattr(demo_routes, "gate", PinGate(""))
    state = client.get("/v1/demo-accounts")
    assert state.status_code == 200 and state.json() == {"enabled": False}
    assert state.headers["cache-control"] == "no-store"
    assert _post("1234").status_code == 404


def test_right_pin_lists_demo_accounts(clock):
    assert client.get("/v1/demo-accounts").json() == {"enabled": True}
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
        "user.k",
    ]
    found = {a["username"]: (a["role"], a["otp"], a["root"], a["unit"]) for a in body["accounts"]}
    assert found == {
        "admin.tinh": ("tenant_admin", False, True, "Tỉnh Thanh Lam"),
        "manager.a": ("manager", True, False, "Xã Thanh Đông"),
        "user.a": ("user", False, False, "Xã Thanh Đông"),
        "admin2.a": ("tenant_admin", True, False, "Xã Thanh Đông"),
        "user.k": ("user", True, True, "Tỉnh Bạch Vân"),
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
