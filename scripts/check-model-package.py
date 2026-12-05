# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bộ kiểm độc lập cho gói sinh từ mô hình (ADR 0088). Không dùng chung mã hay mẫu với bộ sinh
# (scripts/model_gen.py, scripts/model-templates.yaml): đọc thẳng migration, quyền Hasura và model.yaml rồi
# đòi các tính chất an toàn, để một lỗi của bộ sinh hay của mẫu không tự xác nhận chính nó. make check-fast
# chạy cho mọi gói:
#   - mọi gói: cột người tạo và tenant không nằm trong cột client ghi được, người tạo đặt từ token; khóa ngoại
#     tới bảng khác có tenant_id ở cả hai phía; bảng tạo ra có core.audit_attach; phần up của migration không
#     GRANT, REVOKE, DROP hay ALTER ... OWNER;
#   - gói có model.yaml, thêm: mức quyền của từng vai trò đúng mô hình (điều kiện "của tôi" còn nguyên, kể cả
#     qua dòng cha), trường khai `write` không ghi được bằng vai trò ngoài danh sách, chỉ tenant_admin xóa,
#     view số đo chỉ cho vai trò đọc cả đơn vị, khóa ngoại chỉ tới core.tenants và bảng của gói, bảng có
#     tenant_id NOT NULL và UNIQUE (tenant_id, id); bảng điều hành, mục trợ lý và lớp ngữ nghĩa không đưa
#     bảng, view hay cột tới vai trò mà mô hình không cho đọc (scripts/check_model_outputs.py).
#   - gói có model.yaml, chuỗi migration: bản chụp liền nhau, migration đã sinh không bị sửa (băm),
#     migration nối tiếp chỉ gồm đúng các câu mà hiệu hai bản chụp cần (scripts/check_model_chain.py).
# Lỗi đã có ở gói viết tay trước luật này nằm nguyên văn trong KNOWN và chỉ in thành cảnh báo; lỗi mới thì
# dừng.

import glob
import os
import sys

import check_model_outputs
import yaml
from check_model_chain import chain_problems
from check_model_sql import foreign_keys, package_ups, sql_problems

TENANT = "X-Hasura-Tenant-Id"
USER = "X-Hasura-User-Id"
TOKEN_SET = {"tenant_id": TENANT, "created_by": USER, "created_by_name": "X-Hasura-User-Name"}
WRITE_KINDS = ("insert_permissions", "update_permissions")
ROLES = ("user", "manager")
# Lỗi đã biết của gói viết tay. Khóa ngoại một cột tới core.files: bảng tệp của lõi chưa có UNIQUE (tenant_id,
# id) nên chưa có khóa ghép để trỏ tới. facilities-commune: bảng định mức và bậc ưu tiên là dữ liệu chung nạp
# bằng migration, không theo tenant; đăng ký nhận trỏ có chủ đích tới tin của xã khác, trigger của gói kiểm
# quan hệ. Thanh lý cơ sở (ADR 0118) nới CHECK tình trạng bằng câu thay ràng buộc cùng tên, dạng mà gói sinh
# được phép; Postgres không nới CHECK được cách khác.
_CROSS = "thiếu tenant_id ở cả hai phía, dòng có thể trỏ sang tenant khác"
_FILES = f"khóa ngoại (file_id) tới core.files: {_CROSS}"
_FAC = "apps/facilities-commune/schema/migrations/"
_NORMS = "app_facilities_commune.working_area_norms"
KNOWN = {
    f"apps/drive/schema/migrations/20261203100000_folders_documents.sql: {_FILES}",
    f"apps/correspondence/schema/migrations/20261209090000_registers.sql: {_FILES}",
    f"apps/field-ops/schema/migrations/20261128160100_work_orders.sql: {_FILES}",
    f"{_FAC}20261125100000_facility_documents.sql: {_FILES}",
    f"{_FAC}20261119150000_allowed_area.sql: khóa ngoại (norm_row) tới {_NORMS}: {_CROSS}",
    f"{_FAC}20261119150000_allowed_area.sql: bảng {_NORMS} không gọi core.audit_attach",
    f"{_FAC}20261128100000_receive_requests.sql: khóa ngoại (case_id) tới "
    f"app_facilities_commune.notices: {_CROSS}",
    f"{_FAC}20261128100000_receive_requests.sql: khóa ngoại (request_id) tới "
    f"app_facilities_commune.receive_requests: {_CROSS}",
    f"{_FAC}20261128100000_receive_requests.sql: bảng app_facilities_commune.priority_tiers "
    "không gọi core.audit_attach",
    f"{_FAC}20261209100000_facility_disposal.sql: phần up có 'DROP'; "
    "quyền và xóa không đi qua migration của gói",
}


