# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm mẫu báo cáo (contracts/report.schema.json, ADR 0103) với gói chứa nó, những luật JSON Schema
# không diễn đạt được: mỗi nguồn đọc bảng hay view trong quyền Hasura của chính gói, vai trò của nguồn
# (bỏ trống là user) đọc được mọi cột nguồn nhắc tới; mỗi chỗ điền {nguồn.cột} trong đoạn văn trỏ tới
# một nguồn một dòng đã khai và một cột nguồn đó đọc; mỗi bảng trỏ tới một nguồn nhiều dòng và chỉ
# hiện cột nguồn đó đọc; ngoài chỗ điền không có dấu ngoặc nhọn. Thiếu bước này, chỗ điền sai tên chỉ
# lộ ra khi người xuất mở trang, và thành phần sẽ chặn tạo PDF. Thành phần kiểm lại các luật về chỗ
# điền lúc chạy (platform/web/src/report.ts). Gọi từ scripts/contracts.sh: --app <app.yaml>; --hasura
# và --report thay quyền và mẫu của gói để kiểm một mẫu với tệp thử (scripts/test_check_report.py).

import argparse
import glob
import os
import re
import sys

import yaml
from app_entries import entries
from form_permissions import permission, tables_of

PLACEHOLDER = re.compile(r"\{([^{}]*)\}")
REFERENCE = re.compile(r"([a-z_][a-z0-9_]*)\.([a-z_][a-z0-9_]*)")


def read_yaml(path: str):
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


def source_problems(source: dict, tables: dict) -> list[str]:
    label = f"nguồn '{source['id']}'"
    field, role = source["field"], source.get("role", "user")
    if field not in tables:
        return [f"{label}: field '{field}' không phải bảng trong quyền Hasura của gói"]
    allowed = permission(tables[field], "select_permissions", role)
    if allowed is None:
        return [f"{label}: vai trò '{role}' không đọc được '{field}'; sửa role hoặc quyền của gói"]
    columns = allowed.get("columns", [])
    # Computed field (ví dụ diện tích của một cơ sở do hàm SQL tính) đọc được như cột khi quyền liệt kê nó.
    readable = None if columns == "*" else {*columns, *allowed.get("computed_fields", [])}
    named = [*source["fields"], *([source["where"]["field"]] if source.get("where") else [])]
    named += [order["column"] for order in source.get("order_by", [])]
    return [
        f"{label}: vai trò '{role}' không đọc được cột '{column}' của '{field}'"
        for column in dict.fromkeys(named)
        if readable is not None and column not in readable
    ]


def paragraph_problems(text: str, index: int, sources: dict) -> list[str]:
    label = f"đoạn {index}"
    errors = []
    for found in PLACEHOLDER.finditer(text):
        match = REFERENCE.fullmatch(found.group(1))
        if not match:
            errors.append(f"{label}: chỗ điền '{found.group(0)}' phải có dạng {{nguồn.cột}}")
            continue
        name, column = match.groups()
        source = sources.get(name)
        if source is None:
            errors.append(f"{label}: chỗ điền '{found.group(0)}' nhắc nguồn '{name}' chưa khai ở sources")
        elif source["rows"] != "one":
            errors.append(
                f"{label}: chỗ điền '{found.group(0)}' cần nguồn một dòng (rows: one), '{name}' là nhiều dòng"
            )
        elif column not in source["fields"]:
            errors.append(
                f"{label}: chỗ điền '{found.group(0)}' nhắc cột '{column}' mà nguồn '{name}' không đọc"
            )
    if "{" in PLACEHOLDER.sub("", text) or "}" in PLACEHOLDER.sub("", text):
        errors.append(f"{label}: có dấu ngoặc nhọn ngoài chỗ điền {{nguồn.cột}}")
    return errors


def table_problems(table: dict, index: int, sources: dict) -> list[str]:
    label = f"bảng {index}"
    source = sources.get(table["source"])
    if source is None:
        return [f"{label}: source '{table['source']}' chưa khai ở sources"]
    if source["rows"] != "many":
        return [
            f"{label}: source '{table['source']}' là nguồn một dòng; bảng cần nguồn nhiều dòng (rows: many)"
        ]
    return [
        f"{label}: cột '{column['field']}' không có trong fields của nguồn '{table['source']}'"
        for column in table["columns"]
        if column["field"] not in source["fields"]
    ]


def report_problems(report: dict, tables: dict) -> list[str]:
    ids = [source["id"] for source in report["sources"]]
    errors = [f"nguồn '{name}' được khai hai lần" for name in sorted({n for n in ids if ids.count(n) > 1})]
    sources = {source["id"]: source for source in report["sources"]}
    for source in report["sources"]:
        errors += source_problems(source, tables)
    for index, part in enumerate(report["body"], 1):
        if "paragraph" in part:
            errors += paragraph_problems(part["paragraph"], index, sources)
        else:
            errors += table_problems(part["table"], index, sources)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True)
    # Thư mục đọc tệp cấu hình của mục menu thay cho thư mục gói (scripts/contracts.sh package --configs).
    parser.add_argument("--configs")
    parser.add_argument("--hasura", nargs="*")
    parser.add_argument("--report")
    args = parser.parse_args()
    directory = os.path.dirname(args.app)
    try:
        app = read_yaml(args.app)
        hasura = os.path.join(directory, app["hasura"]) if app.get("hasura") else None
        tables = tables_of(args.hasura or (sorted(glob.glob(f"{hasura}/*.yaml")) if hasura else []))
        if args.report:
            reports = [args.report]
        else:
            items = [e for e in entries(app) if e["component"] == "report"]
            reports = [os.path.join(args.configs or directory, e["config"]) for e in items]
        errors = []
        for path in reports:
            errors += [f"{path}: {error}" for error in report_problems(read_yaml(path), tables)]
    except (OSError, ValueError, yaml.YAMLError) as error:
        errors = [f"không đọc được tệp: {error}"]
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
