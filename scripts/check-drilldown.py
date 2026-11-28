# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm số trỏ về bản ghi nguồn (ADR 0072) với gói chứa nó, những luật JSON Schema không diễn đạt được. Điều
# kiện có tên của danh mục (presets): vai trò của điều kiện đọc được bảng của danh mục, mỗi cột trong where
# nằm trong quyền đọc của vai trò đó, mỗi quan hệ có khai trong quyền Hasura của gói và bảng đích cũng đọc
# được bằng vai trò đó, phép so nằm trong bộ phép mà thành phần nhận. Thẻ số trỏ về bản ghi (card.source):
# item là mục danh mục của gói, preset có trong danh mục đó, vai trò của preset bằng vai trò của khối, và
# vai trò đó thấy mọi dòng của đơn vị ở cả view của khối lẫn bảng của danh mục (quyền chỉ lọc theo tenant).
# Thiếu luật cuối, số đếm cho cả xã mở ra danh sách chỉ có dòng được phân công cho người xem, hai con số
# lệch nhau mà không ai báo. Quyền đọc qua scripts/form_permissions.py. Gọi từ scripts/contracts.sh: --app
# <app.yaml>; --configs, --hasura và --config <mục>=<tệp> thay thư mục cấu hình, tệp quyền và tệp của một
# mục để kiểm ví dụ của hợp đồng.

import argparse
import glob
import os
import sys

import yaml
from app_entries import entries
from form_permissions import permission, tables_of

# Cùng bộ phép với mô tả where trong contracts/catalog.schema.json.
OPERATORS = {"_eq", "_neq", "_gt", "_gte", "_lt", "_lte", "_in", "_nin", "_is_null", "_regex"}
TENANT = "x-hasura-tenant-id"


def read_yaml(path: str):
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


def tenant_only(rule: object) -> bool:
    """Quyền chỉ lọc theo tenant của token: một cột so _eq với biến tenant, hay _and của các điều kiện đó."""
    if not isinstance(rule, dict) or len(rule) != 1:
        return False
    ((key, value),) = rule.items()
    if key == "_and":
        return isinstance(value, list) and bool(value) and all(tenant_only(item) for item in value)
    eq = value.get("_eq") if isinstance(value, dict) else None
    return not key.startswith("_") and len(value) == 1 and isinstance(eq, str) and eq.lower() == TENANT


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


def where_problems(where: object, source: str, role: str, tables: dict, at: str) -> list[str]:
    """Lỗi của một bool_exp trên bảng `source` khi đọc bằng `role`; `at` là chỗ của nó trong cấu hình."""
    if not isinstance(where, dict):
        return [f"{at}: cần một bảng khóa (bool_exp của Hasura)"]
    allowed = permission(tables[source], "select_permissions", role)
    if allowed is None:
        return [f"{at}: vai trò '{role}' không đọc được '{source}'"]
    columns = allowed.get("columns", [])
    errors = []
    for key, value in where.items():
        place = f"{at}.{key}"
        if key in ("_and", "_or"):
            items = value if isinstance(value, list) else [None]
            for index, item in enumerate(items):
                errors += where_problems(item, source, role, tables, f"{place}[{index}]")
        elif key == "_not":
            errors += where_problems(value, source, role, tables, place)
        elif key.startswith("_"):
            errors.append(f"{place}: '{key}' không phải phép so mà danh mục nhận ở chỗ này")
        elif columns == "*" or key in columns:
            if not isinstance(value, dict) or not value or not set(value) <= OPERATORS:
                errors.append(f"{place}: cột cần phép so trong {', '.join(sorted(OPERATORS))}")
        elif (target := relationship_target(tables[source], key)) is not None:
            if target not in tables:
                errors.append(f"{place}: quan hệ trỏ tới '{target}' không có trong quyền của gói")
            else:
                errors += where_problems(value, target, role, tables, place)
        else:
            errors.append(
                f"{place}: '{key}' không phải cột đọc được hay quan hệ của '{source}' với vai trò '{role}'"
            )
    return errors


def preset_problems(catalog: dict, tables: dict) -> list[str]:
    source = catalog.get("source")
    presets = catalog.get("presets") or {}
    if presets and source not in tables:
        return [f"source '{source}' không phải bảng trong quyền Hasura của gói"]
    errors = []
    # Danh sách đọc khóa và các cột của list.columns bằng vai trò của điều kiện, không phải bằng user.
    shown = [catalog.get("key", "id"), *(catalog.get("list") or {}).get("columns", [])]
    for name, preset in presets.items():
        role = preset.get("role", "user")
        problems = where_problems(preset.get("where"), source, role, tables, f"presets.{name}.where")
        allowed = permission(tables[source], "select_permissions", role) or {}
        columns = allowed.get("columns", [])
        if not problems and columns != "*":
            problems += [
                f"presets.{name}: vai trò '{role}' không đọc được cột '{column}' mà danh sách hiện"
                for column in shown
                if column not in columns
            ]
        errors += problems
    return errors


