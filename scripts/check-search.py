# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đối chiếu tìm toàn văn mà danh mục của gói khai (`global_search` trong contracts/catalog.schema.json, ADR
# 0093) với migration và quyền Hasura của chính gói, những luật JSON Schema không diễn đạt được. Chỉ mục gồm
# mọi cột khai, và mọi vai trò đọc được bảng gọi được hàm tìm (Hasura suy quyền gọi hàm từ quyền đọc bảng kết
# quả), nên vai trò nào không đọc được một cột tìm sẽ tìm ra dòng nhờ chữ trong cột đó: bị chặn ở đây. Cột
# khai phải đúng cột mà migration truyền cho platform.search_attach, và hasura/ phải đăng ký hàm <bảng>_search
# nhận phiên của token. Gọi từ scripts/contracts.sh package (make check-fast và bộ cài gói): --app <app.yaml>
# --configs <thư mục cấu hình>.

import argparse
import glob
import os
import re
import sys

import yaml
from form_permissions import permission, tables_of

SESSION = "hasura_session"
ATTACH = re.compile(
    r"platform\.search_attach\(\s*'([A-Za-z0-9_]+)\.([A-Za-z0-9_]+)'(?:::regclass)?\s*,\s*ARRAY\s*\[([^\]]*)\]",
    re.IGNORECASE,
)


def read_yaml(path: str):
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


def attached_columns(paths: list[str]) -> dict[str, list[str]]:
    """Cột mà migration gắn cho mỗi bảng <lược đồ>_<bảng>; lần gọi sau cùng (theo thứ tự migration) thắng."""
    found: dict[str, list[str]] = {}
    for path in sorted(paths, key=os.path.basename):
        with open(path, encoding="utf-8") as file:
            up = file.read().split("-- migrate:down")[0]
        for schema, table, columns in ATTACH.findall(up):
            found[f"{schema}_{table}"] = re.findall(r"'([^']*)'", columns)
    return found


def declared_functions(paths: list[str]) -> dict[str, dict]:
    """Hàm khai trong hasura/ của gói, theo <lược đồ>_<tên>."""
    functions = {}
    for path in paths:
        for entry in read_yaml(path) or []:
            if isinstance(entry, dict) and "function" in entry:
                function = entry["function"]
                functions[f"{function['schema']}_{function['name']}"] = entry
    return functions


def role_problems(table: dict, source: str, columns: list[str]) -> list[str]:
    errors = []
    for rule in table.get("select_permissions") or []:
        readable = permission(table, "select_permissions", rule["role"]).get("columns", [])
        if readable == "*":
            continue
        missing = [c for c in columns if c not in readable]
        if missing:
            errors.append(
                f"vai trò '{rule['role']}' đọc được '{source}' nhưng không đọc được cột {', '.join(missing)};"
                " vai trò đó sẽ tìm ra dòng nhờ chữ trong cột mình không được xem"
            )
    return errors


def config_problems(config: dict, context: dict) -> list[str]:
    search = config.get("global_search")
    if not search:
        return []
    source, schema = config["source"], context["schema"]
    table = context["tables"].get(source)
    if table is None or table["table"]["schema"] != schema:
        return [f"global_search: source '{source}' không phải bảng của gói trong hasura/ (lược đồ {schema})"]
    plain = {f["name"] for f in config["fields"] if "." not in f["name"]}
    columns = search["columns"]
    shown = [
        config.get("key", "id"),
        (config.get("detail") or {}).get("title") or config["list"]["columns"][0],
    ]
    shown += [search["subtitle"]] if "subtitle" in search else []
    errors = [
        f"global_search: '{name}' không phải cột của bảng đã khai trong fields"
        for name in [*columns, *shown[1:]]
        if name not in plain
    ]
    errors += [
        f"global_search: {e}" for e in role_problems(table, source, list(dict.fromkeys(columns + shown)))
    ]
    function = context["functions"].get(f"{source}_search")
    if function is None:
        errors.append(
            f"global_search: hasura/ của gói chưa đăng ký hàm {schema}.{table['table']['name']}_search"
        )
    elif (function.get("configuration") or {}).get("session_argument") != SESSION:
        errors.append(f"global_search: hàm {source}_search cần configuration.session_argument: {SESSION}")
    attached = context["attached"].get(source)
    if attached is None:
        errors.append(
            f"global_search: không migration nào của gói gọi platform.search_attach("
            f"'{schema}.{table['table']['name']}', ARRAY[...])"
        )
    elif attached != columns:
        errors.append(f"global_search: cột {columns} khác cột migration gắn chỉ mục {attached}; sửa cho khớp")
    return errors


def problems(app: dict, directory: str, configs: str) -> list[str]:
    hasura = os.path.join(directory, app["hasura"]) if app.get("hasura") else None
    hasura_files = sorted(glob.glob(f"{hasura}/*.yaml")) if hasura else []
    database = app["database"]
    context = {
        "schema": database["schema"],
        "tables": tables_of(hasura_files),
        "functions": declared_functions(hasura_files),
        "attached": attached_columns(glob.glob(os.path.join(directory, database["migrations"], "*.sql"))),
    }
    errors = []
    for item in app.get("menu", []) + app.get("blocks", []):
        if item["component"] != "catalog":
            continue
        path = os.path.join(configs, item["config"])
        errors += [f"{path}: {e}" for e in config_problems(read_yaml(path), context)]
    return list(dict.fromkeys(errors))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True)
    parser.add_argument("--configs")
    args = parser.parse_args()
    directory = os.path.dirname(args.app)
    try:
        errors = problems(read_yaml(args.app), directory, args.configs or directory)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError) as error:
        errors = [f"{args.app}: không đọc được tệp: {error}"]
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
