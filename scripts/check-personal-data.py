# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm cột dữ liệu cá nhân mà gói khai (`personal_data` trong app.yaml, ADR 0094) không lộ bản gốc cho vai trò
# ngoài raw_roles. Che ở CSDL: vai trò khác chỉ đọc computed field `masked`; bước này kiểm mọi đường đọc mà
# gói khai được: quyền đọc trong hasura/ (kể cả cột "*"), view trong migration chép lại cột, danh mục (tìm,
# lọc, thứ tự, tiêu đề, biến của nút, biểu mẫu sửa điền sẵn, trường qua quan hệ), tìm kiếm chung (chỉ mục
# toàn văn giữ bản gốc), lớp ngữ nghĩa và cấu hình thành phần khác đọc bảng đó. Gọi từ scripts/contracts.sh
# package (make check-fast và bộ cài gói): --app <app.yaml> [--configs <thư mục cấu hình>].

import argparse
import glob
import os
import re
import sys

import yaml
from form_permissions import relationship_target, roles_of, tables_of

ATTACH = re.compile(r"platform\.search_attach\(\s*'[A-Za-z0-9_]+\.([A-Za-z0-9_]+)'([^;]*)", re.IGNORECASE)
VIEW = re.compile(
    r"CREATE\s+(?:OR\s+REPLACE\s+)?(?:MATERIALIZED\s+)?VIEW\s+([A-Za-z0-9_.]+)(.*?);", re.I | re.S
)
# Khóa của một loại đối tượng trong danh mục không xét chung: fields xét riêng (trường được che), children là
# loại đối tượng con có bảng riêng, documents là bảng nối giấy tờ, add và import chỉ thêm dòng, không điền sẵn
# giá trị đã đọc.
NODE_SKIP = {"fields", "children", "documents", "add", "import", "source", "writes", "title", "label", "id"}


def read_yaml(path: str):
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


def declarations(app: dict) -> dict[str, list[dict]]:
    """Khai báo theo trường gốc GraphQL <lược đồ>_<bảng>."""
    schema = app["database"]["schema"]
    found: dict[str, list[dict]] = {}
    for item in app.get("personal_data") or []:
        found.setdefault(f"{schema}_{item['table']}", []).append(item)
    return found


def hasura_problems(source: str, items: list[dict], tables: dict) -> list[str]:
    table = tables.get(source)
    if table is None:
        return [f"{source}: khai personal_data nhưng hasura/ của gói không đăng ký bảng này"]
    errors = []
    computed = {field.get("name") for field in table.get("computed_fields") or []}
    for item in items:
        column, masked, raw = item["column"], item["masked"], set(item["raw_roles"])
        if masked not in computed:
            errors.append(f"{source}: thiếu computed field '{masked}' che cột '{column}' trong hasura/")
        for rule in table.get("select_permissions") or []:
            role, allowed = rule["role"], rule["permission"]
            columns = allowed.get("columns", [])
            if role not in raw and (columns == "*" or column in columns):
                errors.append(
                    f"{source}: vai trò '{role}' đọc được cột dữ liệu cá nhân '{column}' (columns"
                    f" {'*' if columns == '*' else 'có tên cột'}); chỉ {sorted(raw)} được đọc bản gốc"
                )
            # Danh mục đọc bản đã che bằng mọi vai trò nó dùng; thiếu thì truy vấn bị Hasura từ chối.
            if masked not in (allowed.get("computed_fields") or []):
                errors.append(f"{source}: quyền đọc của vai trò '{role}' thiếu computed_fields [{masked}]")
    return errors


def view_problems(migrations: list[str], schema: str, protected: dict[str, list[dict]]) -> list[str]:
    """View dựng lại cột dữ liệu cá nhân thì vai trò đọc view đọc được bản gốc, trừ khi view cũng được
    khai. Chỉ mục toàn văn trên cột đó cũng vậy."""
    errors = []
    columns = {item["column"] for items in protected.values() for item in items}
    for path in sorted(migrations, key=os.path.basename):
        with open(path, encoding="utf-8") as file:
            up = file.read().split("-- migrate:down")[0]
        for name, body in VIEW.findall(up):
            view = name.split(".")[-1]
            own = {item["column"] for item in protected.get(f"{schema}_{view}", [])}
            for column in sorted(columns - own):
                if re.search(rf"\b{re.escape(column)}\b", body):
                    errors.append(
                        f"{os.path.basename(path)}: view {name} chứa cột dữ liệu cá nhân '{column}';"
                        " khai view đó ở personal_data hoặc bỏ cột"
                    )
        for table, rest in ATTACH.findall(up):
            for item in protected.get(f"{schema}_{table}", []):
                if f"'{item['column']}'" in rest:
                    errors.append(
                        f"{os.path.basename(path)}: platform.search_attach đánh chỉ mục cột dữ liệu cá nhân"
                        f" '{item['column']}'; chỉ mục giữ bản gốc nên ai tìm cũng dò được"
                    )
    return errors


def mentions(value: object, name: str, path: str = "") -> list[str]:
    """Đường dẫn của mọi chỗ nhắc tên cột trong một phần cấu hình: giá trị chữ, khóa của bảng khóa."""
    found = []
    if isinstance(value, str):
        found += [path] if value == name else []
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found += mentions(item, name, f"{path}[{index}]")
    elif isinstance(value, dict):
        for key, item in value.items():
            here = f"{path}.{key}" if path else str(key)
            found += [here] if key == name else []
            found += mentions(item, name, here)
    return found