def where_tables(where: object, source: str, tables: dict) -> list[str]:
    """Bảng mà where đi qua, kể cả bảng đích của quan hệ: quyền ở đó cũng quyết định dòng nào khớp."""
    if not isinstance(where, dict):
        return [source]
    found = [source]
    for key, value in where.items():
        if key in ("_and", "_or") and isinstance(value, list):
            found += [table for item in value for table in where_tables(item, source, tables)]
        elif key == "_not":
            found += where_tables(value, source, tables)
        elif not key.startswith("_") and source in tables:
            target = relationship_target(tables[source], key)
            if target:
                found += where_tables(value, target, tables)
    return list(dict.fromkeys(found))


def card_problems(dashboard: dict, items: dict, configs: dict, tables: dict) -> list[str]:
    errors = []
    for panel in dashboard.get("panels") or []:
        for card in panel.get("cards") or []:
            link = card.get("source")
            if link is None:
                continue
            at = f"khối '{panel['id']}': thẻ '{card['column']}': source"
            if "graphql" not in panel:
                errors.append(f"{at} chỉ dùng với nguồn graphql")
                continue
            errors += [f"{at}: {problem}" for problem in source_problems(panel, link, items, configs, tables)]
    return errors


def source_problems(panel: dict, link: dict, items: dict, configs: dict, tables: dict) -> list[str]:
    entry = items.get(link["item"])
    if entry is None or entry["component"] != "catalog":
        return [f"item '{link['item']}' không phải mục danh mục của gói"]
    catalog = configs.get(link["item"]) or {}
    preset = (catalog.get("presets") or {}).get(link["preset"])
    if preset is None:
        return [f"preset '{link['preset']}' không có trong presets của '{link['item']}'"]
    role, own = preset.get("role", "user"), panel.get("role", "user")
    if role != own:
        return [
            f"vai trò của preset '{role}' khác vai trò của khối '{own}'; người thấy số phải mở được danh sách"
        ]
    errors = []
    # Bảng đích của quan hệ trong where cũng phải thấy mọi dòng: với quyền chỉ đọc dòng của chính mình,
    # "không có dòng phân công nào" thành "mình không được phân công".
    reached = where_tables(preset.get("where"), catalog.get("source"), tables)
    for table in dict.fromkeys([panel["graphql"]["field"], *reached]):
        allowed = permission(tables[table], "select_permissions", role) if table in tables else None
        if allowed is None or not tenant_only(allowed.get("filter")):
            errors.append(
                f"vai trò '{role}' không thấy mọi dòng của đơn vị ở '{table}'; số và danh sách sẽ lệch nhau"
            )
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True)
    parser.add_argument("--hasura", nargs="*")
    # Thư mục đọc tệp cấu hình của mục menu thay thư mục gói (scripts/contracts.sh package --configs).
    parser.add_argument("--configs")
    parser.add_argument(
        "--config", action="append", default=[], help="<mục>=<tệp>, thay tệp cấu hình của mục"
    )
    args = parser.parse_args()
    directory = os.path.dirname(args.app)
    try:
        app = read_yaml(args.app)
        hasura = os.path.join(directory, app["hasura"]) if app.get("hasura") else None
        tables = tables_of(args.hasura or (sorted(glob.glob(f"{hasura}/*.yaml")) if hasura else []))
        items = {entry["id"]: entry for entry in entries(app)}
        base = args.configs or directory
        paths = {name: os.path.join(base, entry["config"]) for name, entry in items.items()}
        paths |= dict(override.split("=", 1) for override in args.config)
        # Chỉ đọc tệp có thật: ví dụ của hợp đồng khai tệp không có cho mục không được --config thay.
        configs = {name: read_yaml(path) for name, path in paths.items() if os.path.exists(path)}
        errors = []
        for name, entry in items.items():
            config = configs.get(name)
            if not isinstance(config, dict):
                continue
            if entry["component"] == "catalog":
                errors += [f"{paths[name]}: {e}" for e in preset_problems(config, tables)]
            if entry["component"] == "dashboard":
                errors += [f"{paths[name]}: {e}" for e in card_problems(config, items, configs, tables)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError) as error:
        errors = [f"không đọc được tệp: {error}"]
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
