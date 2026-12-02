# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần CSDL của trang "Thương hiệu" (ADR 0108): bản ghi trong core.org_branding và thông tin tệp logo qua hàm
# core.brand_logo_file (workflow-api không đọc thẳng core.files). Ghi qua db._write để nhật ký thay đổi (ADR
# 0009) có người sửa (mortise.actor); trigger core.org_branding_guard từ chối tenant con và logo không hợp lệ
# ngay cả khi luật ở brand_rules.py bị bỏ qua.

import json

from .brand_rules import LogoFile
from .db import _read, _write

RECORD = """
SELECT branding::text, updated_by_name, updated_at FROM core.org_branding WHERE tenant_id = :tenant
"""

FILE = "SELECT uploaded_by, content_type, size, status FROM core.brand_logo_file(CAST(:id AS uuid), :tenant)"

SAVE = """
INSERT INTO core.org_branding (tenant_id, branding, logo_file_id, updated_by, updated_by_name)
VALUES (:tenant, CAST(:branding AS jsonb), CAST(:logo AS uuid), :actor, :actor_name)
ON CONFLICT (tenant_id) DO UPDATE SET branding = EXCLUDED.branding, logo_file_id = EXCLUDED.logo_file_id,
    updated_by = EXCLUDED.updated_by, updated_by_name = EXCLUDED.updated_by_name, updated_at = now()
"""

DELETE = "DELETE FROM core.org_branding WHERE tenant_id = :tenant"


def record(tenant: str) -> dict | None:
    """Bản ghi của tenant gốc `tenant`; None khi org chưa chỉnh thương hiệu trên giao diện."""
    rows = _read(lambda c: c.run(RECORD, tenant=tenant), "thương hiệu của org")
    if not rows:
        return None
    branding, updated_by, updated_at = rows[0]
    return {"branding": json.loads(branding), "updated_by": updated_by, "updated_at": updated_at.isoformat()}


def logo_file(file_id: str, tenant: str) -> LogoFile | None:
    """Tệp logo của tenant `tenant`; None khi không có hay thuộc tenant khác."""
    rows = _read(lambda c: c.run(FILE, id=file_id, tenant=tenant), "tệp logo")
    if not rows:
        return None
    uploaded_by, content_type, size, status = rows[0]
    return LogoFile(uploaded_by=uploaded_by, content_type=content_type, size=size, status=status)


def save(tenant: str, branding: dict, logo_file_id: str | None, actor: str, actor_name: str) -> None:
    params = {
        "tenant": tenant,
        "branding": json.dumps(branding, ensure_ascii=False),
        "logo": logo_file_id,
        "actor": actor,
        "actor_name": actor_name,
    }
    _write([(SAVE, params)], actor, "thương hiệu của org")


def delete(tenant: str, actor: str) -> None:
    _write([(DELETE, {"tenant": tenant})], actor, "thương hiệu của org")