def field_problems(node: dict, items: list[dict], tables: dict, protected: dict) -> list[str]:
    errors = []
    for field in node.get("fields") or []:
        head, _, tail = field["name"].partition(".")
        if tail:
            target = relationship_target(tables.get(node["source"], {}), head)
            if any(item["column"] == tail for item in protected.get(target, [])):
                errors.append(
                    f"trường '{field['name']}' đọc cột dữ liệu cá nhân qua quan hệ;"
                    " khai ở danh mục của bảng đó"
                )
            continue
        item = next((i for i in items if i["column"] == head), None)
        masked = field.get("masked")
        if item is None:
            if masked:
                errors.append(f"trường '{head}' khai masked nhưng không có trong personal_data của app.yaml")
            continue
        want = {"field": item["masked"], "roles": sorted(item["raw_roles"])}
        if not masked or {"field": masked.get("field"), "roles": sorted(masked.get("roles") or [])} != want:
            errors.append(f"trường '{head}' là dữ liệu cá nhân: cần masked: {want} theo app.yaml")
    return errors


def node_problems(node: dict, tables: dict, protected: dict, where: str) -> list[str]:
    items = protected.get(node["source"], [])
    errors = [f"{where}: {e}" for e in field_problems(node, items, tables, protected)]
    for item in items:
        column, raw = item["column"], set(item["raw_roles"])
        for key, value in node.items():
            if key in NODE_SKIP:
                continue
            part = value
            if key == "list":
                part = {k: v for k, v in value.items() if k != "columns"}
            if key == "detail":
                # Biểu mẫu sửa điền sẵn giá trị đã đọc: vai trò chỉ đọc bản che sẽ ghi bản che đè bản gốc.
                # Biểu mẫu chạy bằng bất kỳ vai trò nào trong role, nên mọi vai trò đó phải đọc bản gốc.
                edit = (value.get("edit") or {}).get("form") or {}
                keep = all(role in raw for role in roles_of(edit))
                part = {
                    k: v
                    for k, v in value.items()
                    if k not in {"children", "documents"} and (k != "edit" or not keep)
                }
            errors += [
                f"{where}: {key}.{path} nhắc cột dữ liệu cá nhân '{column}'; chỉ hiện được qua fields.masked"
                for path in mentions(part, column)
            ]
    for child in [*(node.get("children") or []), *((node.get("detail") or {}).get("children") or [])]:
        errors += node_problems(child, tables, protected, f"{where} > {child.get('id', child['source'])}")
    return errors


def semantics_problems(semantics: dict, tables: dict, protected: dict) -> list[str]:
    errors = []
    for entity in semantics.get("entities") or []:
        source = entity["source"]
        used = {source: [c["name"] for c in entity.get("columns") or []]}
        for dimension in entity.get("dimensions") or []:
            target = source
            if "via" in dimension:
                target = relationship_target(tables.get(source, {}), dimension["via"]) or source
            used.setdefault(target, []).append(dimension["column"])
        used[source] += [t["column"] for t in entity.get("time_fields") or []]
        used[source] += [
            m[k] for m in entity.get("measures") or [] for k in ("column", "count_column") if k in m
        ]
        for target, columns in used.items():
            for item in protected.get(target, []):
                roles = sorted(set(entity["rowsets"]) - set(item["raw_roles"]))
                if item["column"] in columns and roles:
                    errors.append(
                        f"lớp ngữ nghĩa: thực thể '{entity['id']}' cho vai trò {roles}"
                        " hỏi cột dữ liệu cá nhân"
                        f" '{item['column']}' của '{target}'"
                    )
    return errors


def other_problems(config: object, protected: dict) -> list[str]:
    """Cấu hình thành phần khác (bảng điều hành, bản đồ, trợ lý) đọc bằng vai trò mặc định và không biết che:
    nhắc bảng có cột dữ liệu cá nhân thì không được nhắc cột đó."""
    errors = []
    for source, items in protected.items():
        if not mentions(config, source):
            continue
        for item in items:
            errors += [
                f"{path} nhắc cột dữ liệu cá nhân '{item['column']}'"
                for path in mentions(config, item["column"])
            ]
    return errors


def problems(app: dict, directory: str, configs: str) -> list[str]:
    protected = declarations(app)
    if not protected:
        return []
    hasura = os.path.join(directory, app["hasura"]) if app.get("hasura") else None
    tables = tables_of(sorted(glob.glob(f"{hasura}/*.yaml"))) if hasura else {}
    schema = app["database"]["schema"]
    errors = []
    for source, items in protected.items():
        errors += hasura_problems(source, items, tables)
    migrations = glob.glob(os.path.join(directory, app["database"]["migrations"], "*.sql"))
    errors += view_problems(migrations, schema, protected)
    for item in app.get("menu", []) + app.get("blocks", []):
        path = os.path.join(configs, item["config"])
        config = read_yaml(path)
        if item["component"] == "catalog":
            errors += node_problems(config, tables, protected, path)
        else:
            errors += [f"{path}: {e}" for e in other_problems(config, protected)]
    if app.get("semantics"):
        semantics = read_yaml(os.path.join(directory, app["semantics"]))
        errors += semantics_problems(semantics, tables, protected)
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
