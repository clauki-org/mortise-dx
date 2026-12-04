# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử lake-api (ADR 0095): tenant chỉ lấy từ token, rollup_reader chỉ đọc bảng tổng hợp của đơn vị con,
# dòng gốc chỉ quản trị đơn vị đọc và chỉ dòng của đơn vị mình, tệp bị sửa thì bị bắt. Tệp Parquet cục bộ thay
# cho SeaweedFS; danh mục trong PostgreSQL thay bằng bản giả.

from datetime import date
from pathlib import Path

import duckdb
import pytest
from fastapi.testclient import TestClient

from app import api, api_db, manifest
from app.api_auth import caller_from_claims, caller_from_token
from app.api_files import Lake
from app.api_policy import Caller, Denied, period, units

USER_A = Caller("u-a", "xa-a", frozenset({"user"}))
USER_B = Caller("u-b", "xa-b", frozenset({"user"}))
ADMIN_A = Caller("adm-a", "xa-a", frozenset({"user", "tenant_admin"}))
LEADER = Caller("lead", "tinh-mau", frozenset({"user", "rollup_reader"}))
CHILDREN = {"tinh-mau": ["xa-a", "xa-b"]}
client = TestClient(api.app)


def key(name: str, tenant: str, n: int) -> str:
    return f"lake/{name}/{tenant}/20261120T000000Z-{n:08x}.parquet"


def put(root: Path, object_key: str, sql: str) -> None:
    (root / object_key).parent.mkdir(parents=True, exist_ok=True)
    duckdb.sql(f"COPY ({sql}) TO '{root / object_key}' (FORMAT parquet)")


def daily(tenant: str, n: int) -> str:
    return (
        f"SELECT '{tenant}' AS tenant_id, DATE '2026-11-20' AS day, 'urn:d' AS entity_id, "
        "'Device' AS entity_type, "
        f"'humidity' AS attribute, {n}::BIGINT AS n, 1.0 AS min, 2.0 AS avg, 3.0 AS max"
    )


def closed_file(rows: list[tuple[str, str, str]]) -> str:
    values = ", ".join(
        f"('tasks', 'closed_tasks', '{t}', '{k}', 1000000, '{j}', '{manifest.row_hash(j)}')"
        for t, k, j in rows
    )
    return (
        f"SELECT * FROM (VALUES {values}) v(app, relation, tenant_id, key, closed_at_us, row_json, row_hash)"
    )


@pytest.fixture
def lake(tmp_path, monkeypatch) -> Lake:
    put(tmp_path, key("readings_daily", "xa-a", 1), daily("xa-a", 7))
    put(tmp_path, key("readings_daily", "xa-b", 2), daily("xa-b", 9))
    put(
        tmp_path,
        "closed/tasks/closed_tasks/20261120T000000Z-00000001.parquet",
        closed_file([("xa-a", "k1", '{"id":"k1"}'), ("xa-b", "k2", '{"id":"k2"}')]),
    )
    files = {
        t: [
            {
                "tenant": t,
                "object_key": key("readings_daily", t, n),
                "sha256": "0" * 64,
                "built_at": "2026-11-20T00:00:00Z",
            }
        ]
        for t, n in (("xa-a", 1), ("xa-b", 2))
    }
    asked: list = []

    def latest(name, tenants):
        asked.append(tenants)
        return [f for t in tenants for f in files.get(t, [])]

    monkeypatch.setattr(api_db, "latest_files", latest)
    monkeypatch.setattr(api_db, "children", lambda tenant: CHILDREN.get(tenant, []))
    found = Lake(duckdb.connect(), str(tmp_path))
    found.asked = asked
    monkeypatch.setitem(api.app.dependency_overrides, api.get_lake, lambda: found)
    return found


def as_caller(monkeypatch, caller: Caller) -> None:
    monkeypatch.setitem(api.app.dependency_overrides, caller_from_token, lambda: caller)


def test_children_scope_needs_rollup_reader():
    assert units(USER_A, "own", []) == ["xa-a"]
    assert units(LEADER, "children", ["xa-a", "xa-b"]) == ["xa-a", "xa-b"]
    with pytest.raises(Denied) as error:
        units(USER_A, "children", ["xa-b"])
    assert error.value.status == 403


def test_token_tenant_and_roles():
    caller = caller_from_claims(
        {"sub": "s", "tenant": ["xa-a"], "realm_access": {"roles": ["user", "rollup_reader"]}}
    )
    assert caller.tenant == "xa-a" and caller.rollup and not caller.admin
    with pytest.raises(Denied):
        caller_from_claims({"sub": "s", "tenant": ["xa-a'; --"]})


def test_user_reads_only_own_unit(lake, monkeypatch):
    as_caller(monkeypatch, USER_B)
    response = client.get(
        "/v1/lake/aggregates/readings_daily", params={"from": "2026-11-01", "tenant": "xa-a"}
    )
    assert response.status_code == 200
    assert {row["tenant_id"] for row in response.json()["rows"]} == {"xa-b"}
    assert lake.asked == [["xa-b"]]


