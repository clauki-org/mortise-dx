-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Kiểm trạng thái thiết lập lần đầu ở mức CSDL (ADR 0109): không có dòng là khóa; mã sai được tính, đủ lượt thì khóa
-- tạm (mã đúng cũng chờ), hết khóa tạm thì mã đúng lại dùng được, lần khóa sau dài gấp đôi; mã hết hạn bị từ chối; hoàn tất đặt tên tenant gốc (id không đổi), bật đúng gói, xóa mã; sau đó mọi hàm từ chối
-- và dòng không sửa, không xóa được; workflow_api chỉ gọi được hàm, không đọc hay ghi thẳng bảng. Chạy bằng superuser
-- trong một giao dịch rồi ROLLBACK, nên không để lại gì, kể cả trên bản cài đang chờ thiết lập; scripts/smoke.sh gọi.
-- Hai lần hoàn tất cùng lúc (NOWAIT) cần hai phiên nên không kiểm ở đây; e2e setup.spec.ts gửi hai lần cùng lúc trên
-- bản cài đang chờ thiết lập.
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

CREATE FUNCTION pg_temp.rejects(name text, statement text, pattern text) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    BEGIN
        EXECUTE statement;
    EXCEPTION WHEN OTHERS THEN
        IF SQLERRM !~ pattern THEN
            RAISE EXCEPTION 'FAIL %: lỗi khác mong đợi: %', name, SQLERRM;
        END IF;
        RAISE NOTICE 'PASS %', name;
        RETURN;
    END;
    RAISE EXCEPTION 'FAIL %: câu lệnh được nhận, mong bị từ chối', name;
END
$$;

-- Bản cài đang chờ hay đã thiết lập thì bỏ dòng thật đi trong giao dịch này (trigger chặn xóa dòng đã xong).
SET LOCAL session_replication_role = replica;
DELETE FROM core.setup_state;
SET LOCAL session_replication_role = origin;

INSERT INTO core.tenants (id, name, parent_id) VALUES ('st-root', 'Tên lúc cài', NULL), ('st-other', 'Khác', NULL);
INSERT INTO platform.apps (app, name, description, requires) VALUES
    ('st-base', 'Gói nền thử', NULL, '{}'), ('st-top', 'Gói trên thử', NULL, '{st-base}');
INSERT INTO platform.app_states (root_tenant_id, app, enabled) VALUES ('st-root', 'st-top', false),
    ('st-root', 'st-base', false);

SET LOCAL ROLE workflow_api;
SELECT pg_temp.expect('không có dòng: trạng thái none', core.setup_status(), 'none');
SELECT pg_temp.expect('không có dòng: kiểm mã trả none',
    (SELECT outcome FROM core.setup_check(repeat('a', 64))), 'none');
SELECT pg_temp.rejects('không có dòng: không bật được gói', $$SELECT platform.setup_app_state('st-base', true)$$,
    'không chờ thiết lập');
SELECT pg_temp.rejects('workflow_api không đọc thẳng bảng', 'SELECT * FROM core.setup_state', 'permission denied');
RESET ROLE;

INSERT INTO core.setup_state (root_tenant_id, code_hash, expires_at, attempts_per_lock)
VALUES ('st-root', repeat('a', 64), now() + interval '1 hour', 2);

SET LOCAL ROLE workflow_api;
SELECT pg_temp.expect('có dòng: trạng thái open', core.setup_status(), 'open');
SELECT pg_temp.rejects('workflow_api không sửa thẳng bảng', 'UPDATE core.setup_state SET failed_attempts = 0',
    'permission denied');
SELECT pg_temp.expect('mã sai lần một: còn một lượt',
    (SELECT outcome || ' ' || attempts_left FROM core.setup_check(repeat('b', 64))), 'wrong 1');
