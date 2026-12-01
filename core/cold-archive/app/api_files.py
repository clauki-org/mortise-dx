# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đọc tệp Parquet của kho dữ liệu bằng DuckDB cho lake-api (ADR 0095). Chỉ đọc tệp mà danh mục (api_db.py) chỉ
# ra, không đọc cả thư mục; khóa tệp được kiểm dạng trước khi ghép vào câu lệnh. Tệp dữ liệu đã đóng chứa dòng
# của mọi tenant, nên mọi câu đọc dòng đều lọc theo tenant của người gọi, truyền bằng tham số.
#
# `root` là `s3://<bucket>` khi chạy, thư mục cục bộ khi kiểm thử.

import re
from datetime import UTC, date, datetime, timedelta

import duckdb

from . import manifest
from .api_policy import MAX_ROWS, Denied

LAKE_KEY = re.compile(r"lake/[a-z_]+/[a-z0-9-]+/\d{8}T\d{6}Z-[0-9a-f]{8}\.parquet")
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
# Cột của dòng gốc theo nguồn, cùng dạng tệp do readings.py và closed.py ghi.
RAW = {
    "readings": "entity_id || ' ' || attribute AS key, observed_at_us AS at_us",
    "closed": "key, closed_at_us AS at_us",
}


def plain(value):
    return value.isoformat() if isinstance(value, date) else value


class Lake:
    def __init__(self, duck: duckdb.DuckDBPyConnection, root: str):
        self.duck = duck
        self.root = root

    def path(self, key: str) -> str:
        if not (LAKE_KEY.fullmatch(key) or manifest.OBJECT_KEY.fullmatch(key)):
            raise Denied(503, "Danh mục kho dữ liệu có khóa tệp không đúng dạng; báo người vận hành.")
        return f"{self.root}/{key}"

    def listed(self, keys: list[str]) -> str:
        return ", ".join(f"'{self.path(key)}'" for key in keys)

    def run(self, sql: str, params: list) -> tuple[list[str], list[tuple]]:
        # Mỗi yêu cầu một cursor: kết nối DuckDB dùng chung giữa các luồng của uvicorn, cursor thì không.
        cursor = self.duck.cursor()
        try:
            cursor.execute(sql, params)
            return [d[0] for d in cursor.description], cursor.fetchall()
        except duckdb.Error as error:
            raise Denied(
                503, f"Không đọc được tệp kho dữ liệu ({str(error)[:200]}); báo người vận hành."
            ) from error
        finally:
            cursor.close()

    def aggregate_rows(
        self, column: str, keys: list[str], tenants: list[str], start: date, end: date
    ) -> tuple[list[dict], bool]:
        """Dòng tổng hợp trong [start, end], chỉ của các tenant được đọc; trả (dòng, bị cắt)."""
        if not keys:
            return [], False
        names, rows = self.run(
            f"SELECT * FROM read_parquet([{self.listed(keys)}], union_by_name = true) "
            f"WHERE list_contains(?, tenant_id) AND {column} BETWEEN ? AND ? "
            f"ORDER BY tenant_id, {column} LIMIT {MAX_ROWS + 1}",
            [tenants, start, end],
        )
        found = [{name: plain(value) for name, value in zip(names, row, strict=True)} for row in rows]
        return found[:MAX_ROWS], len(found) > MAX_ROWS

    def archive_rows(
        self, kind: str, keys: list[str], tenant: str, page: int, size: int
    ) -> tuple[list[dict], bool]:
        """Một trang dòng gốc của tenant, mới nhất trước, kèm kết quả tính lại băm; (dòng, còn trang sau)."""
        if not keys:
            return [], False
        _, rows = self.run(
            f"SELECT {RAW[kind]}, row_json, row_hash, sha256(row_json) = row_hash, filename "
            f"FROM read_parquet([{self.listed(keys)}], filename = true) WHERE tenant_id = ? "
            f"ORDER BY at_us DESC, key LIMIT {int(size) + 1} OFFSET {int((page - 1) * size)}",
            [tenant],
        )
        found = [
            {
                "key": key,
                "at": (EPOCH + timedelta(microseconds=at_us)).isoformat(),
                "row": row_json,
                "row_hash": row_hash,
                "row_ok": bool(ok),
                "file": filename.removeprefix(f"{self.root}/"),
            }
            for key, at_us, row_json, row_hash, ok, filename in rows
        ]
        return found[:size], len(found) > size

    def has_rows(self, key: str, tenant: str) -> bool:
        _, rows = self.run(
            "SELECT count(*) FROM read_parquet(?) WHERE tenant_id = ?", [self.path(key), tenant]
        )
        return rows[0][0] > 0

    def verify(self, export: dict) -> str | None:
        """Đọc lại tệp đã xuất như make cold-verify; None nếu khớp, không thì lý do."""
        try:
            file_sha, hashes = manifest.read_back(self.duck.cursor(), self.path(export["object_key"]))
        except manifest.Mismatch:
            return "Có dòng trong tệp tính lại băm không khớp: dòng đã bị sửa sau khi lưu trữ."
        except duckdb.Error:
            return "Không đọc được tệp trong kho lạnh: tệp đã mất hay hỏng."
        if file_sha != bytes(export["file_sha256"]):
            return "SHA-256 của tệp khác bản ghi lúc lưu trữ: tệp đã bị thay."
        if len(hashes) != export["rows"] or manifest.rows_digest(hashes) != bytes(export["rows_sha256"]):
            return "Số dòng hay băm danh sách dòng khác bản ghi lúc lưu trữ: có dòng bị thêm hay xóa."
        return None
