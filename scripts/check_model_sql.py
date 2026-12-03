# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần đọc migration của bộ kiểm độc lập (scripts/check-model-package.py, ADR 0088): phần up của từng tệp,
# bảng tạo ra, khóa ngoại, lời gọi core.audit_attach, lệnh cấm. Đọc văn bản bằng biểu thức chính quy, không
# phân tích cú pháp SQL: đủ cho dạng lệnh của gói khai báo (ADR 0022). Không dùng chung mã với bộ sinh.

import glob
import os
import re

import yaml

# Danh sách cột đích có thể bỏ trống: PostgreSQL khi đó trỏ tới khóa chính một cột của bảng đích, nên thiếu nó
# được tính như không có tenant_id.
TARGET = r"references\s+([\w.]+)(?:\s*\(([^)]*)\))?"
FK = re.compile(r"foreign\s+key\s*\(([^)]*)\)\s*" + TARGET, re.I)
INLINE_FK = re.compile(r"^\s*(?:add\s+(?:column\s+)?)?(\w+)\s[^,]*?\b" + TARGET, re.I | re.S)
FORBIDDEN = re.compile(r"\b(grant|revoke|drop)\b|\bowner\s+to\b", re.I)
# Hai dạng DROP không xóa gì, chỉ nhận ở gói sinh từ mô hình: bỏ NOT NULL của một cột, và thay một ràng buộc
# bằng chính tên đó trong cùng câu (nới, siết CHECK của migration nối tiếp, ADR 0088).
ALLOWED_DROP = re.compile(
    r"\balter\s+column\s+\w+\s+drop\s+not\s+null\b|\bdrop\s+constraint\s+(\w+)\s*,\s*add\s+constraint\s+\1\b",
    re.I,
)
# Bỏ một view để dựng lại trong cùng migration (đổi kiểu cột view đang đọc), nhận ở mọi gói vì view không giữ
# dữ liệu. Chỉ một view, không IF EXISTS, không CASCADE: câu phải kết thúc ngay sau tên, nên khi view khác còn
# đọc view này thì PostgreSQL từ chối thay vì bỏ theo.
ALLOWED_VIEW_DROP = re.compile(r"\bdrop\s+view\s+[a-z_][\w.]*\s*;", re.I)


def up_section(text: str) -> str:
    """Phần migrate:up, bỏ chú thích `--`; phần down bỏ bảng là việc của nó."""
    up = re.split(r"^--\s*migrate:down", text, flags=re.M)[0]
    return re.sub(r"--[^\n]*", "", up)


def split_top(body: str) -> list[str]:
    items, depth, start = [], 0, 0
    for index, char in enumerate(body):
        depth += char == "("
        depth -= char == ")"
        if char == "," and depth == 0:
            items.append(body[start:index])
            start = index + 1
    return items + [body[start:]]


def tables_of(up: str) -> dict[str, list[str]]:
    """Bảng tạo trong phần up: tên đầy đủ -> các mục giữa ngoặc (cột, ràng buộc)."""
    found = {}
    for match in re.finditer(r"create\s+table\s+(?:if\s+not\s+exists\s+)?([\w.]+)\s*\(", up, re.I):
        depth, end = 1, match.end()
        while depth and end < len(up):
            depth += {"(": 1, ")": -1}.get(up[end], 0)
            end += 1
        found[match.group(1).lower()] = split_top(up[match.end() : end - 1])
    return found


def foreign_keys(up: str) -> list[tuple[str, list[str], str, list[str]]]:
    """Khóa ngoại trong phần up: (bảng, cột của bảng, bảng đích, cột đích)."""
    keys = []
    columns = lambda text: [c.strip().lower() for c in text.split(",")]  # noqa: E731
    pieces = [(name, item) for name, items in tables_of(up).items() for item in items]
    pieces += re.findall(r"alter\s+table\s+(?:only\s+)?([\w.]+)\s+([^;]*)", up, re.I)
    for table, piece in pieces:
        if FK.search(piece):
            keys += [(table.lower(), columns(a), b.lower(), columns(c)) for a, b, c in FK.findall(piece)]
        elif match := INLINE_FK.search(piece):
            local, target, remote = match.groups()
            keys.append((table.lower(), [local.lower()], target.lower(), columns(remote or "")))
    return keys


def package_ups(package: str) -> list[tuple[str, str]]:
    """(đường dẫn, phần up) của từng migration của gói, theo thứ tự tên tệp."""
    with open(os.path.join(package, "app.yaml"), encoding="utf-8") as file:
        app = yaml.safe_load(file)
    ups = []
    for path in sorted(glob.glob(os.path.join(package, app["database"]["migrations"], "*.sql"))):
        with open(path, encoding="utf-8") as file:
            ups.append((path, up_section(file.read())))
    return ups


def fk_problems(keys: list, schema: str, generated: bool) -> list[str]:
    problems = []
    for _table, local, target, remote in keys:
        where = f"khóa ngoại ({', '.join(local)}) tới {target}"
        # Cột trỏ tới core.tenants là mã một tenant, không phải dòng của tenant khác; gói sinh chỉ có
        # tenant_id.
        if target == "core.tenants" and (local == ["tenant_id"] or not generated):
            continue
        if generated and not target.startswith(schema + "."):
            problems.append(f"{where}: gói sinh chỉ được trỏ tới core.tenants và bảng của chính gói")
        if (
            "tenant_id" not in local
            or "tenant_id" not in remote
            or local.index("tenant_id") != remote.index("tenant_id")
        ):
            problems.append(f"{where}: thiếu tenant_id ở cả hai phía, dòng có thể trỏ sang tenant khác")
    return problems


def sql_problems(package: str, schema: str, generated: bool) -> list[str]:
    problems, tables, audited = [], {}, set()
    for path, up in package_ups(package):
        # Gói viết tay không có bản chụp để đối chiếu câu thay ràng buộc, nên chỉ nhận câu bỏ view.
        up_checked = ALLOWED_VIEW_DROP.sub(" ", up)
        if match := FORBIDDEN.search(ALLOWED_DROP.sub(" ", up_checked) if generated else up_checked):
            problems.append(
                f"{path}: phần up có '{match.group(0)}'; quyền và xóa không đi qua migration của gói"
            )
        problems += [f"{path}: {p}" for p in fk_problems(foreign_keys(up), schema, generated)]
        for name, items in tables_of(up).items():
            tables[name] = path
            text = " ".join(" ".join(i.split()) for i in items).lower()
            if generated and ("tenant_id text not null" not in text or "unique (tenant_id, id)" not in text):
                problems.append(f"{path}: bảng {name} cần tenant_id text NOT NULL và UNIQUE (tenant_id, id)")
        audited |= {a.lower() for a in re.findall(r"core\.audit_attach\(\s*'([\w.]+)'", up)}
    problems += [
        f"{path}: bảng {name} không gọi core.audit_attach"
        for name, path in tables.items()
        if name not in audited
    ]
    return problems
