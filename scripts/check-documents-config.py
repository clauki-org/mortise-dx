# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm phần tài liệu đính kèm của cấu hình danh mục (detail.documents, contracts/documents.schema.json, ADR
# 0041) với quyền Hasura của gói chứa nó, những luật JSON Schema không diễn đạt được: bảng nối thuộc gói;
# vai trò user, vai trò mà danh mục dùng để đọc (ADR 0023), đọc được mọi cột phần tài liệu nhắc tới; có
# upload thì vai trò của nó thêm được dòng với cột via, file, note, và không cột nào trong đó gắn với tenant
# của token. Thiếu bước này, lỗi chỉ lộ ra khi người dùng mở cơ sở hay đính kèm xong một tệp mà không gắn
# được. Thành phần kiểm lại luật tên lúc chạy (documents.ts). Chữ nhận dạng của tệp (ADR 0092, 0093) chỉ đọc
# qua dòng nối, nên bảng nối phải có quan hệ `file_text` tới platform.file_texts theo tenant và mã tệp,
# hàm <bảng>_file_search nhận phiên của token, và migration gọi platform.file_text_attach với đúng cột tệp;
# thiếu thì "Xem chữ", trợ lý hỏi tệp và nhóm "Văn bản" của trang tìm không thấy tệp của danh mục đó. Gọi từ
# scripts/contracts.sh: --app <app.yaml>; mặc định đọc quyền Hasura, migration và mọi danh mục trên menu theo
# app.yaml, còn --hasura, --migrations, --catalog thay từng phần để kiểm một cấu hình với tệp mẫu.

import argparse
import glob
import os
import re
import sys

import yaml
from app_entries import entries
from form_permissions import permission, tables_of, tenant_columns

# Danh mục không gửi X-Hasura-Role khi đọc, nên Hasura dùng vai trò mặc định của token là user (ADR 0023).
READ_ROLE = "user"
SESSION = "hasura_session"
FILE_TEXTS = {"schema": "platform", "name": "file_texts"}
ATTACH = re.compile(
    r"platform\.file_text_attach\(\s*'([A-Za-z0-9_]+)\.([A-Za-z0-9_]+)'(?:::regclass)?\s*,\s*'([A-Za-z0-9_]+)'",
    re.IGNORECASE,
)


def read_yaml(path: str):
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


def read_problems(documents: dict, label: str, tables: dict) -> list[str]:
    source = documents["source"]
    if source not in tables:
        return [f"{label}: bảng nối '{source}' không có trong quyền Hasura của gói"]
    allowed = permission(tables[source], "select_permissions", READ_ROLE)
    if allowed is None:
        return [f"{label}: vai trò '{READ_ROLE}' không đọc được '{source}'; danh mục đọc bằng vai trò này"]
    readable = allowed.get("columns", [])
    names = [documents["via"], documents["file"], *(f["name"] for f in documents.get("fields", []))]
    if documents.get("sort"):
        names.append(documents["sort"]["field"])
    return [
        f"{label}: vai trò '{READ_ROLE}' không đọc được cột '{name}' của '{source}'"
        for name in dict.fromkeys(names)
        if readable != "*" and name not in readable
    ]


def upload_problems(documents: dict, label: str, tables: dict) -> list[str]:
    upload, source = documents.get("upload"), documents["source"]
    if upload is None or source not in tables:
        return []
    role = upload.get("role", "user")
    allowed = permission(tables[source], "insert_permissions", role)
    if allowed is None:
        return [
            f"{label}: vai trò '{role}' không thêm được dòng vào '{source}'; "
            "sửa upload.role hoặc quyền của gói"
        ]
    writable, bound = allowed.get("columns", []), tenant_columns(allowed)
    errors = []
    for name in dict.fromkeys(n for n in (documents["via"], documents["file"], upload.get("note")) if n):
        # Cột gắn với tenant do token quyết định; trình duyệt gửi giá trị cho cột đó thì Hasura từ chối
        # hoặc bỏ qua.
        if name in bound:
            errors.append(
                f"{label}: cột '{name}' gắn với tenant của token, không dùng làm via, file hay note"
            )
        elif writable != "*" and name not in writable:
            errors.append(f"{label}: vai trò '{role}' không ghi được cột '{name}' của '{source}'")
    return errors


