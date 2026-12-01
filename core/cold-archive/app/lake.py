# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bảng tổng hợp của kho dữ liệu (ADR 0095), dựng sau mỗi lần chạy kho lạnh từ dữ liệu lạnh và nóng. Danh sách
# cố định, mỗi bảng chỉ có số đếm và số đo đã gộp, không có người làm hay giá trị của dòng:
#   readings_daily  số đo thiết bị theo ngày: số lần đo, nhỏ nhất, trung bình, lớn nhất (chỉ giá trị là số)
#   closed_monthly  số bản ghi đã đóng theo tháng của từng nguồn khai trong app.yaml (ADR 0087)
#   audit_daily     số dòng nhật ký thay đổi theo ngày, bảng và thao tác
# Mỗi bảng mỗi tenant một tệp Parquet `lake/<bảng>/<tenant>/<thời điểm>.parquet`, ghi vào core.lake_files kèm
# SHA-256; lake-api đọc tệp mới nhất. Nội dung không đổi so với tệp mới nhất thì không ghi tệp mới.

import hashlib
import json
import re
from datetime import datetime

import duckdb
import pg8000.native

from . import columns, manifest, query_more

AGGREGATES = ("readings_daily", "closed_monthly", "audit_daily")
TENANT = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# Cột sắp xếp của từng bảng: thứ tự dòng cố định thì băm nội dung so được giữa hai lần dựng.
ORDER = {
    "readings_daily": "day, entity_id, attribute",
    "closed_monthly": "month, app, relation",
    "audit_daily": "day, table_name, op",
}


class LakeError(RuntimeError):
    """Một bảng tổng hợp không dựng được lần này; bảng khác vẫn dựng."""


def shifted(column: str, hours: int) -> str:
    # Ngày theo giờ địa phương của bản cài (COLD_LAKE_UTC_OFFSET): tính theo UTC thì số đo lúc 6 giờ sáng giờ
    # Việt Nam rơi vào ngày hôm trước.
    return f"({column} + INTERVAL ({int(hours)}) HOUR)"


def readings_sql(hours: int) -> str:
    """Trên bảng ảo readings_all (query_more); giá trị không đọc được thành số thì bỏ."""
    return (
        f"SELECT tenant_id, CAST({shifted('observed_at', hours)} AS DATE) AS day, entity_id, entity_type, "
        "attribute, count(*)::BIGINT AS n, min(v) AS min, avg(v) AS avg, max(v) AS max FROM "
        "(SELECT *, TRY_CAST(CAST(value AS VARCHAR) AS DOUBLE) AS v FROM readings_all) "
        "WHERE v IS NOT NULL AND tenant_id IS NOT NULL GROUP BY ALL"
    )


def closed_sql(hours: int) -> str:
    """Trên bảng ảo closed_all (query_more): mỗi bản ghi một lần, dù còn nóng hay chỉ còn trong kho lạnh."""
    return (
        f"SELECT tenant_id, CAST(date_trunc('month', {shifted('closed_at', hours)}) AS DATE) AS month, app, "
        "relation, count(*)::BIGINT AS n FROM closed_all WHERE tenant_id IS NOT NULL GROUP BY ALL"
    )


AUDIT_HOT = (
    "SELECT tenant_id, ((at AT TIME ZONE 'UTC') + :h * interval '1 hour')::date, table_name, op, count(*) "
    "FROM core.audit_log WHERE id > :after AND tenant_id IS NOT NULL GROUP BY 1, 2, 3, 4"
)


def audit_sql(files: list[str], hours: int) -> str:
    """Gộp bảng tạm audit_hot (đếm sẵn trong PostgreSQL) với đếm trên tệp của các đoạn đã lưu trữ."""
    parts = ["SELECT tenant_id, day, table_name, op, n FROM audit_hot"]
    if files:
        listed = ", ".join(f"'{path}'" for path in files)
        parts.append(
            f"SELECT tenant_id, CAST({shifted('make_timestamp(at_us)', hours)} AS DATE), table_name, op, "
            f"count(*) FROM read_parquet([{listed}]) WHERE tenant_id IS NOT NULL GROUP BY ALL"
        )
    union = " UNION ALL ".join(parts)
    return f"SELECT tenant_id, day, table_name, op, sum(n)::BIGINT AS n FROM ({union}) GROUP BY ALL"


