# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần CSDL của trang "Đăng nhập" (ADR 0079): đọc các đơn vị của một org từ core.tenants, thêm và đọc dòng
# nhật ký đổi chính sách (core.login_policy_changes, chỉ thêm, có nhật ký thay đổi của ADR 0009). Dùng chung
# cách mở kết nối và ghi người làm (mortise.actor) của db.py.

from .db import _read, _write
from .login_policy import LoginPolicy, Unit

# Gốc phải không có cha: tenant con thì truy vấn trả rỗng và người gọi nhận 403. UNION (không ALL) để
# parent_id lỡ thành vòng thì truy vấn vẫn dừng.
ORG = """
WITH RECURSIVE org AS (
    SELECT id, name, parent_id FROM core.tenants WHERE id = :root AND parent_id IS NULL
    UNION
    SELECT t.id, t.name, t.parent_id FROM core.tenants t JOIN org ON t.parent_id = org.id
)
SELECT id, name, parent_id FROM org ORDER BY parent_id NULLS FIRST, name
"""

INSERT_CHANGE = """
INSERT INTO core.login_policy_changes
    (tenant_id, root_tenant_id, actor, actor_name, otp_before, otp_after, passkey_before, passkey_after)
VALUES (:tenant, :root, :actor, :actor_name, :otp_before, :otp_after, :passkey_before, :passkey_after)
"""

CHANGES = """
SELECT tenant_id, actor_name, otp_before, otp_after, passkey_before, passkey_after, changed_at
FROM core.login_policy_changes WHERE root_tenant_id = :root ORDER BY changed_at DESC, id DESC LIMIT :limit
"""


def org_units(root: str) -> list[Unit]:
    """Tenant gốc `root` và mọi tenant con các cấp; rỗng nếu `root` có cha hay không có."""
    rows = _read(lambda c: c.run(ORG, root=root), "các đơn vị của org")
    return [Unit(id=row[0], name=row[1], parent=row[2]) for row in rows]


def record_change(
    tenant: str, root: str, actor: str, actor_name: str, before: LoginPolicy, after: LoginPolicy
) -> None:
    params = {
        "tenant": tenant,
        "root": root,
        "actor": actor,
        "actor_name": actor_name,
        "otp_before": before.otp,
        "otp_after": after.otp,
        "passkey_before": before.passkey,
        "passkey_after": after.passkey,
    }
    _write([(INSERT_CHANGE, params)], actor, "nhật ký đổi cách đăng nhập")


def changes(root: str, limit: int = 50) -> list[dict]:
    """Các lần đổi gần nhất trong org của tenant gốc `root`, mới nhất trước."""
    rows = _read(lambda c: c.run(CHANGES, root=root, limit=limit), "nhật ký đổi cách đăng nhập")
    return [
        {
            "tenant": tenant,
            "actor": actor,
            "before": {"otp": otp_before, "passkey": passkey_before},
            "after": {"otp": otp_after, "passkey": passkey_after},
            "at": at.isoformat(),
        }
        for tenant, actor, otp_before, otp_after, passkey_before, passkey_after, at in rows
    ]
