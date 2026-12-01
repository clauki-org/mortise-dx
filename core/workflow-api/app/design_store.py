# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần CSDL của trình thiết kế quy trình (ADR 0102): nhật ký triển khai (core.process_designs, chỉ thêm),
# khai báo bước cho bước mới (platform.workflow_steps, đánh dấu designed để bộ cài gói không xóa), dòng gốc
# của bảng phân cấp cho bước mới đọc bảng (core.step_authorities). Dùng chung cách mở kết nối và ghi người
# làm của db.py.

import json

from .db import _read, _write

INSERT_LOG = """
INSERT INTO core.process_designs
    (root_tenant_id, process, action, actor, actor_name, from_version, deployment, tenants, failed, design)
VALUES (:root, :process, :action, :actor, :actor_name, :from_version, :deployment, CAST(:tenants AS text[]),
        :failed, CAST(:design AS jsonb))
"""

HISTORY = """
SELECT action, actor_name, from_version, deployment, tenants, failed, created_at FROM core.process_designs
WHERE root_tenant_id = :root AND process = :process ORDER BY created_at DESC, id DESC LIMIT 20
"""

STEPS = "SELECT tenant_id, step, config FROM platform.workflow_steps WHERE process = :process"

# Bước gói đã khai thì giữ nguyên; chỉ ghi đè dòng do chính trình thiết kế đặt trước đó.
UPSERT_STEP = """
INSERT INTO platform.workflow_steps (tenant_id, process, step, config, designed)
VALUES (:tenant, :process, :step, CAST(:config AS jsonb), true)
ON CONFLICT (tenant_id, process, step) DO UPDATE SET config = EXCLUDED.config, updated_at = now()
    WHERE platform.workflow_steps.designed
"""

AUTHORITY_ROOTS = """
SELECT DISTINCT tenant_id, step FROM core.step_authorities
WHERE process = :process AND above IS NULL AND tenant_id = ANY(CAST(:tenants AS text[]))
"""

# Mã dòng `root` và gói `org-design`: bộ cài gói nhận dòng của mình theo mã gói khai, không đụng dòng này;
# gỡ gói xóa theo quy trình (scripts/app-deploy.py).
INSERT_AUTHORITY = """
INSERT INTO core.step_authorities (tenant_id, app, process, step, rule, role, title, default_role)
VALUES (:tenant, 'org-design', :process, :step, 'root', :role, :title, :role)
ON CONFLICT DO NOTHING
"""


def record(entry: dict) -> None:
    # Trả về bản của gói không có danh sách bước: ghi NULL, không ghi giá trị JSON null.
    design = entry.get("design")
    params = entry | {"design": None if design is None else json.dumps(design)}
    _write([(INSERT_LOG, params)], entry["actor"], "nhật ký thiết kế quy trình")


def history(root: str, process: str) -> list[dict]:
    rows = _read(lambda c: c.run(HISTORY, root=root, process=process), "nhật ký thiết kế quy trình")
    keys = ("action", "actor", "from_version", "deployment", "tenants", "failed", "at")
    return [dict(zip(keys, row[:-1] + [row[-1].isoformat()], strict=True)) for row in rows]


def declarations(process: str) -> dict[tuple[str, str], dict]:
    """(tenant, bước) -> khai báo của mọi bước đã có của quy trình."""
    rows = _read(lambda c: c.run(STEPS, process=process), "khai báo bước")
    return {(tenant, step): config for tenant, step, config in rows}


def authority_roots(process: str, tenants: list[str]) -> set[tuple[str, str]]:
    rows = _read(
        lambda c: c.run(AUTHORITY_ROOTS, process=process, tenants=tenants), "bảng phân cấp thẩm quyền"
    )
    return {(tenant, step) for tenant, step in rows}


def prepare(steps: list[dict], authorities: list[dict], actor: str) -> None:
    """Ghi khai báo bước và dòng gốc của bảng phân cấp trong một giao dịch, trước khi deploy: hồ sơ mở ngay
    sau
    deploy đã cần chúng. Deploy hỏng thì các dòng này chỉ thừa, không bước nào đang chạy dùng tới."""
    statements = [(UPSERT_STEP, row | {"config": json.dumps(row["config"])}) for row in steps]
    statements += [(INSERT_AUTHORITY, row) for row in authorities]
    if statements:
        _write(statements, actor, "khai báo bước và bảng phân cấp của bước mới")
