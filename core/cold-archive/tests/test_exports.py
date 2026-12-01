# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử xuất và kiểm tệp của dữ liệu nghiệp vụ đã đóng và số đo (ADR 0087) trên tệp Parquet cục bộ, không
# cần PostgreSQL, Scorpio hay SeaweedFS: băm tính lại từ tệp, tệp bị sửa thì bị bắt, lần đo được lọc đúng
# khoảng, giờ chạy theo lịch, tên trong khai báo không lọt vào câu SQL.

from datetime import UTC, datetime

import duckdb
import pytest

from app import closed, manifest, readings
from app.run import next_slot

AT = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)


def write(duck: duckdb.DuckDBPyConnection, path: str, rows: list[tuple]) -> None:
    readings.load(duck, "t", rows)
    duck.execute(f"COPY t TO '{path}' (FORMAT parquet)")


def entity(*values: tuple[str, int]) -> dict:
    return {
        "id": "urn:ngsi-ld:Device:a",
        "type": "Device",
        "humidity": [{"type": "Property", "value": v, "observedAt": at} for at, v in values],
    }


def test_export_reads_back_and_digest_ignores_order(tmp_path):
    duck = duckdb.connect()
    rows = readings.rows_of(
        "xa-a", entity(("2026-11-20T09:00:00Z", 70), ("2026-11-20T09:30:00Z", 71)), None, AT
    )
    path = str(tmp_path / "a.parquet")
    write(duck, path, rows)
    file_sha, digest = manifest.check(duck, path, [row[-1] for row in reversed(rows)])
    assert len(file_sha) == 32
    assert digest == manifest.rows_digest([row[-1] for row in rows])
    assert manifest.read_back(duck, path)[0] == file_sha


def test_tampered_row_is_caught(tmp_path):
    duck = duckdb.connect()
    rows = readings.rows_of("xa-a", entity(("2026-11-20T09:00:00Z", 70)), None, AT)
    forged = [rows[0][:6] + (rows[0][6].replace("70", "99"),) + rows[0][7:]]
    path = str(tmp_path / "b.parquet")
    write(duck, path, forged)
    with pytest.raises(manifest.Mismatch):
        manifest.read_back(duck, path)


def test_missing_row_is_caught(tmp_path):
    duck = duckdb.connect()
    rows = readings.rows_of(
        "xa-a", entity(("2026-11-20T09:00:00Z", 70), ("2026-11-20T09:10:00Z", 72)), None, AT
    )
    path = str(tmp_path / "c.parquet")
    write(duck, path, rows[:1])
    with pytest.raises(manifest.Mismatch):
        manifest.check(duck, path, [row[-1] for row in rows])


def test_readings_window_is_half_open():
    lower = datetime(2026, 11, 20, 9, 0, tzinfo=UTC)
    found = readings.rows_of(
        "xa-a",
        entity(("2026-11-20T08:59:59Z", 1), ("2026-11-20T09:00:00Z", 2), ("2026-11-20T10:00:00Z", 3)),
        lower,
        AT,
    )
    assert [row[5] for row in found] == ["2"]


def test_single_instance_object_is_a_reading():
    one = {
        "id": "e",
        "type": "Device",
        "energy": {"type": "Property", "value": 5, "observedAt": "2026-11-20T08:00:00Z"},
    }
    assert len(readings.rows_of("dmt", one, None, AT)) == 1


def test_window_params_widen_lower_bound():
    assert readings.window(None, AT) == {"timerel": "before", "timeAt": "2026-11-20T10:00:00Z"}
    assert readings.window(AT, AT)["timeAt"] == "2026-11-20T09:59:59Z"


def test_micros_keeps_fraction():
    assert readings.micros("1970-01-01T00:00:01.5Z") == 1_500_000


def test_next_slot_is_utc_and_after_now():
    assert next_slot(AT, "19:00") == datetime(2026, 11, 20, 19, 0, tzinfo=UTC)
    assert next_slot(AT, "10:00") == datetime(2026, 11, 21, 10, 0, tzinfo=UTC)
    with pytest.raises(SystemExit):
        next_slot(AT, "25:00")


def test_source_rejects_names_that_are_not_identifiers():
    with pytest.raises(ValueError):
        closed.Source("tasks", "app_tasks", "x; DROP TABLE y", "id", "updated_at", 365, False)
    sql = closed.rows_sql(
        closed.Source("tasks", "app_tasks", "closed_tasks", "id", "updated_at", 1, False), AT
    )
    assert '"app_tasks"."closed_tasks"' in sql
    assert "2026-11-20T10:00:00+00:00" in sql


def test_object_key_matches_pattern():
    assert manifest.OBJECT_KEY.fullmatch(manifest.object_key("closed/tasks/closed_tasks", AT))
    assert manifest.OBJECT_KEY.fullmatch(manifest.object_key("readings/xa-a", AT))
    assert not manifest.OBJECT_KEY.fullmatch("closed/../x/20261120T100000Z-0000000a.parquet")


def test_keys_csv_quotes_commas():
    assert closed.as_csv([("xa-a", 'k,"1"', "ab")]).getvalue() == '"xa-a","k,""1""","ab"\n'


class FakePg:
    """pg8000 giả: trả các dòng như rows_sql trả từ PostgreSQL."""

    def __init__(self, rows):
        self.rows = rows

    def run(self, sql, **params):
        return self.rows


def closed_row(key: str, note: str) -> tuple:
    row_json = f'{{"id": "{key}", "note": "{note}"}}'
    return (
        "cold-smoke",
        "closed_rows",
        "xa-a",
        key,
        1_700_000_000_000_000,
        row_json,
        manifest.row_hash(row_json),
    )


def test_second_pass_after_table_recreated_reads_old_file_and_new_rows(tmp_path):
    # Lần xuất thứ hai của một nguồn đã có tệp trong kho lạnh, sau khi bảng được dựng lại với khóa mới:
    # chỉ dòng mới vào batch, dòng trùng nội dung với tệp cũ thì không, và kiểu cột của tệp cũ khớp bảng tạm.
    duck = duckdb.connect()
    old = [closed_row("a-1", "x"), closed_row("a-2", "y")]
    closed.load_hot(FakePg(old), duck, "hot", "")
    path = str(tmp_path / "old.parquet")
    duck.execute(f"COPY hot TO '{path}' (FORMAT parquet)")
    fresh = [closed_row("b-1", "x"), closed_row("b-2", "y"), closed_row("b-3", "z"), old[0]]
    closed.load_hot(FakePg(fresh), duck, "hot", "")
    assert closed.pending(duck, [path]) == 3
    assert {k for (k,) in duck.execute("SELECT key FROM batch").fetchall()} == {"b-1", "b-2", "b-3"}
    assert duck.execute("SELECT typeof(closed_at_us) FROM batch LIMIT 1").fetchone()[0] == "BIGINT"


def test_first_pass_without_files_takes_every_hot_row():
    duck = duckdb.connect()
    closed.load_hot(FakePg([closed_row("a-1", "x")]), duck, "hot", "")
    assert closed.pending(duck, []) == 1