def read_yaml(path: str):
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


def hasura_entries(package: str) -> dict[str, dict]:
    entries = {}
    for path in sorted(glob.glob(os.path.join(package, "hasura", "*.yaml"))):
        for entry in read_yaml(path) or []:
            # Hàm tìm toàn văn (ADR 0093) không phải bảng; quyền của nó là quyền đọc của bảng kết quả.
            if "function" in entry:
                continue
            entries[f"{entry['table']['schema']}.{entry['table']['name']}"] = entry
    return entries


def rules(entry: dict, kind: str) -> dict[str, dict]:
    return {r["role"]: r["permission"] for r in entry.get(f"{kind}_permissions", [])}


def creator_problems(entries: dict) -> list[str]:
    problems = []
    for name, entry in entries.items():
        readable = {c for p in rules(entry, "select").values() for c in (p.get("columns") or [])}
        for kind in WRITE_KINDS:
            for rule in entry.get(kind, []):
                where = f"{name}: {kind}, vai trò {rule['role']}"
                permission = rule["permission"]
                columns = permission.get("columns") or []
                # "*" là mọi cột của bảng, kể cả cột người tạo và tenant.
                columns = TOKEN_SET.keys() if columns == "*" else set(columns)
                if writable := sorted(columns & TOKEN_SET.keys()):
                    problems.append(
                        f"{where}: client ghi được {', '.join(writable)}; cột này phải đặt từ token (set)"
                    )
                if kind == "insert_permissions":
                    for column in sorted(TOKEN_SET.keys() & readable):
                        if (permission.get("set") or {}).get(column) != TOKEN_SET[column]:
                            problems.append(f"{where}: set phải đặt {column}: {TOKEN_SET[column]}")
    return problems


def branches(rule: object):
    """Các điều kiện cùng phải đúng: chính nó và các mục của _and, lồng nhau. _or, _not không tính."""
    if isinstance(rule, dict):
        yield rule
        for item in rule.get("_and", []) if isinstance(rule.get("_and"), list) else []:
            yield from branches(item)


def has_own(rule: object, path: list[str]) -> bool:
    for branch in branches(rule):
        if not path and (branch.get("created_by") or {}).get("_eq") == USER:
            return True
        if path and has_own(branch.get(path[0]), path[1:]):
            return True
    return False


def has_tenant(rule: object) -> bool:
    return any((b.get("tenant_id") or {}).get("_eq") == TENANT for b in branches(rule))


def model_levels(model: dict) -> dict[str, tuple[dict, list[str]]]:
    """Mức quyền và đường tới dòng "của tôi" của từng thực thể, suy lại từ model.yaml."""
    entities = {e["id"]: e for e in model["entities"]}
    none = {"read": "none", "write": "none"}

    def resolve(entity: dict) -> tuple[dict, list[str]]:
        parent = next((r for r in entity.get("relations", []) if r["kind"] == "part_of"), None)
        if parent is None:
            return {role: entity["access"].get(role, none) for role in ROLES}, []
        access, path = resolve(entities[parent["entity"]])
        return access, [parent["id"]] + path

    return {eid: resolve(entity) for eid, entity in entities.items()}


def role_problems(name: str, entry: dict, role: str, level: dict, path: list[str]) -> list[str]:
    problems = []
    for kind, level_key, fields in (
        ("select", "read", ("filter",)),
        ("insert", "write", ("check",)),
        ("update", "write", ("filter", "check")),
    ):
        permission = rules(entry, kind).get(role)
        where = f"{name}: quyền {kind} của {role}"
        if level[level_key] == "none":
            if permission is not None:
                problems.append(f"{where}: mô hình không cho quyền này")
            continue
        if permission is None:
            problems.append(f"{where}: thiếu, mô hình cho {level[level_key]}")
            continue
        for field in fields:
            if not has_tenant(permission.get(field)):
                problems.append(f"{where}: {field} không lọc tenant_id theo token")
            if level[level_key] == "own" and not has_own(permission.get(field), path):
                problems.append(
                    f'{where}: {field} mất điều kiện "của tôi" (created_by qua {path or "chính dòng"})'
                )
    return problems


def field_write_problems(name: str, entity: dict, entry: dict) -> list[str]:
    """Trường khai `write`: vai trò user, manager ngoài danh sách không có cột đó trong quyền thêm, sửa, để
    người nhập không tự đặt trạng thái duyệt của dòng mình."""
    problems = []
    for field in entity["fields"]:
        for kind in ("insert", "update"):
            for role, permission in rules(entry, kind).items():
                if role not in ROLES or role in field.get("write", ROLES):
                    continue
                columns = permission.get("columns") or []
                if columns == "*" or field["id"] in columns:
                    problems.append(
                        f"{name}: quyền {kind} của {role} ghi được {field['id']}; mô hình chỉ cho "
                        f"{', '.join(field['write'])}"
                    )
    return problems


