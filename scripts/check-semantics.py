# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đối chiếu lớp ngữ nghĩa của gói (contracts/semantics.schema.json, ADR 0084) với quyền Hasura của chính gói,
# những luật JSON Schema không diễn đạt được. Vai trò khai ở `rowsets` phải đọc được nguồn và mọi cột mà thực
# thể nhắc tới; tập dòng khai cho vai trò phải đúng dạng quyền của vai trò đó (cả đơn vị là quyền chỉ lọc theo
# tenant trên cột phạm vi, giao cho tôi là quyền có thêm điều kiện theo người dùng trong token); quan hệ được
# ghép chỉ đi tới bảng mà mọi vai trò của thực thể thấy mọi dòng của đơn vị (luật của ADR 0072). Thiếu bước
# này, trợ lý ghi "Phạm vi: toàn xã" trên số chỉ gồm dòng được giao cho người hỏi. Gọi từ scripts/contracts.sh
# package (make check-fast và bộ cài gói): --app <app.yaml>; --semantics và --hasura thay tệp để kiểm thử.

import argparse
import glob
import os
import sys

import yaml
from form_permissions import permission, relationship_target, tables_of, tenant_only

USER = "x-hasura-user-id"
# Cột mà quyền Hasura so với tenant trong token, theo tập dòng. Cùng quy ước với view của gói: dòng của đơn vị
# mang tenant_id, view tổng hợp cho tỉnh mang parent_tenant_id, view chia sẻ giữa các đơn vị mang
# reader_tenant_id.
SCOPE = {
    "assigned_to_me": "tenant_id",
    "whole_unit": "tenant_id",
    "child_units": "parent_tenant_id",
    "shared_with_unit": "reader_tenant_id",
}


def _pairs(rule: object):
    """Mọi cặp khóa, giá trị trong một bool_exp, đi sâu qua _and, quan hệ và danh sách."""
    if isinstance(rule, dict):
        for key, value in rule.items():
            yield key, value
            yield from _pairs(value)
    elif isinstance(rule, list):
        for item in rule:
            yield from _pairs(item)


def _tenant_columns(rule: dict) -> set[str]:
    """Cột so với tenant ở một quyền đã qua tenant_only."""
    ((key, value),) = rule.items()
    if key == "_and":
        return {column for item in value for column in _tenant_columns(item)}
    return {key}


def whole_rows_problem(rule: object, scope: str) -> str | None:
    if tenant_only(rule) and _tenant_columns(rule) == {scope}:
        return None
    return f"cần quyền chỉ lọc cột '{scope}' theo tenant trong token"


def assigned_problem(rule: object, scope: str) -> str | None:
    # _or, _not làm điều kiện theo người dùng có thể không ràng buộc gì; không xếp loại được thì không cho
    # khai.
    pairs = list(_pairs(rule))
    if any(key in ("_or", "_not") for key, _ in pairs):
        return "quyền có _or hay _not, không xác định được tập dòng giao cho người hỏi"
    if tenant_only(rule):
        return "quyền cho đọc mọi dòng của đơn vị; khai whole_unit"
    items = rule.get("_and") if isinstance(rule, dict) and list(rule) == ["_and"] else [rule]
    has_tenant = any(tenant_only(item) and _tenant_columns(item) == {scope} for item in items or [])
    # Chỉ phép bằng: `_neq` với người dùng trong token là "dòng không giao cho tôi", vẫn nhắc tới người dùng.
    has_user = any(k == "_eq" and isinstance(v, str) and v.lower() == USER for k, v in pairs)
    if not (has_tenant and has_user):
        return f"cần quyền lọc '{scope}' theo tenant và có điều kiện theo người dùng trong token"
    return None


def _columns_of(entity: dict) -> list[str]:
    """Cột của chính nguồn mà thực thể đọc; chiều có `via` đọc ở bảng đích nên không tính."""
    found = [entity["scope_column"], *(c["name"] for c in entity.get("columns") or [])]
    found += [d["column"] for d in entity.get("dimensions") or [] if "via" not in d]
    found += [t["column"] for t in entity.get("time_fields") or []]
    for measure in entity["measures"]:
        found += [measure[k] for k in ("column", "count_column") if k in measure]
    return list(dict.fromkeys(found))


def _unreadable(allowed: dict, columns: list[str]) -> list[str]:
    readable = allowed.get("columns", [])
    return [] if readable == "*" else [c for c in columns if c not in readable]


def role_problems(entity: dict, role: str, rowset: str, table: dict) -> list[str]:
    source, scope = entity["source"], entity["scope_column"]
    allowed = permission(table, "select_permissions", role)
    if allowed is None:
        return [f"vai trò '{role}' không đọc được '{source}'"]
    errors = [
        f"vai trò '{role}' không đọc được cột '{c}' của '{source}'"
        for c in _unreadable(allowed, _columns_of(entity))
    ]
    if SCOPE[rowset] != scope:
        return [*errors, f"tập dòng '{rowset}' cần scope_column '{SCOPE[rowset]}', không phải '{scope}'"]
    check = assigned_problem if rowset == "assigned_to_me" else whole_rows_problem
    problem = check(allowed.get("filter") or {}, scope)
    if problem:
        errors.append(f"vai trò '{role}' khai '{rowset}' trên '{source}': {problem}")
    return errors


