# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Xuất dữ liệu nghiệp vụ đã đóng sang kho lạnh (ADR 0087). Gói khai trong app.yaml (`archive`) bảng hay view
# giữ bản ghi đã đóng, cột mốc đóng và số ngày; scripts/app-deploy.py ghi khai báo vào core.cold_sources. Mỗi
# dòng xuất thành bản JSON chuẩn của PostgreSQL (core.cold_row_json) cùng SHA-256 của nó, nên tệp đọc riêng
# vẫn kiểm được.
#
# Mặc định dòng ở lại CSDL nóng: lần sau chỉ xuất dòng chưa có trong kho lạnh với đúng băm đó (dòng sửa sau
# khi xuất thì xuất bản mới). Gói khai `delete_hot: true` thì, sau khi đọc lại tệp và kiểm băm, cùng một giao
# dịch ghi nhận tệp và xóa đúng những dòng còn nguyên băm như trong tệp; số dòng xóa khác số dòng trong tệp
# thì không ghi nhận, không xóa.

import io
import re
from dataclasses import dataclass
from datetime import datetime

import duckdb
import pg8000.native

from . import manifest
from .manifest import Mismatch

IDENT = re.compile(r"[a-z_][a-z0-9_]*")


@dataclass(frozen=True)
class Source:
    app: str
    db_schema: str
    relation: str
    key_column: str
    closed_at_column: str
    after_days: int
    delete_hot: bool

    def __post_init__(self):
        # Tên ghép vào câu SQL; CSDL đã kiểm bằng CHECK, kiểm lại ở đây để không phải tin bảng khai báo.
        for name in (self.db_schema, self.relation, self.key_column, self.closed_at_column):
            if not IDENT.fullmatch(name):
                raise ValueError(f"tên không hợp lệ trong core.cold_sources: {name!r}")

    @property
    def table(self) -> str:
        return f'"{self.db_schema}"."{self.relation}"'

    @property
    def label(self) -> str:
        return f"{self.app}/{self.relation}"


def sources(pg: pg8000.native.Connection) -> list[Source]:
    rows = pg.run(
        "SELECT app, db_schema, relation, key_column, closed_at_column, after_days, delete_hot "
        "FROM core.cold_sources ORDER BY app, relation"
    )
    return [Source(*row) for row in rows]


def row_hash_sql(alias: str) -> str:
    # core.cold_row_json cố định múi giờ và dạng số của phiên: băm của một dòng phải trùng giữa lúc xuất,
    # lúc xóa và các lần chạy sau, dù phiên đặt thiết lập khác.
    return f"encode(sha256(convert_to(core.cold_row_json({alias}), 'UTF8')), 'hex')"


def rows_sql(source: Source, before: datetime | None) -> str:
    """Câu PostgreSQL lấy dòng của nguồn, cùng dạng cột với tệp; before=None là mọi dòng (truy vấn gộp)."""
    where = f" WHERE s.\"{source.closed_at_column}\" < '{before.isoformat()}'::timestamptz" if before else ""
    return (
        f"SELECT '{source.app}' AS app, '{source.relation}' AS relation, s.tenant_id::text AS tenant_id, "
        f's."{source.key_column}"::text AS key, '
        f'(extract(epoch FROM s."{source.closed_at_column}") * 1000000)::bigint AS closed_at_us, '
        f"core.cold_row_json(s) AS row_json, {row_hash_sql('s')} AS row_hash FROM {source.table} s{where}"
    )


def exported_files(pg: pg8000.native.Connection, bucket: str, source: Source) -> list[str]:
    keys = [
        key
        for (key,) in pg.run(
            "SELECT object_key FROM core.cold_exports WHERE kind = 'closed' AND app = :a AND relation = :r "
            "ORDER BY id",
            a=source.app,
            r=source.relation,
        )
    ]
    if any(not manifest.OBJECT_KEY.fullmatch(key) for key in keys):
        raise Mismatch("core.cold_exports có khóa tệp không đúng dạng")
    return [f"s3://{bucket}/{key}" for key in keys]


# Dạng cột của tệp và của bảng tạm trong DuckDB, theo thứ tự cột của rows_sql.
COLUMNS = (
    "app VARCHAR, relation VARCHAR, tenant_id VARCHAR, key VARCHAR, closed_at_us BIGINT, row_json VARCHAR, "
    "row_hash VARCHAR"
)


def load_hot(pg: pg8000.native.Connection, duck: duckdb.DuckDBPyConnection, table: str, sql: str) -> None:
    """Đọc dòng nóng bằng pg8000 rồi nạp vào bảng tạm có kiểu cột cố định.

    Không đọc qua postgres_query của DuckDB: khi câu DuckDB bên trên có điều kiện (NOT EXISTS với tệp
    đã xuất), cột bị đọc lệch ("expected 8 bytes for a value of type BIGINT, got 137" ở lần xuất thứ
    hai trên lõi thật); nghi do trình tối ưu đẩy việc chọn cột vào một câu SQL tùy ý.
    """
    duck.execute(f"CREATE OR REPLACE TEMP TABLE {table} ({COLUMNS})")
    rows = pg.run(sql)
    if rows:
        duck.executemany(f"INSERT INTO {table} VALUES (?, ?, ?, ?, ?, ?, ?)", rows)