def relation_problems(package: str, schema: str, model: dict, entries: dict) -> list[str]:
    """Mỗi quan hệ của mô hình có khóa ngoại ghép kèm tenant_id và quan hệ Hasura trỏ đúng bảng, đúng cột:
    điều kiện "của tôi" qua dòng cha chỉ đúng khi quan hệ đi tới đúng dòng cha của cùng tenant."""
    keys = {(t, tuple(a), b, tuple(c)) for _, up in package_ups(package) for t, a, b, c in foreign_keys(up)}
    problems = []
    for entity in model["entities"]:
        name = f"{schema}.{entity['id']}"
        declared = {r["name"]: r for r in entries.get(name, {}).get("object_relationships", [])}
        for relation in entity.get("relations", []):
            column, target = relation["id"] + "_id", relation["entity"]
            if (name, ("tenant_id", column), f"{schema}.{target}", ("tenant_id", "id")) not in keys:
                problems.append(
                    f"{name}: migration thiếu khóa ngoại (tenant_id, {column}) tới {schema}.{target} "
                    "(tenant_id, id)"
                )
            manual = (declared.get(relation["id"]) or {}).get("using", {}).get("manual_configuration", {})
            if manual.get("remote_table") != {"schema": schema, "name": target} or manual.get(
                "column_mapping"
            ) != {"tenant_id": "tenant_id", column: "id"}:
                problems.append(
                    f"{name}: quan hệ {relation['id']} phải trỏ {schema}.{target} bằng tenant_id và {column}"
                )
    return problems


def model_problems(package: str, schema: str, entries: dict) -> list[str]:
    model = read_yaml(os.path.join(package, "model.yaml"))
    problems = relation_problems(package, schema, model, entries)
    levels = model_levels(model)
    admin = {"read": "unit", "write": "unit"}
    for eid, (access, path) in levels.items():
        name = f"{schema}.{eid}"
        entry = entries.get(name)
        if entry is None:
            problems.append(f"{name}: thực thể của mô hình không có trong hasura/")
            continue
        for role, level in list(access.items()) + [("tenant_admin", admin)]:
            problems += role_problems(name, entry, role, level, path)
        problems += field_write_problems(name, next(e for e in model["entities"] if e["id"] == eid), entry)
        present = {r for kind in ("select", "insert", "update", "delete") for r in rules(entry, kind)}
        if extra := sorted(present - {*ROLES, "tenant_admin"}):
            problems.append(f"{name}: vai trò ngoài mô hình: {', '.join(extra)}")
        if set(rules(entry, "delete")) != {"tenant_admin"} or not has_tenant(
            rules(entry, "delete")["tenant_admin"].get("filter")
        ):
            problems.append(f"{name}: chỉ tenant_admin được xóa, lọc theo tenant")
    for measure in model.get("measures", []):
        name = f"{schema}.{measure['id']}"
        access = levels[measure["entity"]][0] | {"tenant_admin": admin}
        for role, permission in rules(entries.get(name, {}), "select").items():
            if access.get(role, {}).get("read") != "unit" or not has_tenant(permission.get("filter")):
                problems.append(
                    f"{name}: {role} không đọc được mọi dòng của {measure['entity']}, không được đọc số đo"
                )
    return problems + check_model_outputs.problems(package, schema, model, levels)


def package_problems(package: str) -> list[str]:
    app = read_yaml(os.path.join(package, "app.yaml"))
    schema = app["database"]["schema"]
    generated = os.path.isfile(os.path.join(package, "model.yaml"))
    entries = hasura_entries(package) if app.get("hasura") else {}
    problems = sql_problems(package, schema, generated)
    problems += [f"{package}/hasura: {p}" for p in creator_problems(entries)]
    if generated:
        problems += [f"{package}/hasura: {p}" for p in model_problems(package, schema, entries)]
        problems += chain_problems(package, schema, app["database"]["migrations"])
    return problems


def main() -> int:
    packages = sys.argv[1:] or sorted(os.path.dirname(p) for p in glob.glob("apps/*/app.yaml"))
    failed = warned = 0
    for package in packages:
        for problem in package_problems(os.path.normpath(package)):
            known = problem in KNOWN
            if not known:
                print(problem, file=sys.stderr)
            warned += known
            failed += not known
    if failed:
        print(
            "Gói vi phạm luật an toàn của gói sinh (docs/adr/0088-declarative-data-model.md).",
            file=sys.stderr,
        )
        return 1
    print(
        f"ok -- {len(packages)} gói qua bộ kiểm độc lập ({warned} lỗi đã biết của gói viết tay, xem KNOWN)",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
