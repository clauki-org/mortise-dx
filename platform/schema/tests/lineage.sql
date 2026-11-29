-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Kiểm nguồn dữ liệu của con số ở mức CSDL (ADR 0081): platform.relation_lineage chỉ trả quan hệ của gói đã cài và
-- đang bật ở tenant, theo đúng catalog (thêm cột vào view thì danh sách cột đổi theo), lần được view đọc view, bỏ cạnh
-- sang lược đồ của gói khác. Chạy bằng superuser trong một giao dịch rồi ROLLBACK, nên không để lại gì;
-- scripts/smoke.sh gọi. Quyền Hasura (chỉ tenant trong token) kiểm qua cổng trong smoke của gói
-- (apps/facilities-commune/tests/lineage.sh).
\set ON_ERROR_STOP 1
BEGIN;

CREATE FUNCTION pg_temp.expect(name text, actual text, wanted text) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    IF actual IS DISTINCT FROM wanted THEN
        RAISE EXCEPTION 'FAIL %: muốn %, nhận %', name, wanted, actual;
    END IF;
    RAISE NOTICE 'PASS %', name;
END
$$;

-- Quan hệ mà một tenant thấy cho gói thử, mỗi quan hệ một chuỗi "<tên>:<loại>"; không có thì chuỗi rỗng.
CREATE FUNCTION pg_temp.seen(tenant text) RETURNS text
LANGUAGE sql AS $$
    SELECT coalesce(string_agg(source || ':' || kind, ' ' ORDER BY source), '')
    FROM platform.relation_lineage WHERE tenant_id = tenant AND app = 'ln-test'
$$;

CREATE FUNCTION pg_temp.field(tenant text, relation text, what text) RETURNS text
LANGUAGE plpgsql AS $$
DECLARE
    result text;
BEGIN
    EXECUTE format('SELECT %I::text FROM platform.relation_lineage WHERE tenant_id = $1 AND source = $2', what)
        INTO result USING tenant, relation;
    RETURN result;
END
$$;

INSERT INTO core.tenants (id, name, parent_id) VALUES
    ('ln-root', 'Gốc thử', NULL), ('ln-child', 'Con thử', 'ln-root'), ('ln-other', 'Gốc khác', NULL);

-- Gói thử có bảng, view đọc bảng và core.tenants, view đọc view, và view đọc lược đồ của một gói khác.
CREATE SCHEMA app_ln_test;
CREATE SCHEMA app_ln_foreign;
CREATE TABLE app_ln_foreign.secrets (id int);
CREATE TABLE app_ln_test.items (id int, tenant_id text, qty int);
CREATE VIEW app_ln_test.totals AS
    SELECT t.id AS tenant_id, sum(i.qty) AS qty FROM core.tenants t LEFT JOIN app_ln_test.items i ON i.tenant_id = t.id
    GROUP BY t.id;
CREATE VIEW app_ln_test.top AS SELECT tenant_id, qty FROM app_ln_test.totals WHERE qty > 0;
CREATE VIEW app_ln_test.mixed AS
    SELECT i.id FROM app_ln_test.items i JOIN app_ln_foreign.secrets s ON s.id = i.id;

SELECT pg_temp.expect('Gói chưa cài: không có quan hệ nào', pg_temp.seen('ln-child'), '');

INSERT INTO platform.apps (app, name, db_schema) VALUES ('ln-test', 'Gói thử nguồn dữ liệu', 'app_ln_test');

SELECT pg_temp.expect('Gói đã cài: bảng, view của gói và bảng của lõi mà view đọc', pg_temp.seen('ln-child'),
    'app_ln_test_items:table app_ln_test_mixed:view app_ln_test_top:view app_ln_test_totals:view core_tenants:table');
SELECT pg_temp.expect('View đọc bảng của gói và của lõi',
    pg_temp.field('ln-child', 'app_ln_test_totals', 'reads'), '{app_ln_test_items,core_tenants}');
SELECT pg_temp.expect('View đọc view', pg_temp.field('ln-child', 'app_ln_test_top', 'reads'), '{app_ln_test_totals}');
SELECT pg_temp.expect('Cạnh sang lược đồ của gói khác bị bỏ',
    pg_temp.field('ln-child', 'app_ln_test_mixed', 'reads'), '{app_ln_test_items}');
SELECT pg_temp.expect('Bảng không đọc gì', pg_temp.field('ln-child', 'app_ln_test_items', 'reads'), '{}');
SELECT pg_temp.expect('Cột theo thứ tự của view',
    pg_temp.field('ln-child', 'app_ln_test_totals', 'columns'), '{tenant_id,qty}');

-- Thêm cột vào view thì danh sách cột đổi theo, không ai sửa gì khác.
CREATE OR REPLACE VIEW app_ln_test.totals AS
    SELECT t.id AS tenant_id, sum(i.qty) AS qty, count(i.id) AS lines
    FROM core.tenants t LEFT JOIN app_ln_test.items i ON i.tenant_id = t.id GROUP BY t.id;
SELECT pg_temp.expect('Thêm cột vào view thì cột đổi theo',
    pg_temp.field('ln-child', 'app_ln_test_totals', 'columns'), '{tenant_id,qty,lines}');

-- Org tắt gói thì mọi tenant của org không thấy; org khác vẫn thấy.
INSERT INTO platform.app_states (root_tenant_id, app, enabled) VALUES ('ln-root', 'ln-test', false);
SELECT pg_temp.expect('Org tắt gói: tenant con không thấy', pg_temp.seen('ln-child'), '');
SELECT pg_temp.expect('Org tắt gói: tenant gốc không thấy', pg_temp.seen('ln-root'), '');
SELECT pg_temp.expect('Org khác vẫn thấy gói đang bật', pg_temp.field('ln-other', 'app_ln_test_top', 'kind'), 'view');

-- Gỡ gói (xóa dòng platform.apps) thì không còn gì, kể cả khi lược đồ còn nằm lại.
DELETE FROM platform.apps WHERE app = 'ln-test';
SELECT pg_temp.expect('Gỡ gói: không còn quan hệ nào', pg_temp.seen('ln-other'), '');

ROLLBACK;
