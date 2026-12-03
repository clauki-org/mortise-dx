# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần CSDL của trang "Người dùng" (ADR 0097): đọc danh bạ core.users theo đơn vị, ghi lại một tài khoản cùng
# dòng nhật ký core.user_admin_changes trong một giao dịch, và đồng bộ cả danh bạ cho `make users-sync`. Dùng
# chung cách mở kết nối và ghi người làm (mortise.actor) của db.py. Giao việc cho một người (ADR 0111) đọc
# danh bạ của đơn vị ở đây.

import json

from .assignment import Person
from .db import _read, _write
from .user_keycloak import Account

# Ghi đè chỉ khi có gì khác, để đồng bộ lại không thêm dòng nhật ký thay đổi (ADR 0009) cho tài khoản không
# đổi.
UPSERT = """
INSERT INTO core.users (sub, tenant_id, username, display_name, roles, otp_required, enabled)
VALUES (:sub, :tenant, :username, :display_name, CAST(:roles AS text[]), :otp_required, :enabled)
ON CONFLICT (sub) DO UPDATE SET
    tenant_id = EXCLUDED.tenant_id, username = EXCLUDED.username, display_name = EXCLUDED.display_name,
    roles = EXCLUDED.roles, otp_required = EXCLUDED.otp_required, enabled = EXCLUDED.enabled,
        updated_at = now()
WHERE (core.users.tenant_id, core.users.username, core.users.display_name, core.users.roles,
       core.users.otp_required, core.users.enabled)
    IS DISTINCT FROM (EXCLUDED.tenant_id, EXCLUDED.username, EXCLUDED.display_name, EXCLUDED.roles,
       EXCLUDED.otp_required, EXCLUDED.enabled)
"""

INSERT_CHANGE = """
INSERT INTO core.user_admin_changes (tenant_id, actor, actor_name, target, target_name, action, before, after)
VALUES (:tenant, :actor, :actor_name, :target, :target_name, :action, CAST(:before AS jsonb),
    CAST(:after AS jsonb))
"""

PRUNE = "DELETE FROM core.users WHERE NOT (sub = ANY(CAST(:subs AS text[])))"

# Lọc theo chữ trên tên đăng nhập và tên hiển thị; vai trò và trạng thái là lọc đúng giá trị.
LIST = """
SELECT sub, username, display_name, roles, otp_required, enabled, updated_at, count(*) OVER ()
FROM core.users
WHERE tenant_id = :tenant
  AND (CAST(:q AS text) IS NULL OR username ILIKE :pattern OR display_name ILIKE :pattern)
  AND (CAST(:role AS text) IS NULL OR CAST(:role AS text) = ANY(roles))
  AND (CAST(:enabled AS boolean) IS NULL OR enabled = CAST(:enabled AS boolean))
ORDER BY username
OFFSET :first LIMIT :max
"""


def _row(account: Account) -> dict:
    return {
        "sub": account.sub,
        "tenant": account.tenant,
        "username": account.username,
        "display_name": account.display_name,
        "roles": list(account.roles),
        "otp_required": account.otp_required,
        "enabled": account.enabled,
    }


def record(
    account: Account, actor: str, actor_name: str, action: str, before: dict | None, after: dict | None
) -> None:
    """Ghi lại tài khoản vào danh bạ và thêm dòng nhật ký, cùng một giao dịch: không có lần sửa nào chỉ vào
    một bên."""
    change = {
        "tenant": account.tenant,
        "actor": actor,
        "actor_name": actor_name,
        "target": account.sub,
        "target_name": account.username,
        "action": action,
        "before": None if before is None else json.dumps(before),
        "after": None if after is None else json.dumps(after),
    }
    _write([(UPSERT, _row(account)), (INSERT_CHANGE, change)], actor, "nhật ký quản lý tài khoản")


def sync(accounts: list[Account]) -> None:
    """Đặt danh bạ đúng bằng `accounts`: thêm, sửa tài khoản đổi, xóa dòng của tài khoản không còn trên
    Keycloak."""
    statements = [(UPSERT, _row(a)) for a in accounts]
    statements.append((PRUNE, {"subs": [a.sub for a in accounts]}))
    _write(statements, "users-sync", "danh bạ người dùng")


def page(
    tenant: str, q: str | None, role: str | None, enabled: bool | None, first: int, max_: int
) -> tuple[list, int]:
    """Một trang danh bạ của đơn vị `tenant` và tổng số dòng khớp bộ lọc."""
    escaped = None if q is None else q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    params = {
        "tenant": tenant,
        "q": q,
        "pattern": None if escaped is None else f"%{escaped}%",
        "role": role,
        "enabled": enabled,
        "first": first,
        "max": max_,
    }
    rows = _read(lambda c: c.run(LIST, **params), "danh bạ người dùng")
    users = [
        {
            "sub": sub,
            "username": username,
            "display_name": name,
            "roles": list(roles),
            "otp_required": otp,
            "enabled": on,
            "updated_at": at.isoformat(),
        }
        for sub, username, name, roles, otp, on, at, _ in rows
    ]
    return users, (rows[0][7] if rows else 0)


# Người giao được việc (ADR 0111): mọi tài khoản của đơn vị, assignment.eligible lọc theo vai trò của bước.
MEMBERS = "SELECT sub, username, display_name, roles, enabled FROM core.users WHERE tenant_id = :tenant"


def members(tenant: str) -> list[Person]:
    """Danh bạ của đơn vị `tenant`, tên hiển thị là tên đầy đủ hay tên đăng nhập khi chưa có tên."""
    rows = _read(lambda c: c.run(MEMBERS, tenant=tenant), "danh bạ người dùng")
    return [
        Person(sub=sub, name=name or username, roles=frozenset(roles or []), enabled=enabled)
        for sub, username, name, roles, enabled in rows
    ]
