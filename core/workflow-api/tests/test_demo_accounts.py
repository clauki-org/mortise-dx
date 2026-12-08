# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử danh sách tài khoản demo mở bằng mã PIN (ADR 0113): tắt khi không có mã, mã sai được tính và báo số
# lượt còn, đủ lượt thì khóa tạm kể cả mã đúng, khóa tăng dần tới trần, mã đúng xóa đếm, phản hồi không được
# lưu đệm, danh sách chỉ gồm tài khoản demo đang bật của org chạy bản cài kèm vai trò cao nhất, nhãn OTP
# và tên vai trò theo thương hiệu của org; mã OTP demo chỉ trả khi kèm đúng mã PIN (lần sai tính chung với
# danh sách) hay ở bản cài cục bộ không đặt mã, và chỉ cho tài khoản demo còn khóa OTP chung. CSDL và
# Keycloak thay bằng bản giả.

import dataclasses
import time

import pytest
from fastapi.testclient import TestClient

from app import config, db, demo_otp, demo_routes, login_admin, role_labels, user_keycloak
from app.demo_pin import ATTEMPTS_PER_LOCK, PinGate
from app.main import app

client = TestClient(app)
ROWS = [
    ("user.khac", "don-vi-khac", "Đơn vị khác", True, ["user"], False),
    ("user.a", "xa-a", "Xã Thanh Đông", False, ["user"], False),
    ("manager.a", "xa-a", "Xã Thanh Đông", False, ["manager", "user"], False),
    ("admin2.a", "xa-a", "Xã Thanh Đông", False, ["tenant_admin", "user"], True),
    ("admin.tinh", "tinh-mau", "Tỉnh Thanh Lam", True, ["tenant_admin", "user"], False),
]
# Org gốc của từng đơn vị, thay cho truy vấn đệ quy trên core.tenants.
ROOT_OF = {"don-vi-khac": "don-vi-khac", "xa-a": "tinh-mau", "tinh-mau": "tinh-mau"}


class FakeConnection:
    """Trả ROWS kèm cột cuối "thuộc org" như truy vấn ACCOUNTS tính theo tham số org."""

    def run(self, sql, subs, org):
        return [(*row, ROOT_OF[row[1]] == org) for row in ROWS]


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
        demo_routes,
        "settings",
        dataclasses.replace(demo_routes.settings, demo_password=secret, org_tenant="tinh-mau"),
    )
    # Thương hiệu không ghi tên vai trò: danh sách mang tên trung tính.
    monkeypatch.setattr(role_labels, "_file_labels", dict)
    monkeypatch.setattr(role_labels, "_record", lambda: None)
    monkeypatch.setattr(user_keycloak, "demo_subs", lambda: {"s1", "s2"})
    monkeypatch.setattr(db, "_read", lambda query, what: query(FakeConnection()))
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
    # Chỉ tài khoản của org chạy bản cài (tinh-mau và xã con); đơn vị gốc trước đơn vị con, vai trò cao trước.
    assert [a["username"] for a in body["accounts"]] == ["admin.tinh", "admin2.a", "manager.a", "user.a"]
    found = {a["username"]: (a["role"], a["otp"], a["root"], a["unit"]) for a in body["accounts"]}
    assert found == {
        "admin.tinh": ("tenant_admin", False, True, "Tỉnh Thanh Lam"),
        "manager.a": ("manager", True, False, "Xã Thanh Đông"),
        "user.a": ("user", False, False, "Xã Thanh Đông"),
        "admin2.a": ("tenant_admin", True, False, "Xã Thanh Đông"),
    }
    assert body["role_labels"] == {
        "user": "Thành viên",
        "manager": "Người duyệt",
        "tenant_admin": "Quản trị đơn vị",
        "rollup_reader": "Xem số tổng hợp",
    }


def test_install_without_org_lists_every_demo_account(clock, monkeypatch):
    # Chưa khai org thì không biết tài khoản nào là của mình: liệt kê hết, kể cả org khác; đơn vị gốc trước.
    monkeypatch.setattr(demo_routes, "settings", dataclasses.replace(demo_routes.settings, org_tenant=""))
    accounts = _post("2468").json()["accounts"]
    assert [a["username"] for a in accounts] == ["admin.tinh", "user.khac", "admin2.a", "manager.a", "user.a"]
    assert accounts[1]["otp"] is True


def test_other_org_is_hidden_and_its_policy_not_read(clock, monkeypatch):
    # Bản cài của công ty: tài khoản demo của lõi (Tỉnh Thanh Lam) vẫn có cho smoke, e2e nhưng không hiện.
    monkeypatch.setattr(
        demo_routes, "settings", dataclasses.replace(demo_routes.settings, org_tenant="don-vi-khac")
    )
    asked = []
    monkeypatch.setattr(login_admin, "group_id", lambda tenant: asked.append(tenant) or f"g-{tenant}")
    accounts = _post("2468").json()["accounts"]
    assert [a["username"] for a in accounts] == ["user.khac"]
    assert asked == ["don-vi-khac"]