def stage_audit(
    pg: pg8000.native.Connection, duck: duckdb.DuckDBPyConnection, bucket: str, hours: int
) -> None:
    # Danh sách đoạn và dòng nóng đọc trong cùng một ảnh chụp: make archive chạy chen giữa thì dòng vừa chuyển
    # sang kho lạnh không bị đếm hai lần hay mất. Đếm nóng trong PostgreSQL, không qua postgres_query của
    # DuckDB (ADR 0087).
    pg.run("START TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
    try:
        segments = pg.run("SELECT object_key, last_id FROM core.audit_segments ORDER BY last_id")
        after = segments[-1][1] if segments else 0
        hot = pg.run(AUDIT_HOT, h=hours, after=after)
    finally:
        pg.run("COMMIT")
    if any(not columns.OBJECT_KEY.fullmatch(key) for key, _ in segments):
        raise LakeError("core.audit_segments có khóa tệp không đúng dạng")
    duck.execute(
        "CREATE OR REPLACE TEMP TABLE audit_hot (tenant_id VARCHAR, day DATE, table_name VARCHAR, "
        "op VARCHAR, n BIGINT)"
    )
    if hot:
        duck.executemany("INSERT INTO audit_hot VALUES (?, ?, ?, ?, ?)", hot)
    files = [f"s3://{bucket}/{key}" for key, _ in segments]
    duck.execute(f"CREATE OR REPLACE TEMP TABLE lake_audit_daily AS {audit_sql(files, hours)}")


def stage(pg, duck: duckdb.DuckDBPyConnection, settings, name: str) -> None:
    """Dựng bảng tạm lake_<tên> với dòng của mọi tenant."""
    hours = settings.lake_utc_offset
    try:
        if name == "readings_daily":
            query_more.define_readings(pg, duck, settings)
            duck.execute(f"CREATE OR REPLACE TEMP TABLE lake_readings_daily AS {readings_sql(hours)}")
        elif name == "closed_monthly":
            query_more.define_closed(pg, duck, settings.bucket)
            duck.execute(f"CREATE OR REPLACE TEMP TABLE lake_closed_monthly AS {closed_sql(hours)}")
        else:
            stage_audit(pg, duck, settings.bucket, hours)
    except SystemExit as error:
        # query_more báo lỗi bằng SystemExit cho make cold-query; ở đây chỉ bảng này hỏng.
        raise LakeError(str(error)) from error


def rows_digest(rows: list[tuple]) -> bytes:
    return hashlib.sha256(json.dumps(rows, default=str, separators=(",", ":")).encode()).digest()


def tenant_rows(duck: duckdb.DuckDBPyConnection, name: str, tenant: str) -> list[tuple]:
    return duck.execute(
        f"SELECT * FROM lake_{name} WHERE tenant_id = ? ORDER BY {ORDER[name]}", [tenant]
    ).fetchall()


def latest_digest(pg: pg8000.native.Connection, name: str, tenant: str) -> bytes | None:
    found = pg.run(
        "SELECT rows_sha256 FROM core.lake_files WHERE aggregate = :a AND tenant_id = :t "
        "ORDER BY id DESC LIMIT 1",
        a=name,
        t=tenant,
    )
    return bytes(found[0][0]) if found else None


def write(
    pg, duck: duckdb.DuckDBPyConnection, bucket: str, name: str, tenant: str, now: datetime
) -> int | None:
    """Ghi tệp của một tenant nếu nội dung đổi; trả số dòng đã ghi, None nếu giữ tệp cũ."""
    if not TENANT.fullmatch(tenant):
        raise LakeError(f"mã tenant không đúng dạng: {tenant!r}")
    rows = tenant_rows(duck, name, tenant)
    digest = rows_digest(rows)
    previous = latest_digest(pg, name, tenant)
    if digest == previous or (previous is None and not rows):
        return None
    key = manifest.object_key(f"lake/{name}/{tenant}", now)
    path = f"s3://{bucket}/{key}"
    duck.execute(
        f"COPY (SELECT * FROM lake_{name} WHERE tenant_id = '{tenant}' ORDER BY {ORDER[name]}) "
        f"TO '{path}' (FORMAT parquet)"
    )
    if duck.execute("SELECT count(*) FROM read_parquet(?)", [path]).fetchone()[0] != len(rows):
        raise LakeError(f"tệp {key} đọc lại không đủ {len(rows)} dòng")
    file_sha = bytes.fromhex(duck.execute("SELECT sha256(content) FROM read_blob(?)", [path]).fetchone()[0])
    pg.run(
        "INSERT INTO core.lake_files (aggregate, tenant_id, rows, object_key, file_sha256, rows_sha256) "
        "VALUES (:a, :t, :n, :k, :f, :d)",
        a=name,
        t=tenant,
        n=len(rows),
        k=key,
        f=file_sha,
        d=digest,
    )
    return len(rows)


def build(pg, duck: duckdb.DuckDBPyConnection, settings, name: str, now: datetime) -> dict:
    """Dựng một bảng tổng hợp cho mọi tenant; trả mục của báo cáo lần chạy."""
    stage(pg, duck, settings, name)
    written = 0
    for (tenant,) in pg.run("SELECT id FROM core.tenants ORDER BY id"):
        count = write(pg, duck, settings.bucket, name, tenant, now)
        written += count or 0
    # Tên nguồn không có "/": smoke đếm dòng xuất lại theo nguồn có "/" (dữ liệu đã đóng).
    return {"source": f"lake.{name}", "rows": written, "deleted": 0, "verified": True}
