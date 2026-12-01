# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bảng ảo gộp kho lạnh và dữ liệu nóng cho hai nguồn của ADR 0087, cùng cách với audit_all (query.py):
#   closed_all    mọi bản ghi đã đóng của các nguồn trong core.cold_sources: dòng còn trong CSDL
#                 (`live`) cộng dòng chỉ còn trong kho lạnh (`cold`, bản xuất mới nhất của mỗi khóa); `row`
#                 là bản JSON của dòng.
#   readings_all  số đo thiết bị: tệp kho lạnh tới mốc đã xuất của từng tenant (`cold`) cộng số đo sau mốc
#                 đọc từ Scorpio lúc truy vấn (`live`). Số đo không bị xóa khỏi Scorpio, nên lấy sau mốc là
#                 đủ, không trùng.
# Chỉ đọc tệp đã ghi nhận trong core.cold_exports, như audit_all chỉ đọc đoạn đã ghi nhận.

from datetime import UTC, datetime, timedelta

import duckdb
import pg8000.native

from . import closed, manifest, readings


def _files(pg: pg8000.native.Connection, bucket: str, kind: str) -> list[str]:
    keys = [
        k for (k,) in pg.run("SELECT object_key FROM core.cold_exports WHERE kind = :k ORDER BY id", k=kind)
    ]
    if any(not manifest.OBJECT_KEY.fullmatch(key) for key in keys):
        raise SystemExit("core.cold_exports có khóa tệp không đúng dạng; không truy vấn.")
    return [f"'s3://{bucket}/{key}'" for key in keys]


def define_closed(pg: pg8000.native.Connection, duck: duckdb.DuckDBPyConnection, bucket: str) -> None:
    columns = "app, relation, tenant_id, key, closed_at_us, row_json"
    queries = [closed.rows_sql(source, None).replace("'", "''") for source in closed.sources(pg)]
    parts = [f"SELECT {columns} FROM postgres_query('pg', '{query}')" for query in queries]
    if parts:
        duck.execute(f"CREATE TEMP TABLE closed_live AS {' UNION ALL '.join(parts)}")
    else:
        duck.execute(
            "CREATE TEMP TABLE closed_live (app VARCHAR, relation VARCHAR, tenant_id VARCHAR, key VARCHAR, "
            "closed_at_us BIGINT, row_json VARCHAR)"
        )
    files = _files(pg, bucket, "closed")
    cold = "SELECT * FROM closed_live WHERE false"
    if files:
        # Dòng sửa sau khi xuất thì có nhiều bản trong kho lạnh; tên tệp bắt đầu bằng thời điểm xuất nên lớn
        # nhất là bản mới nhất.
        cold = (
            f"SELECT {columns} FROM read_parquet([{', '.join(files)}], filename = true) "
            "QUALIFY row_number() OVER (PARTITION BY app, relation, tenant_id, key "
            "ORDER BY filename DESC) = 1"
        )
    duck.execute(
        "CREATE VIEW closed_all AS "
        "SELECT app, relation, tenant_id, key, make_timestamp(closed_at_us) AS closed_at, "
        "row_json::JSON AS row, 'live' AS source FROM closed_live UNION ALL "
        "SELECT app, relation, tenant_id, key, make_timestamp(closed_at_us), row_json::JSON, 'cold' "
        f"FROM ({cold}) c WHERE NOT EXISTS (SELECT 1 FROM closed_live l WHERE l.app = c.app "
        "AND l.relation = c.relation AND l.tenant_id = c.tenant_id AND l.key = c.key)"
    )


def define_readings(pg: pg8000.native.Connection, duck: duckdb.DuckDBPyConnection, settings) -> None:
    live: list[tuple] = []
    # Lấy tới một ngày sau lúc này: thiết bị có đồng hồ chạy nhanh vẫn có lần đo trong bảng.
    upper = datetime.now(UTC) + timedelta(days=1)
    for (tenant,) in pg.run("SELECT id FROM core.tenants ORDER BY id"):
        try:
            live += readings.fetch(settings.scorpio_url, tenant, readings.watermark(pg, tenant), upper)
        except readings.ScorpioError as error:
            raise SystemExit(f"Không đọc được số đo của {tenant} từ Scorpio: {error}") from error
    readings.load(duck, "readings_live", live)
    files = _files(pg, settings.bucket, "readings")
    columns = "tenant_id, entity_id, entity_type, attribute, observed_at_us, value_json"
    cold = f"SELECT {columns}, 'cold' AS source FROM read_parquet([{', '.join(files)}])" if files else None
    union = f"SELECT {columns}, 'live' AS source FROM readings_live" + (f" UNION ALL {cold}" if cold else "")
    duck.execute(
        "CREATE VIEW readings_all AS SELECT tenant_id, entity_id, entity_type, attribute, "
        f"make_timestamp(observed_at_us) AS observed_at, value_json::JSON AS value, source FROM ({union})"
    )


def define(pg, duck, settings, sql: str) -> None:
    """Chỉ dựng bảng ảo câu truy vấn nhắc tới: readings_all phải hỏi Scorpio mọi tenant."""
    if "closed_all" in sql:
        define_closed(pg, duck, settings.bucket)
    if "readings_all" in sql:
        define_readings(pg, duck, settings)
