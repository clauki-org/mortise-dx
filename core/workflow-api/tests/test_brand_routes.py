# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử API của trang "Thương hiệu" (ADR 0108) qua route: chỉ quản trị của org chạy bản cài ghi được, logo
# tải lên phải là ảnh sạch của org, màu nhạt bị từ chối, Keycloak lỗi không làm mất bản ghi, bỏ bản ghi trả
# tên trên trang đăng nhập về tên trong branding.json; hai đường công khai không cần token và chỉ trả thương
# hiệu. CSDL và Keycloak được thay bằng bản giả.

import dataclasses
import json

import pytest
from fastapi.testclient import TestClient

from app import brand_keycloak, brand_routes, brand_store
from app.auth import caller_from_token
from app.brand_rules import LOGO_MAX_BYTES, LogoFile
from app.main import app
from app.policy import Caller, Denied

ADMIN = Caller(sub="s-dmt", username="admin.dmt", tenant="dmt", roles=frozenset({"user", "tenant_admin"}))
LOGO_ID = "0b5c3a52-8f43-4f5e-9d0c-3c2a1f7e9b10"
BRANDING = {"name": "Công ty Điện lạnh Bắc Hà", "short_name": "Bắc Hà", "color": "indigo"}


@pytest.fixture
def stack(monkeypatch, tmp_path) -> dict:
    brand_file = tmp_path / "branding.json"
    brand_file.write_text(json.dumps({"name": "Tên trong tệp", "short_name": "Tệp", "color": "blue"}))
    state: dict = {
        "caller": ADMIN,
        "record": None,
        "saved": [],
        "files": {LOGO_ID: LogoFile(tenant="dmt", content_type="image/png", size=2048, status="clean")},
        "names": [],
        "keycloak_error": False,
    }
    configure(monkeypatch, org_tenant="dmt", branding_file=str(brand_file), brand_secret="s")  # noqa: S106 (secret giả)

    def save(tenant, branding, logo, actor, actor_name):
        state["saved"].append((tenant, branding, logo, actor_name))
        state["record"] = {
            "branding": branding,
            "updated_by": actor_name,
            "updated_at": "2026-12-03T00:00:00+00:00",
        }

    def delete(tenant, actor):
        state["record"] = None

    def set_display_name(name):
        if state["keycloak_error"]:
            raise Denied(502, "Keycloak lỗi")
        state["names"].append(name)

    monkeypatch.setattr(brand_store, "record", lambda tenant: state["record"] if tenant == "dmt" else None)
    monkeypatch.setattr(brand_store, "logo_file", lambda file_id: state["files"].get(file_id))
    monkeypatch.setattr(brand_store, "save", save)
    monkeypatch.setattr(brand_store, "delete", delete)
    monkeypatch.setattr(brand_keycloak, "set_display_name", set_display_name)
    app.dependency_overrides[caller_from_token] = lambda: state["caller"]
    yield state
    app.dependency_overrides.clear()


def configure(monkeypatch, **changes) -> None:
    """Đổi cấu hình mà route và client Keycloak đọc, chỉ trong một bài."""
    for module in (brand_routes, brand_keycloak):
        monkeypatch.setattr(module, "settings", dataclasses.replace(module.settings, **changes))


client = TestClient(app)


def test_quan_tri_org_ghi_va_ten_tren_trang_dang_nhap_doi_theo(stack):
    response = client.put("/v1/workflow/branding", json=BRANDING)
    assert response.status_code == 200, response.text
    assert response.json()["record"]["branding"] == BRANDING
    assert response.json()["login_name"] == "ok"
    assert stack["saved"] == [("dmt", BRANDING, None, "admin.dmt")]
    assert stack["names"] == ["Công ty Điện lạnh Bắc Hà"]


@pytest.mark.parametrize(
    "caller",
    [
        dataclasses.replace(ADMIN, roles=frozenset({"user", "manager"})),
        # Quản trị của tenant gốc khác trên cùng bản cài (tài khoản demo của lõi) không đổi được thương hiệu
        # của org.
        dataclasses.replace(ADMIN, tenant="tinh-mau", username="admin.tinh"),
        dataclasses.replace(ADMIN, service=True),
    ],
)
def test_nguoi_khong_phai_quan_tri_org_nhan_403_truoc_khi_ghi(stack, caller):
    stack["caller"] = caller
    assert client.put("/v1/workflow/branding", json=BRANDING).status_code == 403
    assert client.delete("/v1/workflow/branding").status_code == 403
    assert stack["saved"] == [] and stack["names"] == []


def test_chua_khai_org_thi_503_kem_cach_bat(stack, monkeypatch):
    configure(monkeypatch, org_tenant="")
    response = client.get("/v1/workflow/branding")
    assert response.status_code == 503
    assert "MORTISE_ORG_TENANT" in response.json()["error"]
    assert client.get("/v1/branding").status_code == 404


