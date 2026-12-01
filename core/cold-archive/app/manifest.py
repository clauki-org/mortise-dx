# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Băm và kiểm tệp kho lạnh của dữ liệu nghiệp vụ đã đóng và số đo thiết bị (ADR 0087). Mỗi dòng trong tệp có
# `row_json` (bản JSON chuẩn của dòng) và `row_hash` (SHA-256 hex của row_json). core.cold_exports giữ SHA-256
# của tệp và SHA-256 của danh sách băm từng dòng; đọc lại tệp, tính lại hai thứ đó và băm từng dòng là kiểm
# được tệp mà không cần dòng gốc, như make cold-verify làm với nhật ký (ADR 0014).

import hashlib
import re
import secrets
from datetime import datetime

import duckdb

# Dạng khóa tệp do object_key sinh ra; query.py và verify.py kiểm lại trước khi ghép vào câu lệnh DuckDB.
OBJECT_KEY = re.compile(
    r"(closed/[a-z0-9-]+/[a-z_][a-z0-9_]*|readings/[a-z0-9-]+)/\d{8}T\d{6}Z-[0-9a-f]{8}\.parquet"
)


def object_key(prefix: str, now: datetime) -> str:
    """Khóa tệp mới; phần ngẫu nhiên để hai lần chạy trong cùng một giây không ghi đè tệp của nhau."""
    return f"{prefix}/{now:%Y%m%dT%H%M%SZ}-{secrets.token_hex(4)}.parquet"


class Mismatch(RuntimeError):
    """Tệp vừa ghi hay đọc lại không khớp; lần xuất không được ghi nhận."""


def row_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def rows_digest(hashes: list[str]) -> bytes:
    """Băm của cả tệp theo nội dung: không phụ thuộc thứ tự dòng hay cách Parquet nén."""
    return hashlib.sha256("\n".join(sorted(hashes)).encode("ascii")).digest()


def read_back(duck: duckdb.DuckDBPyConnection, path: str) -> tuple[bytes, list[str]]:
    """(SHA-256 của tệp, băm từng dòng). Dòng có băm khác băm tính lại từ row_json thì Mismatch."""
    file_sha = bytes.fromhex(duck.execute("SELECT sha256(content) FROM read_blob(?)", [path]).fetchone()[0])
    rows = duck.execute(
        "SELECT row_hash, sha256(row_json) = row_hash FROM read_parquet(?)", [path]
    ).fetchall()
    broken = sum(1 for _, ok in rows if not ok)
    if broken:
        raise Mismatch(f"{broken} dòng trong {path} tính lại băm không khớp")
    return file_sha, [found for found, _ in rows]


def check(duck: duckdb.DuckDBPyConnection, path: str, expected: list[str]) -> tuple[bytes, bytes]:
    """Đọc lại tệp vừa ghi; trả (SHA-256 tệp, băm danh sách dòng) khi tệp chứa đúng các dòng định ghi."""
    file_sha, found = read_back(duck, path)
    if sorted(found) != sorted(expected):
        raise Mismatch(f"tệp {path} có {len(found)} dòng, định ghi {len(expected)} dòng, hay nội dung khác")
    return file_sha, rows_digest(found)