SELECT pg_temp.expect('mã đúng: ok', (SELECT outcome FROM core.setup_check(repeat('a', 64))), 'ok');
SELECT pg_temp.expect('danh sách gói chỉ khi còn chờ', (SELECT count(*)::text FROM platform.setup_apps()
    WHERE app LIKE 'st-%' AND NOT enabled), '2');
SELECT pg_temp.expect('mã sai lần hai: khóa tạm một phút',
    (SELECT outcome || ' ' || (retry_after BETWEEN 55 AND 60) FROM core.setup_check(repeat('b', 64))), 'locked true');
SELECT pg_temp.expect('đang khóa tạm: mã đúng cũng chờ',
    (SELECT outcome FROM core.setup_check(repeat('a', 64))), 'locked');
SELECT pg_temp.expect('đang khóa tạm: mã sai không tính thêm',
    (SELECT outcome FROM core.setup_check(repeat('b', 64))), 'locked');
SELECT pg_temp.expect('đang khóa tạm: không mở được lần hoàn tất',
    (SELECT outcome FROM core.setup_begin(repeat('a', 64))), 'locked');
RESET ROLE;
SELECT pg_temp.expect('khóa tạm không tính lần sai',
    (SELECT failed_attempts::text FROM core.setup_state), '2');

-- Hết khóa tạm (đặt lùi giờ): mã đúng lại dùng được, không cần cấp mã mới.
UPDATE core.setup_state SET locked_until = now() - interval '1 second';
SET LOCAL ROLE workflow_api;
SELECT pg_temp.expect('hết khóa tạm: mã đúng dùng được',
    (SELECT outcome || ' ' || attempts_left FROM core.setup_check(repeat('a', 64))), 'ok 2');
SELECT pg_temp.expect('mã sai sau khóa: còn một lượt',
    (SELECT outcome || ' ' || attempts_left FROM core.setup_check(repeat('b', 64))), 'wrong 1');
SELECT pg_temp.expect('lần khóa thứ hai dài hai phút',
    (SELECT outcome || ' ' || (retry_after BETWEEN 115 AND 120) FROM core.setup_check(repeat('b', 64))),
    'locked true');
RESET ROLE;
-- Trần 30 phút: lần khóa thứ mười vẫn chỉ 30 phút.
UPDATE core.setup_state SET locked_until = NULL, failed_attempts = 19;
SET LOCAL ROLE workflow_api;
SELECT pg_temp.expect('khóa tạm có trần 30 phút',
    (SELECT (retry_after BETWEEN 1795 AND 1800)::text FROM core.setup_check(repeat('b', 64))), 'true');
RESET ROLE;

-- Cấp mã mới như scripts/setup-code.sh: đặt lại lượt và hạn.
UPDATE core.setup_state SET code_hash = repeat('c', 64), expires_at = now() - interval '1 second',
    failed_attempts = 0, locked_until = NULL, attempts_per_lock = 3;
SELECT pg_temp.rejects('không đổi tenant gốc sau khi cấp mã',
    $$UPDATE core.setup_state SET root_tenant_id = 'st-other'$$, 'không đổi sang');
SET LOCAL ROLE workflow_api;
SELECT pg_temp.expect('mã hết hạn', (SELECT outcome FROM core.setup_check(repeat('c', 64))), 'expired');
SELECT pg_temp.rejects('mã hết hạn: không hoàn tất được',
    $$SELECT core.setup_finish(repeat('c', 64), 'Org', 'admin.x')$$, 'không còn chờ thiết lập');
RESET ROLE;

UPDATE core.setup_state SET expires_at = now() + interval '1 hour';
SET LOCAL ROLE workflow_api;
SELECT pg_temp.expect('mở lần hoàn tất trả tenant gốc',
    (SELECT outcome || ' ' || root_tenant_id FROM core.setup_begin(repeat('c', 64))), 'ok st-root');
SELECT pg_temp.rejects('bật gói khi gói cần đang tắt bị từ chối', $$SELECT platform.setup_app_state('st-top', true)$$,
    'cần st-base');