def test_logo_tai_len_phai_la_anh_sach_cua_org(stack):
    stack["files"]["11111111-1111-4111-8111-111111111111"] = LogoFile("xa-a", "image/png", 10, "clean")
    stack["files"]["22222222-2222-4222-8222-222222222222"] = LogoFile("dmt", "image/svg+xml", 10, "clean")
    stack["files"]["33333333-3333-4333-8333-333333333333"] = LogoFile(
        "dmt", "image/png", LOGO_MAX_BYTES + 1, "clean"
    )
    stack["files"]["44444444-4444-4444-8444-444444444444"] = LogoFile("dmt", "image/png", 10, "unscanned")
    for file_id, reason in (
        ("11111111-1111-4111-8111-111111111111", "Không tìm thấy"),
        ("99999999-9999-4999-8999-999999999999", "Không tìm thấy"),
        ("22222222-2222-4222-8222-222222222222", "PNG hay WebP"),
        ("33333333-3333-4333-8333-333333333333", "lớn quá"),
        ("44444444-4444-4444-8444-444444444444", "quét"),
    ):
        response = client.put(
            "/v1/workflow/branding", json={**BRANDING, "logo": f"/brand/org-logo-{file_id}.png"}
        )
        assert response.status_code == 422, file_id
        assert reason in response.json()["error"]
    # Logo SVG tải lên không bao giờ được nhận, kể cả khi đuôi khớp kiểu đã khai.
    svg = client.put("/v1/workflow/branding", json={**BRANDING, "logo": f"/brand/org-logo-{LOGO_ID}.svg"})
    assert svg.status_code == 422
    good = client.put("/v1/workflow/branding", json={**BRANDING, "logo": f"/brand/org-logo-{LOGO_ID}.png"})
    assert good.status_code == 200
    assert stack["saved"][-1][2] == LOGO_ID


def test_logo_cua_thu_muc_thuong_hieu_khong_can_tep_tai_len(stack):
    assert (
        client.put("/v1/workflow/branding", json={**BRANDING, "logo": "/brand/logo.svg"}).status_code == 200
    )
    assert stack["saved"][-1][2] is None


def test_mau_nhat_va_khoa_la_bi_tu_choi(stack):
    pale = ["#ffffff"] * 10
    assert client.put("/v1/workflow/branding", json={**BRANDING, "color": pale}).status_code == 422
    assert client.put("/v1/workflow/branding", json={**BRANDING, "tenant": "xa-a"}).status_code == 422
    assert client.put("/v1/workflow/branding", json={**BRANDING, "radius": None}).status_code == 422
    assert stack["saved"] == []


def test_keycloak_loi_thi_ban_ghi_van_luu_va_trang_duoc_bao(stack):
    stack["keycloak_error"] = True
    response = client.put("/v1/workflow/branding", json=BRANDING)
    assert response.status_code == 200
    assert response.json()["login_name"] == "failed"
    assert stack["record"] is not None


def test_chua_cau_hinh_client_keycloak_thi_bao_chua_cau_hinh(stack, monkeypatch):
    configure(monkeypatch, brand_secret="")
    assert client.put("/v1/workflow/branding", json=BRANDING).json()["login_name"] == "not_configured"
    assert stack["names"] == []


def test_bo_ban_ghi_tra_ten_trang_dang_nhap_ve_ten_trong_tep(stack):
    client.put("/v1/workflow/branding", json=BRANDING)
    response = client.delete("/v1/workflow/branding")
    assert response.status_code == 200
    assert response.json()["record"] is None
    assert response.json()["file_name"] == "Tên trong tệp"
    assert stack["names"][-1] == "Tên trong tệp"


def test_duong_cong_khai_chi_tra_thuong_hieu(stack):
    app.dependency_overrides.clear()
    assert client.get("/v1/branding").status_code == 404
    stack["record"] = {
        "branding": {**BRANDING, "welcome": {"tagline": 'Nhà "A"'}},
        "updated_by": "x",
        "updated_at": "",
    }
    public = client.get("/v1/branding")
    assert public.status_code == 200
    assert public.json() == stack["record"]["branding"]
    assert public.headers["cache-control"] == "no-cache"
    css = client.get("/v1/branding/login.css")
    assert css.status_code == 200 and css.headers["content-type"].startswith("text/css")
    assert "--mortise-primary: #3b5bdb;" in css.text
    # Khẩu hiệu do quản trị org gõ: thoát thành mã hex, không đóng chuỗi CSS được.
    assert '--mortise-tagline: "Nhà \\22 A\\22 ";' in css.text
    # Đường quản trị vẫn đòi token.
    assert client.get("/v1/workflow/branding").status_code == 401


def test_css_dang_nhap_trong_khi_chua_co_ban_ghi_hay_csdl_loi(stack, monkeypatch):
    assert "--mortise" not in client.get("/v1/branding/login.css").text

    def broken(tenant):
        raise Denied(503, "CSDL lỗi")

    monkeypatch.setattr(brand_store, "record", broken)
    response = client.get("/v1/branding/login.css")
    assert response.status_code == 200 and "--mortise" not in response.text
    assert brand_routes.LOGIN_CSS_HEADER in response.text