def pending(duck: duckdb.DuckDBPyConnection, files: list[str]) -> int:
    """Bảng tạm `batch`: dòng của `hot` mà kho lạnh chưa có với đúng tenant, khóa và băm."""
    picked = "SELECT * FROM hot"
    if files:
        listed = ", ".join(f"'{path}'" for path in files)
        picked += (
            f" h WHERE NOT EXISTS (SELECT 1 FROM read_parquet([{listed}]) c "
            "WHERE c.tenant_id = h.tenant_id AND c.key = h.key AND c.row_hash = h.row_hash)"
        )
    duck.execute(f"CREATE OR REPLACE TEMP TABLE batch AS {picked}")
    return duck.execute("SELECT count(*) FROM batch").fetchone()[0]


def stage(pg, duck: duckdb.DuckDBPyConnection, source: Source, before: datetime, files: list[str]) -> int:
    """Nạp vào bảng tạm `batch` các dòng đóng trước mốc mà kho lạnh chưa có với đúng băm đó."""
    load_hot(pg, duck, "hot", rows_sql(source, before))
    return pending(duck, files)


def as_csv(rows: list[tuple]) -> io.StringIO:
    buffer = io.StringIO()
    for tenant, key, digest in rows:
        # Khóa và tenant là chữ tùy gói; ghi bằng csv để dấu phẩy hay ngoặc kép trong khóa không làm lệch cột.
        buffer.write(",".join('"' + str(value).replace('"', '""') + '"' for value in (tenant, key, digest)))
        buffer.write("\n")
    buffer.seek(0)
    return buffer


def commit(
    pg, source: Source, rows: list[tuple], key: str, before: datetime, sums: tuple[bytes, bytes]
) -> int:
    """Một giao dịch: đối chiếu tệp với CSDL nóng, xóa nếu gói cho phép, ghi nhận tệp. Trả số dòng đã xóa."""
    alias_hash = row_hash_sql("s")
    match = (
        f's.tenant_id::text = k.tenant_id AND s."{source.key_column}"::text = k.key '
        f"AND {alias_hash} = k.row_hash"
    )
    pg.run("START TRANSACTION")
    try:
        pg.run("CREATE TEMP TABLE cold_keys (tenant_id text, key text, row_hash text) ON COMMIT DROP")
        pg.run("COPY cold_keys FROM STDIN WITH (FORMAT csv)", stream=as_csv(rows))
        if source.delete_hot:
            deleted = pg.run(
                f"WITH d AS (DELETE FROM {source.table} s USING cold_keys k WHERE {match} "
                "RETURNING 1) SELECT count(*) FROM d"
            )[0][0]
        else:
            deleted = 0
            unchanged = pg.run(
                f"SELECT count(*) FROM cold_keys k WHERE EXISTS (SELECT 1 FROM {source.table} s "
                f"WHERE {match})"
            )[0][0]
            if unchanged != len(rows):
                raise Mismatch(
                    f"{len(rows) - unchanged} dòng đã đổi trong CSDL sau khi xuất; lần sau xuất lại"
                )
        if source.delete_hot and deleted != len(rows):
            raise Mismatch(f"xóa được {deleted} dòng, tệp có {len(rows)} dòng; không xóa dòng nào")
        pg.run(
            "INSERT INTO core.cold_exports (kind, app, relation, window_end, rows, deleted, object_key, "
            "file_sha256, rows_sha256) VALUES ('closed', :a, :r, :e, :n, :d, :k, :f, :s)",
            a=source.app,
            r=source.relation,
            e=before,
            n=len(rows),
            d=deleted,
            k=key,
            f=sums[0],
            s=sums[1],
        )
        pg.run("COMMIT")
    except Exception:
        pg.run("ROLLBACK")
        raise
    return deleted


def export(pg, duck, bucket: str, source: Source, before: datetime, now: datetime) -> dict:
    """Xuất một nguồn; trả mục của báo cáo lần chạy. Lỗi kiểm thì Mismatch, không ghi nhận gì."""
    count = stage(pg, duck, source, before, exported_files(pg, bucket, source))
    report = {"source": source.label, "rows": count, "deleted": 0, "verified": None}
    if not count:
        return report
    key = manifest.object_key(f"closed/{source.app}/{source.relation}", now)
    path = f"s3://{bucket}/{key}"
    duck.execute(f"COPY batch TO '{path}' (FORMAT parquet)")
    rows = duck.execute("SELECT tenant_id, key, row_hash FROM batch").fetchall()
    sums = manifest.check(duck, path, [digest for _, _, digest in rows])
    report["deleted"] = commit(pg, source, rows, key, before, sums)
    report["verified"] = True
    report["file"] = key
    return report
