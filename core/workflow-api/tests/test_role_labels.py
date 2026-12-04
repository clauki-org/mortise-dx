# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử tên gọi vai trò theo thương hiệu của org (app/role_labels.py, ADR 0117): tệp của mẫu cài cho
# tên, bản ghi của trang "Thương hiệu" thắng tệp theo từng khóa, khóa sai bị bỏ, CSDL lỗi thì dùng tệp,
# và tên trung tính trùng với giao diện (platform/web/src/roleLabels.ts) để trang đăng nhập và giao diện
# gọi một vai trò cùng một tên.

import dataclasses
import json
import re
from pathlib import Path

from app import brand_store, role_labels
from app.policy import Denied

REPO = Path(__file__).resolve().parents[3]


def _use(monkeypatch, tmp_path, file: object, org: str = "dmt") -> None:
    brand_file = tmp_path / "branding.json"
    brand_file.write_text(json.dumps(file), encoding="utf-8")
    changed = dataclasses.replace(role_labels.settings, branding_file=str(brand_file), org_tenant=org)
    monkeypatch.setattr(role_labels, "settings", changed)


def test_ten_trung_tinh_khi_thuong_hieu_khong_ghi(monkeypatch, tmp_path):
    _use(monkeypatch, tmp_path, {"name": "Bản cài"})
    monkeypatch.setattr(brand_store, "record", lambda tenant: None)
    assert role_labels.resolved() == role_labels.DEFAULTS
    assert role_labels.DEFAULTS["user"] == "Thành viên"


def test_ban_ghi_thang_tep_theo_tung_khoa(monkeypatch, tmp_path):
    _use(monkeypatch, tmp_path, {"role_labels": {"user": "Cán bộ", "manager": "Lãnh đạo"}})
    record = {"branding": {"role_labels": {"user": "Nhân viên"}}}
    monkeypatch.setattr(brand_store, "record", lambda tenant: record if tenant == "dmt" else None)
    assert role_labels.resolved() == {
        **role_labels.DEFAULTS,
        "user": "Nhân viên",
        "manager": "Lãnh đạo",
    }


def test_khoa_sai_bi_bo_va_csdl_loi_thi_dung_tep(monkeypatch, tmp_path):
    _use(monkeypatch, tmp_path, {"role_labels": {"user": "Cán bộ", "chairman": "Chủ tịch", "manager": " "}})

    def broken(tenant):
        raise Denied(503, "CSDL lỗi")

    monkeypatch.setattr(brand_store, "record", broken)
    assert role_labels.resolved() == {**role_labels.DEFAULTS, "user": "Cán bộ"}


def test_chua_khai_org_thi_khong_doc_ban_ghi(monkeypatch, tmp_path):
    _use(monkeypatch, tmp_path, {"role_labels": {"user": "Nhân viên"}}, org="")

    def unexpected(tenant):
        raise AssertionError(f"không được đọc bản ghi của {tenant!r}")

    monkeypatch.setattr(brand_store, "record", unexpected)
    assert role_labels.resolved()["user"] == "Nhân viên"


def test_thieu_tep_thi_ten_trung_tinh(monkeypatch, tmp_path):
    missing = str(tmp_path / "khong-co.json")
    changed = dataclasses.replace(role_labels.settings, branding_file=missing, org_tenant="")
    monkeypatch.setattr(role_labels, "settings", changed)
    assert role_labels.resolved() == role_labels.DEFAULTS


def test_ten_trung_tinh_trung_giao_dien_va_schema():
    source = (REPO / "platform/web/src/roleLabels.ts").read_text(encoding="utf-8")
    block = re.search(r"ROLE_LABEL_DEFAULTS: RoleLabels = \{(.*?)\};", source, re.S)
    assert block, "không thấy ROLE_LABEL_DEFAULTS trong roleLabels.ts"
    web = dict(re.findall(r'(\w+): "([^"]+)"', block.group(1)))
    assert web == role_labels.DEFAULTS
    schema = json.loads((REPO / "contracts/branding.schema.json").read_text(encoding="utf-8"))
    assert set(schema["$defs"]["role_labels"]["properties"]) == set(role_labels.DEFAULTS)
    # Trang đăng nhập dùng cùng tên khi phản hồi thiếu role_labels.
    script = REPO / "core/keycloak/themes/mortise/login/resources/js/demo-accounts.js"
    login = script.read_text(encoding="utf-8")
    fallback = re.search(r"const ROLES = \{(.*?)\};", login, re.S)
    assert fallback and dict(re.findall(r'(\w+): "([^"]+)"', fallback.group(1))) == role_labels.DEFAULTS
