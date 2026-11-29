-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Nguồn dữ liệu của con số (ADR 0081): view nào đọc bảng, view nào, đọc thẳng từ catalog của PostgreSQL nên thêm một
-- cột hay đổi câu của view thì kết quả đổi theo, không ai phải ghi tay. Chỉ có tên quan hệ, loại và tên cột, không có
-- dòng dữ liệu nào. Phạm vi là lược đồ của các gói đã cài và đang bật ở org của người xem, cộng bảng, view của lõi và
-- Tầng 2 (core, platform) mà chúng đọc. Giao diện ghép cây từ các cạnh một bước ở platform/web/src/lineage.ts. Quyền
-- đọc ở platform/schema/hasura/tables.yaml.

-- migrate:up

-- Lược đồ của gói (database.schema trong app.yaml), do bộ cài gói (scripts/app-deploy.py) ghi. Contract chỉ buộc tên
-- bắt đầu bằng app_, nên không suy ra từ mã gói. Gói cài trước migration này được điền theo cách đặt tên mà mọi gói
-- hiện có dùng, chỉ khi lược đồ đó có thật; lần cài lại sau ghi đúng giá trị của app.yaml.
ALTER TABLE platform.apps ADD COLUMN db_schema text;
UPDATE platform.apps a SET db_schema = 'app_' || replace(a.app, '-', '_')
WHERE EXISTS (SELECT FROM pg_catalog.pg_namespace n WHERE n.nspname = 'app_' || replace(a.app, '-', '_'));

-- Một dòng cho mỗi tenant và mỗi quan hệ trong phạm vi của một gói đang bật ở tenant đó. `source` là tên GraphQL mà
-- Hasura sinh (<lược đồ>_<quan hệ>), cũng là graphql.field của bảng điều hành và source của danh mục, nên giao diện tìm
-- gốc của cây bằng đúng chuỗi nó đang có. `reads` là các quan hệ mà quan hệ này đọc trực tiếp (chỉ view có), trong
-- cùng phạm vi.
-- Đọc pg_rewrite và pg_depend thay cho information_schema.view_table_usage: view của information_schema chỉ trả quan hệ
-- mà vai trò đang truy vấn sở hữu, đổi vai trò kết nối của Hasura thì cây rỗng mà không ai báo. Phụ thuộc qua hàm SQL
-- (view gọi một hàm đọc bảng) không có trong pg_depend nên không hiện; ADR 0081 ghi giới hạn này.
CREATE VIEW platform.relation_lineage AS
WITH RECURSIVE
edges AS (
    SELECT DISTINCT r.ev_class AS relation, d.refobjid AS reads
    FROM pg_catalog.pg_rewrite r
    JOIN pg_catalog.pg_depend d
      ON d.classid = 'pg_catalog.pg_rewrite'::regclass AND d.objid = r.oid
     AND d.refclassid = 'pg_catalog.pg_class'::regclass AND d.refobjid <> r.ev_class
),
relations AS (
    SELECT c.oid, n.nspname::text AS schema_name, c.relname::text AS relation_name,
           CASE c.relkind WHEN 'v' THEN 'view' WHEN 'm' THEN 'materialized_view' ELSE 'table' END AS kind
    FROM pg_catalog.pg_class c
    JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
    WHERE c.relkind IN ('r', 'p', 'v', 'm', 'f')
),
-- Mọi quan hệ trong lược đồ của gói, rồi lần theo cạnh tới quan hệ của chính lược đồ đó hay của core, platform. Cạnh
-- sang lược đồ khác (gói khác) bị bỏ: gói đó có thể chưa cài hay đang tắt ở org này.
reach (app, db_schema, oid) AS (
    SELECT a.app, a.db_schema, r.oid
    FROM platform.apps a
    JOIN relations r ON r.schema_name = a.db_schema
    UNION
    SELECT h.app, h.db_schema, r.oid
    FROM reach h
    JOIN edges e ON e.relation = h.oid
    JOIN relations r ON r.oid = e.reads AND r.schema_name IN (h.db_schema, 'core', 'platform')
)
SELECT b.tenant_id, h.app,
       r.schema_name || '_' || r.relation_name AS source,
       r.schema_name, r.relation_name, r.kind,
       coalesce((SELECT array_agg(a.attname::text ORDER BY a.attnum)
                 FROM pg_catalog.pg_attribute a
                 WHERE a.attrelid = r.oid AND a.attnum > 0 AND NOT a.attisdropped), '{}') AS columns,
       coalesce((SELECT array_agg(t.schema_name || '_' || t.relation_name ORDER BY t.schema_name, t.relation_name)
                 FROM edges e
                 JOIN reach k ON k.app = h.app AND k.oid = e.reads
                 JOIN relations t ON t.oid = e.reads
                 WHERE e.relation = r.oid), '{}') AS reads
FROM reach h
JOIN relations r ON r.oid = h.oid
JOIN platform.apps_by_tenant b ON b.app = h.app AND b.enabled;

-- migrate:down
DROP VIEW platform.relation_lineage;
ALTER TABLE platform.apps DROP COLUMN db_schema;