def test_tenant_filter_holds_even_with_other_units_file(lake):
    rows, _ = lake.aggregate_rows(
        "day",
        [key("readings_daily", "xa-a", 1), key("readings_daily", "xa-b", 2)],
        ["xa-a"],
        date(2026, 11, 1),
        date(2026, 11, 30),
    )
    assert [(row["tenant_id"], row["n"], row["day"]) for row in rows] == [("xa-a", 7, "2026-11-20")]


def test_leader_reads_children_but_user_cannot(lake, monkeypatch):
    as_caller(monkeypatch, LEADER)
    response = client.get(
        "/v1/lake/aggregates/readings_daily", params={"scope": "children", "from": "2026-11-01"}
    )
    assert response.status_code == 200
    assert sorted(row["tenant_id"] for row in response.json()["rows"]) == ["xa-a", "xa-b"]
    as_caller(monkeypatch, USER_A)
    response = client.get("/v1/lake/aggregates/readings_daily", params={"scope": "children"})
    assert response.status_code == 403


def test_audit_aggregate_and_raw_rows_are_for_admins(lake, monkeypatch):
    as_caller(monkeypatch, USER_A)
    assert client.get("/v1/lake/aggregates/audit_daily").status_code == 403
    assert client.get("/v1/lake/archive/rows", params={"source": "readings"}).status_code == 403
    assert [a["name"] for a in client.get("/v1/lake/catalog").json()["aggregates"]] == [
        "readings_daily",
        "closed_monthly",
    ]


def test_raw_rows_of_shared_file_are_only_own(lake, monkeypatch):
    monkeypatch.setattr(
        api_db,
        "export_files",
        lambda kind, tenant, app, relation: [
            {
                "id": 1,
                "object_key": "closed/tasks/closed_tasks/20261120T000000Z-00000001.parquet",
                "sha256": "0" * 64,
                "created_at": "2026-11-20T00:00:00Z",
            }
        ],
    )
    monkeypatch.setattr(
        api_db,
        "closed_sources",
        lambda: [{"app": "tasks", "relation": "closed_tasks", "files": 1, "hidden": False}],
    )
    as_caller(monkeypatch, ADMIN_A)
    response = client.get("/v1/lake/archive/rows", params={"source": "closed:tasks/closed_tasks"})
    assert response.status_code == 200
    rows = response.json()["rows"]
    assert [(r["key"], r["row"], r["row_ok"]) for r in rows] == [("k1", '{"id":"k1"}', True)]

    monkeypatch.setattr(
        api_db,
        "closed_sources",
        lambda: [{"app": "tasks", "relation": "closed_tasks", "files": 1, "hidden": True}],
    )
    hidden = client.get("/v1/lake/archive/rows", params={"source": "closed:tasks/closed_tasks"}).json()
    assert hidden["rows"][0]["row"] is None and hidden["rows"][0]["row_ok"] is True


def test_source_and_page_are_checked(lake, monkeypatch):
    as_caller(monkeypatch, ADMIN_A)
    assert client.get("/v1/lake/archive/rows", params={"source": "closed:../x"}).status_code == 400
    assert client.get("/v1/lake/archive/rows", params={"source": "readings", "size": 500}).status_code == 422


def test_file_check_catches_tampering(tmp_path, lake, monkeypatch):
    object_key = "closed/tasks/closed_tasks/20261120T000000Z-00000002.parquet"
    put(tmp_path, object_key, closed_file([("xa-a", "k1", '{"id":"k1"}')]))
    file_sha, hashes = manifest.read_back(duckdb.connect(), str(tmp_path / object_key))
    export = {
        "id": 2,
        "kind": "closed",
        "tenant": None,
        "app": "tasks",
        "relation": "closed_tasks",
        "object_key": object_key,
        "rows": 1,
        "file_sha256": file_sha,
        "rows_sha256": manifest.rows_digest(hashes),
    }
    monkeypatch.setattr(api_db, "export_file", lambda file_id: export)
    as_caller(monkeypatch, ADMIN_A)
    assert client.get("/v1/lake/archive/files/2/check").json()["ok"] is True
    as_caller(monkeypatch, Caller("adm-b", "xa-b", frozenset({"tenant_admin"})))
    assert client.get("/v1/lake/archive/files/2/check").status_code == 404

    # Sửa nội dung một dòng mà giữ băm cũ: tính lại băm thì lệch.
    put(
        tmp_path,
        object_key,
        closed_file([("xa-a", "k1", '{"id":"k1"}')]).replace('{"id":"k1"}\', \'', '{"id":"k9"}\', \'', 1),
    )
    as_caller(monkeypatch, ADMIN_A)
    result = client.get("/v1/lake/archive/files/2/check").json()
    assert result["ok"] is False and "băm" in result["problem"]


def test_audit_table_own_needs_admin_children_needs_rollup(lake, monkeypatch):
    as_caller(monkeypatch, LEADER)
    assert client.get("/v1/lake/aggregates/audit_daily").status_code == 403
    assert client.get("/v1/lake/aggregates/audit_daily", params={"scope": "children"}).status_code == 200


def test_month_table_takes_whole_first_month_and_default_reaches_tomorrow():
    today = date(2026, 12, 1)
    assert period(date(2026, 9, 2), date(2026, 9, 20), today, "month") == (
        date(2026, 9, 1),
        date(2026, 9, 20),
    )
    assert period(None, None, today, "day")[1] == date(2026, 12, 2)
