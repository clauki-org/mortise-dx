# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử API của trang thiết lập lần đầu qua route (ADR 0109): mã sai được tính và báo số lượt còn, đủ lượt
# thì khóa tạm (429, mã đúng cũng chờ), hết khóa tạm thì mã đúng dùng được, mã hết hạn, dùng lại mã sau khi
# xong, mọi đường trả 410 sau khi khóa và 404 trên bản cài không có bước này, lần gửi trùng lúc nhận 409, dữ
# liệu sai bị từ chối trước khi tốn lượt hay gọi Keycloak, tên đăng nhập đã có không tốn lượt, quản trị đầu
# tiên là tenant_admin ở tenant gốc với mật khẩu tạm, tạo ở trạng thái tắt và chỉ bật sau khi CSDL ghi xong;
# lỗi Keycloak bất kỳ giữa chừng thì xóa bù. CSDL thay bằng bản giả giữ đúng các chuyển trạng thái của
# core.setup_check, core.setup_begin; ngữ nghĩa thật của chúng (NOWAIT, trigger khóa) kiểm ở
# core/postgres/tests/setup.sql. Keycloak thay bằng bản giả.

import pytest
from fastapi.testclient import TestClient

from app import setup_store, user_keycloak
from app.main import app
from app.policy import Denied
from app.setup_rules import BUSY, App, code_hash
from app.user_keycloak import Account

CODE = "ABCD-EFGH-JKMN-PQRS-TUVW"
SUB = "00000000-0000-4000-8000-000000000001"
APPS = [
    App("supplies", "Kho", None, (), False),
    App("field", "Hiện trường", None, ("supplies",), False),
    App("letters", "Công văn", None, (), False),
]
client = TestClient(app)


@pytest.fixture
def state(monkeypatch) -> dict:
    s = {
        "row": True,
        "hash": code_hash(CODE),
        "max": 3,
        "failed": 0,
        "locked": False,
        "expired": False,
        "done": False,
        "busy": False,
        "kc": [],
        "users": set(),
        "dropped": [],
        "finished": None,
        "fail_finish": False,
        "fail_password": False,
    }

    def outcome(hashed):
        if not s["row"]:
            return "none"
        if s["done"]:
            return "done"
        if s["expired"]:
            return "expired"
        if s["locked"]:
            return "locked"
        return "ok" if hashed == s["hash"] else "wrong"

    def check(hashed):
        if s["busy"]:
            raise Denied(409, BUSY)
        result = outcome(hashed)
        if result == "locked":
            return result, 0, 90
        if result == "wrong":
            s["failed"] += 1
            if s["failed"] % s["max"] == 0:
                s["locked"] = True
                return "locked", 0, 60
        return result, s["max"] - s["failed"] % s["max"], 0

    def complete(hashed, org_name, plan, create_admin, drop_admin, enable_admin):
        from app.setup_rules import refuse

        if s["busy"]:
            raise Denied(409, BUSY)
        refuse(outcome(hashed))
        steps = plan(APPS)
        account = create_admin("org")
        if s["fail_finish"]:
            drop_admin(account.sub)
            raise Denied(503, "CSDL lỗi")
        s["done"] = True
        s["finished"] = (org_name, steps, account)
        enable_admin(account.sub)
        return account

    def create(username, name, email, tenant, enabled=True):
        if username in s["users"]:
            raise Denied(409, f"Tên đăng nhập {username} hay email này đã có")
        s["kc"].append(("create", username, name, email, tenant, enabled))
        return SUB

    def set_password(sub, password):
        if s["fail_password"]:
            raise RuntimeError("Keycloak ngắt kết nối")
        s["kc"].append(("password", len(password)))

    def status():
        return "open" if outcome("") in ("ok", "wrong") else outcome("")

    monkeypatch.setattr(setup_store, "status", status)
    monkeypatch.setattr(setup_store, "check", check)
    monkeypatch.setattr(setup_store, "apps", lambda: APPS if outcome("") in ("ok", "wrong") else [])
    monkeypatch.setattr(setup_store, "complete", complete)
    monkeypatch.setattr(user_keycloak, "create", create)
    monkeypatch.setattr(user_keycloak, "set_password", set_password)
    monkeypatch.setattr(user_keycloak, "set_enabled", lambda sub, on: s["kc"].append(("enabled", on)))
    monkeypatch.setattr(
        user_keycloak, "change_roles", lambda sub, add, remove: s["kc"].append(("roles", sorted(add)))
    )
    monkeypatch.setattr(
        user_keycloak,
        "account",
        lambda sub, tenant: Account(
            sub, tenant, "admin.bacha", "Quản trị", ("tenant_admin", "user"), False, True
        ),
    )
    monkeypatch.setattr(user_keycloak, "delete", lambda sub: s["dropped"].append(sub))
    return s


def body(**changes) -> dict:
    data = {
        "code": CODE,
        "org_name": "Công ty Điện lạnh Bắc Hà",
        "apps": ["supplies", "field", "letters"],
        "admin": {"username": "admin.bacha", "display_name": "Quản trị Bắc Hà"},
    }
    return {**data, **changes}


def test_open_install_reports_open(state):
    assert client.get("/v1/setup").json() == {"state": "open"}


def test_install_without_setup_refuses_every_route(state):
    state["row"] = False
    assert client.get("/v1/setup").status_code == 404
    assert client.post("/v1/setup/code", json={"code": CODE}).status_code == 404
    assert client.post("/v1/setup/complete", json=body()).status_code == 404
    assert state["kc"] == []