def join_problems(entity: dict, entities: dict, tables: dict) -> list[str]:
    errors, targets = [], {}
    table = tables[entity["source"]]
    for join in entity.get("joins") or []:
        relation, other = join["relation"], entities.get(join["entity"])
        target = relationship_target(table, relation)
        if target is None or target not in tables:
            errors.append(f"quan hệ '{relation}' không có trong quyền Hasura của '{entity['source']}'")
            continue
        if other is None or other is entity or other["source"] != target:
            errors.append(
                f"joins '{relation}': entity '{join['entity']}' phải là thực thể khác đọc '{target}'"
            )
            continue
        targets[relation] = target
        for role in entity["rowsets"]:
            allowed = permission(tables[target], "select_permissions", role)
            if allowed is None or not tenant_only(allowed.get("filter")):
                errors.append(
                    f"joins '{relation}': vai trò '{role}' không thấy mọi dòng của đơn vị ở '{target}';"
                    " điều kiện qua quan hệ sẽ đổi nghĩa theo vai trò (ADR 0072)"
                )
    for dimension in entity.get("dimensions") or []:
        via = dimension.get("via")
        if via is None:
            continue
        if via not in targets:
            errors.append(f"chiều '{dimension['id']}': via '{via}' không phải quan hệ hợp lệ trong joins")
            continue
        for role in entity["rowsets"]:
            allowed = permission(tables[targets[via]], "select_permissions", role) or {}
            if _unreadable(allowed, [dimension["column"]]):
                errors.append(
                    f"chiều '{dimension['id']}': vai trò '{role}' không đọc được cột '{dimension['column']}'"
                    f" của '{targets[via]}'"
                )
    return errors


def _duplicates(ids: list[str]) -> list[str]:
    return sorted({i for i in ids if ids.count(i) > 1})


def entity_problems(entity: dict, entities: dict, tables: dict) -> list[str]:
    errors = []
    filters = [d["id"] for d in entity.get("dimensions") or []] + [
        t["id"] for t in entity.get("time_fields") or []
    ]
    for kind, ids in (("chiều, trường thời gian", filters), ("số đo", [m["id"] for m in entity["measures"]])):
        errors += [f"mã {kind} '{i}' bị trùng" for i in _duplicates(ids)]
    for dimension in entity.get("dimensions") or []:
        values = [v["value"] for v in dimension.get("values") or []]
        errors += [f"chiều '{dimension['id']}': giá trị '{v}' bị trùng" for v in _duplicates(values)]
    if "min_group_size" in entity and not any("count_column" in m for m in entity["measures"]):
        errors.append("min_group_size cần ít nhất một số đo có count_column để so")
    table = tables.get(entity["source"])
    if table is None:
        return [*errors, f"source '{entity['source']}' không phải bảng trong quyền Hasura của gói"]
    for role, rowset in entity["rowsets"].items():
        errors += role_problems(entity, role, rowset, table)
    return errors + join_problems(entity, entities, tables)


def problems(layer: dict, tables: dict) -> list[str]:
    entities = {}
    errors = [f"mã thực thể '{i}' bị trùng" for i in _duplicates([e["id"] for e in layer["entities"]])]
    for entity in layer["entities"]:
        entities.setdefault(entity["id"], entity)
    # Cùng mã số đo là cùng một con số trên hai tập dòng: trợ lý đổi thực thể theo tập dòng được hỏi (ADR
    # 0084).
    measures: dict[str, tuple] = {}
    for entity in layer["entities"]:
        errors += [f"thực thể '{entity['id']}': {e}" for e in entity_problems(entity, entities, tables)]
        for measure in entity["measures"]:
            shape = (measure["label"], measure.get("unit"))
            if measures.setdefault(measure["id"], shape) != shape:
                errors.append(
                    f"thực thể '{entity['id']}': số đo '{measure['id']}' khác nhãn hay đơn vị với số đo"
                    " cùng mã ở thực thể khác"
                )
    return errors


def read_yaml(path: str):
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True)
    parser.add_argument("--semantics")
    parser.add_argument("--hasura", nargs="*")
    args = parser.parse_args()
    directory = os.path.dirname(args.app)
    try:
        app = read_yaml(args.app)
        path = args.semantics or (os.path.join(directory, app["semantics"]) if app.get("semantics") else None)
        if path is None:
            return 0
        hasura = os.path.join(directory, app["hasura"]) if app.get("hasura") else None
        tables = tables_of(args.hasura or (sorted(glob.glob(f"{hasura}/*.yaml")) if hasura else []))
        errors = [f"{path}: {e}" for e in problems(read_yaml(path), tables)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError) as error:
        errors = [f"{args.app}: không đọc được tệp: {error}"]
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
