# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Khai báo `archive` của app.yaml (ADR 0087): bản ghi đã đóng mà kho lạnh chuyển sang Parquet theo lịch.
# scripts/app-deploy.py gọi sau migration của gói: kiểm bảng hay view có thật cùng các cột đã khai, rồi ghi
# vào core.cold_sources, nơi cold-archive đọc mỗi lần chạy. Mục bỏ khỏi app.yaml thì xóa khỏi bảng, như luật
# ngưỡng. Lỗi thì dừng trước khi ghi, để không có nguồn nào mà mỗi đêm cold-archive đều báo lỗi.

import json

CHECK_SQL = """
WITH d AS (SELECT * FROM jsonb_to_recordset(:'rows'::jsonb)
    AS x(relation text, key_column text, closed_at_column text, delete_hot boolean)),
c AS (SELECT table_name, column_name, data_type FROM information_schema.columns
    WHERE table_schema = :'schema')
SELECT d.relation || ': ' || p.problem FROM d CROSS JOIN LATERAL (
    SELECT 'không có bảng hay view này trong lược đồ ' || :'schema' AS problem
    WHERE NOT EXISTS (SELECT FROM c WHERE c.table_name = d.relation)
    UNION ALL
    SELECT 'thiếu cột ' || col FROM unnest(ARRAY['tenant_id', d.key_column, d.closed_at_column]) col
    WHERE EXISTS (SELECT FROM c WHERE c.table_name = d.relation)
      AND NOT EXISTS (SELECT FROM c WHERE c.table_name = d.relation AND c.column_name = col)
    UNION ALL
    SELECT 'cột ' || d.closed_at_column || ' phải là timestamptz' FROM c
    WHERE c.table_name = d.relation AND c.column_name = d.closed_at_column
      AND c.data_type <> 'timestamp with time zone'
    UNION ALL
    -- Xóa qua view chỉ được khi PostgreSQL tự cập nhật được view đó (view đơn giản trên một bảng).
    SELECT 'delete_hot cần bảng hay view xóa được' WHERE d.delete_hot
      AND EXISTS (SELECT FROM c WHERE c.table_name = d.relation)
      AND NOT EXISTS (SELECT FROM information_schema.tables t WHERE t.table_schema = :'schema'
          AND t.table_name = d.relation AND t.table_type = 'BASE TABLE')
      AND NOT EXISTS (SELECT FROM information_schema.views v WHERE v.table_schema = :'schema'
          AND v.table_name = d.relation AND v.is_updatable = 'YES')
) p;
"""

LOAD_SQL = """
BEGIN;
CREATE TEMP TABLE source ON COMMIT DROP AS SELECT * FROM jsonb_to_recordset(:'rows'::jsonb)
    AS x(relation text, key_column text, closed_at_column text, after_days integer, delete_hot boolean);
DELETE FROM core.cold_sources s WHERE s.app = :'app' AND s.relation NOT IN (SELECT relation FROM source);
INSERT INTO core.cold_sources (app, db_schema, relation, key_column, closed_at_column, after_days, delete_hot)
SELECT :'app', :'schema', relation, key_column, closed_at_column, after_days, delete_hot FROM source
ON CONFLICT (app, relation) DO UPDATE SET db_schema = EXCLUDED.db_schema, key_column = EXCLUDED.key_column,
    closed_at_column = EXCLUDED.closed_at_column, after_days = EXCLUDED.after_days,
    delete_hot = EXCLUDED.delete_hot, updated_at = now();
COMMIT;
"""


def rows(app: dict) -> list[dict]:
    return [
        {
            "relation": entry["relation"],
            "key_column": entry.get("key", "id"),
            "closed_at_column": entry["closed_at"],
            "after_days": entry["after_days"],
            "delete_hot": bool(entry.get("delete_hot", False)),
        }
        for entry in app.get("archive", [])
    ]


def check(psql, app: dict) -> None:
    """Gọi trước mọi bước ghi của bộ cài, sau migration của gói (bảng và view đã có)."""
    problems = psql(CHECK_SQL, rows=json.dumps(rows(app)), schema=app["database"]["schema"]).split("\n")
    problems = [problem for problem in problems if problem]
    if problems:
        raise SystemExit(f"apps/{app['id']}/app.yaml, mục archive: " + "; ".join(problems))


def load(psql, app: dict) -> None:
    psql(LOAD_SQL, app=app["id"], schema=app["database"]["schema"], rows=json.dumps(rows(app)))
    print(f"postgres: {len(app.get('archive', []))} nguồn kho lạnh của {app['id']}")