SELECT platform.setup_app_state('st-base', true);
SELECT platform.setup_app_state('st-top', true);
SELECT pg_temp.rejects('tên org trống bị từ chối', $$SELECT core.setup_finish(repeat('c', 64), '  ', 'admin.x')$$,
    'Tên org');
SELECT pg_temp.rejects('mã khác bị từ chối khi hoàn tất',
    $$SELECT core.setup_finish(repeat('d', 64), 'Org', 'admin.x')$$, 'không còn chờ thiết lập');
SELECT pg_temp.expect('hoàn tất trả tenant gốc',
    core.setup_finish(repeat('c', 64), 'Công ty Thử', 'admin.x'), 'st-root');
SELECT pg_temp.expect('sau khi xong: trạng thái done', core.setup_status(), 'done');
SELECT pg_temp.expect('dùng lại mã: done', (SELECT outcome FROM core.setup_check(repeat('c', 64))), 'done');
SELECT pg_temp.expect('dùng lại mã: không mở được lần hoàn tất',
    (SELECT outcome FROM core.setup_begin(repeat('c', 64))), 'done');
SELECT pg_temp.rejects('hoàn tất lần hai bị từ chối',
    $$SELECT core.setup_finish(repeat('c', 64), 'Org khác', 'admin.y')$$, 'không còn chờ thiết lập');
SELECT pg_temp.rejects('sau khi xong: không bật tắt gói qua hàm thiết lập',
    $$SELECT platform.setup_app_state('st-top', false)$$, 'không chờ thiết lập');
SELECT pg_temp.expect('sau khi xong: không còn danh sách gói', (SELECT count(*)::text FROM platform.setup_apps()), '0');
RESET ROLE;

SELECT pg_temp.expect('tên tenant gốc đổi, id giữ nguyên',
    (SELECT id || ' ' || name FROM core.tenants WHERE id = 'st-root'), 'st-root Công ty Thử');
SELECT pg_temp.expect('gói đã chọn đang bật',
    (SELECT string_agg(app || '=' || enabled, ',' ORDER BY app) FROM platform.app_states
     WHERE root_tenant_id = 'st-root'), 'st-base=true,st-top=true');
SELECT pg_temp.expect('mã bị xóa, ghi người hoàn tất',
    (SELECT (code_hash IS NULL)::text || ' ' || completed_by FROM core.setup_state), 'true admin.x');
SELECT pg_temp.rejects('dòng đã xong không mở lại được', 'UPDATE core.setup_state SET completed_at = NULL',
    'khóa vĩnh viễn');
SELECT pg_temp.rejects('dòng đã xong không xóa được', 'DELETE FROM core.setup_state', 'khóa vĩnh viễn');
-- Câu cấp mã của scripts/setup-code.sh: dòng đã xong thì không khớp điều kiện, không đổi gì.
INSERT INTO core.setup_state (root_tenant_id, code_hash, expires_at, attempts_per_lock)
VALUES ('st-root', repeat('e', 64), now() + interval '1 hour', 3)
ON CONFLICT (singleton) DO UPDATE SET code_hash = EXCLUDED.code_hash, expires_at = EXCLUDED.expires_at,
    attempts_per_lock = EXCLUDED.attempts_per_lock, failed_attempts = 0, locked_until = NULL
WHERE core.setup_state.completed_at IS NULL;
SELECT pg_temp.expect('cấp mã lại sau khi xong không đổi gì',
    (SELECT (code_hash IS NULL AND completed_at IS NOT NULL)::text FROM core.setup_state), 'true');
SELECT pg_temp.expect('nhật ký có hai lần mã sai, lần cấp lại mã, lần hoàn tất', (
    SELECT (count(*) >= 4)::text FROM core.audit_log WHERE table_name = 'core.setup_state' AND tenant_id = 'st-root'
      AND op = 'UPDATE'), 'true');

ROLLBACK;