def test_right_code_lists_packages_wrong_code_counts(state):
    wrong = client.post("/v1/setup/code", json={"code": "ZZZZ-ZZZZ-ZZZZ-ZZZZ-ZZZZ"})
    assert wrong.status_code == 403
    assert "còn 2 lần" in wrong.json()["error"]
    right = client.post("/v1/setup/code", json={"code": CODE.lower().replace("-", " ")})
    assert right.status_code == 200
    assert [a["app"] for a in right.json()["apps"]] == ["supplies", "field", "letters"]
    assert state["failed"] == 1


def test_wrong_codes_lock_for_a_while_then_the_right_code_works(state):
    for _ in range(2):
        assert client.post("/v1/setup/code", json={"code": "WRONG"}).status_code == 403
    third = client.post("/v1/setup/code", json={"code": "WRONG"})
    assert third.status_code == 429
    assert "1 phút" in third.json()["error"]
    locked = client.post("/v1/setup/code", json={"code": CODE})
    assert locked.status_code == 429
    assert "2 phút" in locked.json()["error"]
    assert client.post("/v1/setup/complete", json=body()).status_code == 429
    assert state["kc"] == []
    # Khóa tạm không phải khóa vĩnh viễn: hết giờ thì chính mã đó dùng được, không cần cấp mã mới.
    state["locked"] = False
    assert client.post("/v1/setup/code", json={"code": CODE}).status_code == 200
    assert client.get("/v1/setup").json() == {"state": "open"}


def test_expired_code_is_refused(state):
    state["expired"] = True
    response = client.post("/v1/setup/complete", json=body())
    assert response.status_code == 403
    assert "hết hạn" in response.json()["error"]
    assert state["kc"] == []


def test_complete_creates_tenant_admin_and_enables_chosen_packages(state):
    response = client.post("/v1/setup/complete", json=body())
    assert response.status_code == 201
    done = response.json()
    assert done["org_name"] == "Công ty Điện lạnh Bắc Hà"
    assert done["user"]["roles"] == ["tenant_admin", "user"]
    assert len(done["password"]) == 14
    # Tạo ở trạng thái tắt, chỉ bật sau khi CSDL ghi xong.
    assert state["kc"] == [
        ("create", "admin.bacha", "Quản trị Bắc Hà", None, "org", False),
        ("password", 14),
        ("roles", ["tenant_admin"]),
        ("enabled", True),
    ]
    org_name, steps, _ = state["finished"]
    assert org_name == "Công ty Điện lạnh Bắc Hà"
    # Gói cần trước gói dùng, để trigger app_states_guard nhận.
    assert steps == [("supplies", True), ("field", True), ("letters", True)]


def test_reusing_the_code_after_completion_is_refused_everywhere(state):
    assert client.post("/v1/setup/complete", json=body()).status_code == 201
    calls = len(state["kc"])
    assert client.get("/v1/setup").status_code == 410
    assert client.post("/v1/setup/code", json={"code": CODE}).status_code == 410
    again = client.post("/v1/setup/complete", json=body(org_name="Tên khác"))
    assert again.status_code == 410
    assert "đã khóa" in again.json()["error"]
    assert len(state["kc"]) == calls


def test_concurrent_submission_gets_409_without_keycloak_call(state):
    state["busy"] = True
    response = client.post("/v1/setup/complete", json=body())
    assert response.status_code == 409
    assert state["kc"] == []


@pytest.mark.parametrize(
    "changes",
    [
        {"org_name": "   "},
        {"admin": {"username": "A B", "display_name": "X"}},
        {"admin": {"username": "admin.x", "display_name": "X", "email": "khong-phai-email"}},
        {"admin": {"username": "admin.x", "display_name": "X", "roles": ["manager"]}},
        {"tenant": "khac"},
    ],
)
def test_bad_input_is_refused_before_any_attempt_or_keycloak_call(state, changes):
    # Khóa lạ (vai trò, tenant) bị từ chối ở bước đọc thân (422), như mọi API của workflow-api.
    assert client.post("/v1/setup/complete", json=body(**changes)).status_code in (400, 422)
    assert state["failed"] == 0
    assert state["kc"] == []


def test_package_without_its_requirement_is_refused_before_keycloak(state):
    response = client.post("/v1/setup/complete", json=body(apps=["field"]))
    assert response.status_code == 400
    assert "cần gói Kho" in response.json()["error"]
    assert state["kc"] == [] and not state["done"]


def test_unknown_package_is_refused(state):
    assert client.post("/v1/setup/complete", json=body(apps=["no-such"])).status_code == 400


def test_taken_username_keeps_setup_open_without_spending_an_attempt(state):
    state["users"].add("admin.bacha")
    response = client.post("/v1/setup/complete", json=body())
    assert response.status_code == 409
    assert state["failed"] == 0 and not state["done"]
    assert client.get("/v1/setup").json() == {"state": "open"}


def test_database_failure_after_keycloak_drops_the_new_account(state):
    state["fail_finish"] = True
    response = client.post("/v1/setup/complete", json=body())
    assert response.status_code == 503
    assert state["dropped"] == [SUB]
    assert "password" not in response.json()


def test_any_keycloak_error_while_preparing_the_account_drops_it(state):
    state["fail_password"] = True
    with pytest.raises(RuntimeError):
        client.post("/v1/setup/complete", json=body())
    assert state["dropped"] == [SUB]
    assert not state["done"]
    assert ("enabled", True) not in state["kc"]
