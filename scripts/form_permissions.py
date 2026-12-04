# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đọc quyền Hasura của gói (hasura/*.yaml, cùng định dạng core/hasura/tables.yaml) cho
# các bước kiểm của gói (scripts/check-*.py): bảng theo trường gốc GraphQL, quyền đọc, thêm, sửa của một
# vai trò, cột mà quyền gắn với tenant của token, quyền chỉ lọc theo tenant, bảng đích của quan hệ và
# vai trò khai ở `role` của biểu mẫu hay khối. Tách khỏi tệp kiểm để luật của từng thành phần không lẫn
# với việc đọc tệp quyền.

import yaml

TENANT = "x-hasura-tenant-id"
KINDS = ("select_permissions", "insert_permissions", "update_permissions")


def _rule_problem(kind: str, rule: object) -> str | None:
    if not isinstance(rule, dict) or not isinstance(rule.get("role"), str):
        return f"một mục của {kind} thiếu role"
    where = f"quyền {kind}, vai trò {rule['role']}"
    permission = rule.get("permission")
    if not isinstance(permission, dict):
        return f"{where} thiếu permission"
    # Tài liệu metadata của Hasura v2 ghi columns là bắt buộc trong quyền select (SelectPermission), không
    # bắt buộc trong quyền insert. Thiếu ở select là tệp sai dạng: đoán "mọi cột" hay "không cột nào" đều có
    # thể sai.
    if kind == "select_permissions" and "columns" not in permission:
        return f'{where} thiếu columns (Hasura bắt buộc), cần là danh sách tên cột hoặc "*"'
    columns = permission.get("columns", [])
    if columns != "*" and not (isinstance(columns, list) and all(isinstance(c, str) for c in columns)):
        return f'columns của {where}, cần là danh sách tên cột hoặc "*"'
    for key in ("set", "check", "filter"):
        if permission.get(key) is not None and not isinstance(permission[key], dict):
            return f"{key} của {where}, cần là một bảng khóa: giá trị"
    return None


def _entry_problem(entry: object) -> str | None:
    table = entry.get("table") if isinstance(entry, dict) else None
    if not isinstance(table, dict) or not all(isinstance(table.get(k), str) for k in ("schema", "name")):
        return "thiếu table: { schema, name }"
    for kind in KINDS:
        rules = entry.get(kind) or []
        if not isinstance(rules, list):
            return f"{kind} cần là danh sách"
        for rule in rules:
            problem = _rule_problem(kind, rule)
            if problem:
                return problem
    return None


def tables_of(paths: list[str]) -> dict[str, dict]:
    """Bảng theo trường gốc GraphQL <lược đồ>_<bảng>. Tệp sai dạng thì ném ValueError chỉ tệp và mục.

    Không kiểm dạng ở đây thì một mục quyền thiếu role làm lệnh kiểm văng KeyError, người sửa chỉ thấy
    traceback.
    """
    tables = {}
    for path in paths:
        with open(path, encoding="utf-8") as file:
            entries = yaml.safe_load(file) or []
        if not isinstance(entries, list):
            raise ValueError(f"{path}: cần một danh sách bảng (- table: ...)")
        for index, entry in enumerate(entries, 1):
            # Hàm (ADR 0080, 0093) không phải bảng; scripts/hasura-metadata.py kiểm dạng của nó.
            if isinstance(entry, dict) and "function" in entry:
                continue
            problem = _entry_problem(entry)
            if problem:
                raise ValueError(f"{path}: mục {index}: {problem}; sửa theo dạng của core/hasura/tables.yaml")
            tables[f"{entry['table']['schema']}_{entry['table']['name']}"] = entry
    return tables


def roles_of(node: dict) -> list[str]:
    """Vai trò khai ở `role` của biểu mẫu hay khối: một tên hay danh sách theo thứ tự ưu tiên, bỏ trống
    là user. Giao diện chạy bằng vai trò đầu tiên mà token có, nên mọi vai trò trong danh sách đều phải
    qua cùng luật."""
    role = node.get("role", "user")
    return [role] if isinstance(role, str) else list(role)


def permission(table: dict, kind: str, role: str) -> dict | None:
    return next((p["permission"] for p in table.get(kind) or [] if p["role"] == role), None)


def _is_tenant(value: object) -> bool:
    # Hasura so tên biến phiên không phân biệt hoa thường.
    return isinstance(value, str) and value.lower() == TENANT


def tenant_columns(allowed: dict) -> set[str]:
    """Cột của chính bảng mà quyền thêm hay sửa dòng gắn với tenant của token: cột `set` đặt từ biến tenant,
    và cột mà `check` so `_eq` với biến đó ở cấp đầu hay trong `_and`. Điều kiện đi qua quan hệ nói về cột
    của bảng khác nên không tính; `_or`, `_not` không chắc chắn giới hạn tenant nên cũng không tính.
    """
    columns = {name for name, value in (allowed.get("set") or {}).items() if _is_tenant(value)}
    pending = [allowed.get("check") or {}]
    while pending:
        rule = pending.pop()
        for key, value in rule.items():
            if key == "_and" and isinstance(value, list):
                pending += [item for item in value if isinstance(item, dict)]
            elif not key.startswith("_") and isinstance(value, dict) and _is_tenant(value.get("_eq")):
                columns.add(key)
    return columns


def tenant_only(rule: object) -> bool:
    """Quyền chỉ lọc theo tenant của token: một cột so _eq với biến tenant, hay _and của các điều kiện đó."""
    if not isinstance(rule, dict) or len(rule) != 1:
        return False
    ((key, value),) = rule.items()
    if key == "_and":
        return isinstance(value, list) and bool(value) and all(tenant_only(item) for item in value)
    eq = value.get("_eq") if isinstance(value, dict) else None
    return not key.startswith("_") and len(value) == 1 and _is_tenant(eq)


def relationship_target(table: dict, name: str) -> str | None:
    """Trường gốc GraphQL của bảng đích của quan hệ `name`; None khi không có quan hệ hay không rõ đích."""
    for kind in ("object_relationships", "array_relationships"):
        for relation in table.get(kind) or []:
            if relation.get("name") != name:
                continue
            manual = (relation.get("using") or {}).get("manual_configuration") or {}
            remote = manual.get("remote_table") or {}
            if isinstance(remote.get("schema"), str) and isinstance(remote.get("name"), str):
                return f"{remote['schema']}_{remote['name']}"
    return None
