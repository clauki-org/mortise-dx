# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Tên gọi vai trò của lõi theo org chạy bản cài (ADR 0117): trường `role_labels` của thương hiệu
# (contracts/branding.schema.json). Mẫu cài ghi trường này trong branding.json của mình; bản ghi quản trị
# org lưu trên trang "Thương hiệu" (ADR 0108) thắng tệp, từng khóa một. Danh sách tài khoản demo của
# trang đăng nhập (demo_routes.py) và /v1/branding đọc ở đây, để trang đăng nhập và giao diện gọi vai trò
# cùng một tên.

import json
import logging
from pathlib import Path

from . import brand_store
from .config import settings
from .policy import Denied

log = logging.getLogger("workflow-api.role-labels")

# Tên trung tính khi thương hiệu không ghi: bản cài không có mẫu hay mẫu trắng không phải cơ quan nhà
# nước, nên "Cán bộ" chỉ đến từ mẫu cài của chính quyền. Phải trùng ROLE_LABEL_DEFAULTS của
# platform/web/src/roleLabels.ts (tests/test_role_labels.py so) và mô tả của schema.
DEFAULTS: dict[str, str] = {
    "user": "Thành viên",
    "manager": "Người duyệt",
    "tenant_admin": "Quản trị đơn vị",
    "rollup_reader": "Xem số tổng hợp",
}


def _labels_of(branding: object) -> dict[str, str]:
    """Các khóa hợp lệ của role_labels; thương hiệu sai dạng thì coi như không ghi tên nào."""
    labels = branding.get("role_labels") if isinstance(branding, dict) else None
    if not isinstance(labels, dict):
        return {}
    return {
        role: label
        for role, label in labels.items()
        if role in DEFAULTS and isinstance(label, str) and label.strip() and len(label) <= 40
    }


def _file_labels() -> dict[str, str]:
    try:
        return _labels_of(json.loads(Path(settings.branding_file).read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        log.warning("Không đọc được tên vai trò trong %s: %s", settings.branding_file, error)
        return {}


def _record() -> dict | None:
    if not settings.org_tenant:
        return None
    # CSDL lỗi thì dùng tệp: danh sách demo vẫn phải mở được, chỉ mất tên org đã chỉnh.
    try:
        found = brand_store.record(settings.org_tenant)
    except Denied as error:
        log.warning("Không đọc được thương hiệu của org để lấy tên vai trò: %s", error.reason)
        return None
    return found["branding"] if found else None


def over_file(record: dict | None) -> dict[str, str]:
    """Tên vai trò org đã đặt: bản ghi thắng tệp theo từng khóa; không gồm tên mặc định."""
    return {**_file_labels(), **_labels_of(record)}


def resolved() -> dict[str, str]:
    """Đủ bốn vai trò: tên org đã đặt, khóa thiếu thì tên trung tính."""
    return {**DEFAULTS, **over_file(_record())}
