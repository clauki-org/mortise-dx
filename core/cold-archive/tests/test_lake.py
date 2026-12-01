# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử bảng tổng hợp của kho dữ liệu (ADR 0095) trên DuckDB trong bộ nhớ và tệp Parquet cục bộ: gộp đúng
# theo ngày giờ địa phương, bỏ giá trị không phải số, nhật ký nóng cộng với tệp đã lưu trữ, không lọt cột
# người làm.

from datetime import UTC, date, datetime

import duckdb

from app import lake

US = 1_000_000


def readings_view(duck: duckdb.DuckDBPyConnection, rows: list[tuple]) -> None:
    duck.execute(
        "CREATE TABLE r (tenant_id VARCHAR, entity_id VARCHAR, entity_type VARCHAR, attribute VARCHAR, "
        "observed_at_us BIGINT, value_json VARCHAR)"
    )
    duck.executemany("INSERT INTO r VALUES (?, ?, 'Device', ?, ?, ?)", rows)
    duck.execute(
        "CREATE VIEW readings_all AS SELECT tenant_id, entity_id, entity_type, attribute, "
        "make_timestamp(observed_at_us) AS observed_at, value_json::JSON AS value FROM r"
    )


def at(day: str, hour: int) -> int:
    moment = datetime.fromisoformat(day).replace(hour=hour, tzinfo=UTC)
    return int(moment.timestamp()) * US


def test_readings_daily_groups_by_local_day_and_skips_text():
    duck = duckdb.connect()
    readings_view(
        duck,
        [
            # 18 giờ và 23 giờ UTC ngày 19 là 1 giờ và 6 giờ sáng ngày 20 giờ Việt Nam.
            ("xa-a", "urn:d1", "humidity", at("2026-11-19", 18), "70"),
            ("xa-a", "urn:d1", "humidity", at("2026-11-19", 23), "80"),
            ("xa-a", "urn:d1", "humidity", at("2026-11-20", 1), "90"),
            ("xa-a", "urn:d1", "status", at("2026-11-20", 1), '"ok"'),
            ("xa-b", "urn:d2", "humidity", at("2026-11-20", 1), "50"),
        ],
    )
    rows = duck.execute(
        f"SELECT tenant_id, day, attribute, n, min, avg, max FROM ({lake.readings_sql(7)}) "
        "ORDER BY tenant_id, day"
    ).fetchall()
    assert rows == [
        ("xa-a", date(2026, 11, 20), "humidity", 3, 70.0, 80.0, 90.0),
        ("xa-b", date(2026, 11, 20), "humidity", 1, 50.0, 50.0, 50.0),
    ]


def test_local_offset_moves_late_evening_utc_to_next_day():
    duck = duckdb.connect()
    readings_view(
        duck,
        [
            ("xa-a", "urn:d1", "humidity", at("2026-11-19", 16), "70"),
            ("xa-a", "urn:d1", "humidity", at("2026-11-19", 18), "80"),
        ],
    )
    utc = duck.execute(f"SELECT day, n FROM ({lake.readings_sql(0)})").fetchall()
    local = duck.execute(f"SELECT day, n FROM ({lake.readings_sql(7)}) ORDER BY day").fetchall()
    assert utc == [(date(2026, 11, 19), 2)]
    assert local == [(date(2026, 11, 19), 1), (date(2026, 11, 20), 1)]


def test_closed_monthly_counts_each_record_once_per_month():
    duck = duckdb.connect()
    duck.execute(
        "CREATE VIEW closed_all AS SELECT * FROM (VALUES "
        "('tasks', 'closed_tasks', 'xa-a', 'k1', TIMESTAMP '2025-01-05 10:00:00'), "
        "('tasks', 'closed_tasks', 'xa-a', 'k2', TIMESTAMP '2025-01-31 20:00:00'), "
        "('tasks', 'closed_tasks', 'xa-b', 'k3', TIMESTAMP '2025-01-06 10:00:00')) "
        "t(app, relation, tenant_id, key, closed_at)"
    )
    rows = duck.execute(f"SELECT * FROM ({lake.closed_sql(7)}) ORDER BY tenant_id, month").fetchall()
    # k2 đóng lúc 20 giờ UTC ngày 31/1, tức 3 giờ sáng ngày 1/2 giờ Việt Nam.
    assert rows == [
        ("xa-a", date(2025, 1, 1), "tasks", "closed_tasks", 1),
        ("xa-a", date(2025, 2, 1), "tasks", "closed_tasks", 1),
        ("xa-b", date(2025, 1, 1), "tasks", "closed_tasks", 1),
    ]


def test_audit_daily_adds_hot_counts_to_archived_files(tmp_path):
    duck = duckdb.connect()
    segment = str(tmp_path / "s.parquet")
    duck.execute(
        f"COPY (SELECT * FROM (VALUES (1, {at('2026-11-20', 2)}, 'xa-a', 'app_x.t', 'INSERT', 'u1'), "
        f"(2, {at('2026-11-20', 3)}, 'xa-a', 'app_x.t', 'INSERT', 'u2'), "
        f"(3, {at('2026-11-20', 3)}, NULL, 'core.tenants', 'UPDATE', 'u3')) "
        f"t(id, at_us, tenant_id, table_name, op, actor)) TO '{segment}' (FORMAT parquet)"
    )
    duck.execute(
        "CREATE TABLE audit_hot AS SELECT * FROM "
        "(VALUES ('xa-a', DATE '2026-11-20', 'app_x.t', 'INSERT', 3::BIGINT)) "
        "t(tenant_id, day, table_name, op, n)"
    )
    rows = duck.execute(f"SELECT * FROM ({lake.audit_sql([segment], 7)})").fetchall()
    # Dòng không có tenant (bảng của lõi) không thuộc đơn vị nào; cột người làm không có trong bảng tổng hợp.
    assert rows == [("xa-a", date(2026, 11, 20), "app_x.t", "INSERT", 5)]
    names = [d[0] for d in duck.execute(f"SELECT * FROM ({lake.audit_sql([segment], 7)})").description]
    assert "actor" not in names


def test_digest_changes_only_with_content():
    rows = [("xa-a", date(2026, 11, 20), "app_x.t", "INSERT", 5)]
    assert lake.rows_digest(rows) == lake.rows_digest(list(rows))
    assert lake.rows_digest(rows) != lake.rows_digest([(*rows[0][:4], 6)])