def attached_files(paths: list[str]) -> dict[str, str]:
    """Cột tệp mà migration gắn cho mỗi bảng nối <lược đồ>_<bảng>; lần gọi sau cùng (theo tên tệp) thắng."""
    found: dict[str, str] = {}
    for path in sorted(paths, key=os.path.basename):
        with open(path, encoding="utf-8") as file:
            up = file.read().split("-- migrate:down")[0]
        for schema, table, column in ATTACH.findall(up):
            found[f"{schema}_{table}"] = column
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


def text_problems(documents: dict, label: str, context: dict) -> list[str]:
    source, file = documents["source"], documents["file"]
    table = context["tables"].get(source)
    if table is None:
        return []
    name = f"{table['table']['schema']}.{table['table']['name']}"
    related = [r for r in table.get("object_relationships") or [] if r.get("name") == "file_text"]
    manual = ((related[0].get("using") or {}).get("manual_configuration") or {}) if related else {}
    errors = []
    # Ghép thiếu mã tệp thì mỗi dòng nối mở chữ của mọi tệp trong tenant, đúng chỗ hở cần bịt.
    if manual.get("remote_table") != FILE_TEXTS or manual.get("column_mapping") != {
        "tenant_id": "tenant_id",
        file: "file_id",
    }:
        errors.append(
            f"{label}: '{source}' cần quan hệ file_text tới platform.file_texts với column_mapping "
            f"{{tenant_id: tenant_id, {file}: file_id}}; chữ nhận dạng chỉ đọc qua quan hệ này"
        )
    function = context["functions"].get(f"{source}_file_search")
    if (function or {}).get("configuration", {}).get("session_argument") != SESSION:
        errors.append(
            f"{label}: hasura/ của gói chưa đăng ký hàm {name}_file_search kèm session_argument: {SESSION}"
        )
    if context["attached"].get(source) != file:
        errors.append(
            f"{label}: không migration nào của gói gọi platform.file_text_attach('{name}', '{file}')"
        )
    return errors


def node_problems(node: dict, context: dict, where: str) -> list[str]:
    detail = node.get("detail") or {}
    errors = []
    documents = detail.get("documents")
    tables = context["tables"]
    if documents:
        label = f"{where}phần tài liệu"
        errors += read_problems(documents, label, tables) + upload_problems(documents, label, tables)
        errors += text_problems(documents, label, context)
    for child in detail.get("children", []):
        errors += node_problems(child, context, f"{where}{child['id']}: ")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True)
    # Thư mục đọc tệp cấu hình của mục menu thay cho thư mục gói (scripts/contracts.sh package --configs).
    parser.add_argument("--configs")
    parser.add_argument("--hasura", nargs="*")
    parser.add_argument("--migrations", nargs="*")
    parser.add_argument("--catalog")
    args = parser.parse_args()
    directory = os.path.dirname(args.app)
    try:
        app = read_yaml(args.app)
        hasura = os.path.join(directory, app["hasura"]) if app.get("hasura") else None
        hasura_files = args.hasura or (sorted(glob.glob(f"{hasura}/*.yaml")) if hasura else [])
        migrations = os.path.join(directory, app["database"]["migrations"]) if app.get("database") else None
        migration_files = args.migrations or (glob.glob(f"{migrations}/*.sql") if migrations else [])
        context = {
            "tables": tables_of(hasura_files),
            "functions": declared_functions(hasura_files),
            "attached": attached_files(migration_files),
        }
        if args.catalog:
            paths = [args.catalog]
        else:
            catalogs = [e for e in entries(app) if e["component"] == "catalog"]
            paths = [os.path.join(args.configs or directory, e["config"]) for e in catalogs]
        errors = []
        for path in paths:
            errors += [f"{path}: {error}" for error in node_problems(read_yaml(path), context, "")]
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as error:
        errors = [f"không đọc được tệp: {error}; sửa theo contracts/documents.schema.json"]
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