def test_role_labels_follow_org_branding(clock, monkeypatch):
    monkeypatch.setattr(role_labels, "_file_labels", lambda: {"user": "Cán bộ", "manager": "Lãnh đạo"})
    monkeypatch.setattr(role_labels, "_record", lambda: {"role_labels": {"user": "Nhân viên"}})
    labels = _post("2468").json()["role_labels"]
    assert labels == {
        "user": "Nhân viên",
        "manager": "Lãnh đạo",
        "tenant_admin": "Quản trị đơn vị",
        "rollup_reader": "Xem số tổng hợp",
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


def test_public_install_opens_only_when_asked(clock, monkeypatch):
    monkeypatch.setattr(demo_routes, "gate", PinGate(""))
    public = dataclasses.replace(demo_routes.settings, demo_local=False, demo_open=False)
    monkeypatch.setattr(demo_routes, "settings", public)
    assert client.get("/v1/demo-accounts").json() == {"enabled": False, "pin": False}
    assert client.post("/v1/demo-accounts", json={}).status_code == 404
    monkeypatch.setattr(demo_routes, "settings", dataclasses.replace(public, demo_open=True))
    assert client.get("/v1/demo-accounts").json() == {"enabled": True, "pin": False}
    response = client.post("/v1/demo-accounts", json={})
    assert response.status_code == 200
    assert "user.a" in [a["username"] for a in response.json()["accounts"]]


def test_open_install_with_pin_still_asks_for_it(clock, monkeypatch):
    opened = dataclasses.replace(demo_routes.settings, demo_local=False, demo_open=True)
    monkeypatch.setattr(demo_routes, "settings", opened)
    assert client.get("/v1/demo-accounts").json() == {"enabled": True, "pin": True}
    assert client.post("/v1/demo-accounts", json={}).status_code == 403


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


# Tài khoản demo còn khóa OTP chung, như `make seed` gắn; tài khoản khác (tự tạo, hay demo đã cài lại OTP)
# không có.
DEMO_OTP_USERS = {"manager.a", "admin2.a"}


class Keycloak:
    """Thay user_keycloak.shares_demo_otp, ghi lại tên được hỏi để biết lời gọi nào chạm tới Keycloak."""

    def __init__(self):
        self.asked: list[str] = []

    def __call__(self, username: str) -> bool:
        self.asked.append(username)
        return username in DEMO_OTP_USERS


@pytest.fixture
def keycloak(monkeypatch) -> Keycloak:
    fake = Keycloak()
    monkeypatch.setattr(user_keycloak, "configured", lambda: True)
    monkeypatch.setattr(user_keycloak, "shares_demo_otp", fake)
    return fake


@pytest.fixture
def otp_secret(clock, keycloak, monkeypatch) -> str:
    secret = "khoa-otp-demo"  # noqa: S105 (khóa giả)
    monkeypatch.setattr(
        demo_routes, "settings", dataclasses.replace(demo_routes.settings, demo_otp_secret=secret)
    )
    return secret


def _otp(pin: str | None = None, username: str | None = "manager.a"):
    body = {} if pin is None else {"pin": pin}
    if username is not None:
        body["username"] = username
    return client.post("/v1/demo-accounts/otp", json=body)


def _current(secret: str) -> set[str]:
    return {demo_otp.code(secret), demo_otp.code(secret, time.time() - 1)}


def test_otp_after_right_pin(otp_secret):
    # Bản cài có mã PIN (clock đặt 2468), không chạy riêng trên máy này: mã đúng mới có OTP.
    response = _otp("2468")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert response.json()["code"] in _current(otp_secret)


def test_otp_needs_pin_and_missing_pin_costs_nothing(otp_secret, keycloak):
    for missing in (_otp(), client.post("/v1/demo-accounts/otp")):
        assert missing.status_code == 403 and "code" not in missing.json()
    for pin in ("123", "abcd"):
        assert _otp(pin).status_code == 422
    assert demo_routes.gate.check("0000")[1] == ATTEMPTS_PER_LOCK - 1
    # Chưa qua mã PIN thì chưa hỏi Keycloak: người không có mã không dò được tên nào là tài khoản demo.
    assert keycloak.asked == []


def test_otp_wrong_pin_shares_the_list_lock(otp_secret, clock, keycloak):
    # Lần sai ở hai đường cộng vào một bộ đếm: đường OTP không cho thêm lượt dò mã.
    for attempt in range(ATTEMPTS_PER_LOCK - 1):
        wrong = _otp("0000") if attempt % 2 else _post("0000")
        assert wrong.status_code == 403 and "code" not in wrong.json()
    assert _otp("0000").status_code == 429
    # Đang khóa thì mã đúng cũng chờ, ở cả hai đường.
    assert _otp("2468").status_code == 429
    assert _post("2468").status_code == 429
    assert keycloak.asked == []
    clock.now += 61
    assert _otp("2468").json()["code"] in _current(otp_secret)


def test_otp_only_for_demo_accounts_with_the_shared_key(otp_secret, keycloak):
    # Tài khoản tự tạo có khóa OTP riêng: mã của khóa chung điền vào là sai, nên không trả. 404 chứ không 403,
    # để trang OTP không bỏ mã PIN đã giữ.
    for other in ("nguoi.duyet.moi", "user.a"):
        response = _otp("2468", other)
        assert response.status_code == 404 and "code" not in response.json()
    # Thiếu tên (script cũ còn trong bộ đệm) cũng không có mã, và không hỏi Keycloak.
    assert _otp("2468", None).status_code == 404
    assert _otp("2468", "  ").status_code == 404
    assert keycloak.asked == ["nguoi.duyet.moi", "user.a"]
    # Mã PIN đúng xóa đếm, nên tên không phải tài khoản demo không tốn lượt sai.
    assert demo_routes.gate.check("0000")[1] == ATTEMPTS_PER_LOCK - 1
    # Tên gõ hoa hay thừa khoảng trắng vẫn là cùng tài khoản: Keycloak lưu tên chữ thường.
    assert _otp("2468", " Manager.A ").json()["code"] in _current(otp_secret)
    assert keycloak.asked[-1] == "manager.a"
    assert _otp("2468", "x" * 256).status_code == 422


def test_otp_off_when_accounts_cannot_be_checked(otp_secret, monkeypatch):
    # Thiếu tài khoản dịch vụ đọc Keycloak thì không biết tên nào dùng khóa chung: không điền.
    monkeypatch.setattr(user_keycloak, "configured", lambda: False)
    assert _otp("2468").status_code == 404


def test_otp_off_without_pin_or_secret(otp_secret, monkeypatch, keycloak):
    # Bản cài không đặt mã PIN, không chạy riêng trên máy này: không điền OTP, mã nào cũng 404.
    monkeypatch.setattr(demo_routes, "gate", PinGate(""))
    assert _otp("2468").status_code == 404
    assert client.post("/v1/demo-accounts/otp").status_code == 404
    # Thiếu khóa OTP thì 404 trước khi kiểm mã: mã sai không tốn lượt.
    gate = PinGate("2468")
    monkeypatch.setattr(demo_routes, "gate", gate)
    no_secret = dataclasses.replace(demo_routes.settings, demo_otp_secret="")
    monkeypatch.setattr(demo_routes, "settings", no_secret)
    assert _otp("0000").status_code == 404
    assert gate.check("0000")[1] == ATTEMPTS_PER_LOCK - 1
    assert keycloak.asked == []


def test_otp_on_local_install(otp_secret, monkeypatch):
    local = dataclasses.replace(demo_routes.settings, demo_local=True)
    monkeypatch.setattr(demo_routes, "settings", local)
    # Bản cài cục bộ có đặt mã PIN vẫn đòi mã, như danh sách.
    assert _otp().status_code == 403
    assert _otp("2468").json()["code"] in _current(otp_secret)
    # Không đặt mã: trả luôn cho tài khoản demo, không cần mã.
    monkeypatch.setattr(demo_routes, "gate", PinGate(""))
    response = _otp()
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert response.json()["code"] in _current(otp_secret)
    # Tài khoản khác ở trang OTP của bản cài cục bộ: không điền, đúng lỗi đã gặp với người duyệt tự tạo.
    assert _otp(username="nguoi.duyet.moi").status_code == 404
    assert client.post("/v1/demo-accounts/otp").status_code == 404
    monkeypatch.setattr(demo_routes, "settings", dataclasses.replace(local, demo_otp_secret=""))
    assert _otp().status_code == 404


def test_shares_demo_otp_reads_email_and_key_label(monkeypatch):
    # Bản giả của API quản trị Keycloak: tìm theo exact, đọc email rồi nhãn khóa OTP của đúng tài khoản.
    users = {
        "manager.a": {
            "id": "s-ma",
            "username": "manager.a",
            "email": "manager.a@demo.invalid",
            "enabled": True,
        },
        "manager.b": {
            "id": "s-mb",
            "username": "manager.b",
            "email": "manager.b@demo.invalid",
            "enabled": True,
        },
        "khoa.a": {"id": "s-ka", "username": "khoa.a", "email": "khoa.a@demo.invalid", "enabled": False},
        "duyet.moi": {
            "id": "s-dm",
            "username": "duyet.moi",
            "email": "duyet.moi@xa-a.gov.vn",
            "enabled": True,
        },
    }
    labels = {"s-ma": "demo", "s-mb": "Điện thoại của tôi", "s-ka": "demo", "s-dm": "demo"}
    calls = []

    def fake_call(method, path, body=None, params=None, missing_ok=False):
        calls.append((path, params))
        if path.endswith("/credentials"):
            sub = path.split("/")[-2]
            return [{"type": "password"}, {"type": "otp", "userLabel": labels[sub]}]
        found = users.get(params["username"])
        return [found] if found else []

    monkeypatch.setattr(user_keycloak, "_call", fake_call)
    assert user_keycloak.shares_demo_otp("manager.a") is True
    assert calls[0][1]["exact"] == "true"
    # Demo đã cài lại OTP bằng ứng dụng riêng, demo bị khóa, tài khoản tự tạo (email thật), tên không có.
    for username in ("manager.b", "khoa.a", "duyet.moi", "khong.co"):
        assert user_keycloak.shares_demo_otp(username) is False
