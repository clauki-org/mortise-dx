-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Kiểm ở mức CSDL phần đọc và kiểm nhật ký trên giao diện (ADR 0089): core.audit_verify_tenant báo dòng hỏng đầu
-- tiên và dòng đó có thuộc đơn vị không, view core.audit_entries giấu giá trị của bảng có dòng riêng, chỉ
-- workflow_api gọi được hai hàm SECURITY DEFINER. Sửa lén chạy bằng superuser, tắt trigger trong giao dịch rồi
-- ROLLBACK, nên không để lại gì; scripts/smoke.sh gọi sau khi chuỗi đã có dòng của xa-a và xa-b.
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

SELECT pg_temp.expect('chuỗi khớp thì không có dòng hỏng',
    (SELECT coalesce(problem, 'khớp') FROM core.audit_verify_tenant('xa-a')), 'khớp');
SELECT pg_temp.expect('số dòng là số dòng của đơn vị',
    (SELECT row_count::text FROM core.audit_verify_tenant('xa-a')),
    (SELECT count(*)::text FROM core.audit_log WHERE tenant_id = 'xa-a'));
SELECT pg_temp.expect('chỉ workflow_api gọi được hàm kiểm chuỗi',
    has_function_privilege('workflow_api', 'core.audit_verify_tenant(text)', 'EXECUTE')::text
    || ' ' || has_function_privilege('files_api', 'core.audit_verify_tenant(text)', 'EXECUTE')::text, 'true false');
SELECT pg_temp.expect('chỉ workflow_api gọi được hàm kiểm niêm phong',
    has_function_privilege('workflow_api', 'core.case_seal_unlogged(text)', 'EXECUTE')::text
    || ' ' || has_function_privilege('files_api', 'core.case_seal_unlogged(text)', 'EXECUTE')::text, 'true false');
SELECT pg_temp.expect('bảng có dòng riêng: view không có giá trị trước và sau',
    (SELECT count(*)::text FROM core.audit_entries WHERE table_name IN ('core.notifications', 'core.files')
       AND (before IS NOT NULL OR after IS NOT NULL OR NOT values_hidden)), '0');
-- Một dòng mới của bảng thường (trigger còn bật), vì dòng cũ có thể đã chuyển sang kho lạnh ở lần smoke trước.
UPDATE core.tenants SET name = name WHERE id = 'xa-a';
SELECT pg_temp.expect('bảng thường: view giữ giá trị',
    (SELECT (after ->> 'id') || ' ' || values_hidden FROM core.audit_entries
     WHERE table_name = 'core.tenants' ORDER BY id DESC LIMIT 1), 'xa-a false');

-- Sửa lén dòng đầu tiên của xa-a: xa-a thấy đúng dòng đó, xa-b chỉ biết là hỏng ở đơn vị khác.
SET LOCAL session_replication_role = replica;
UPDATE core.audit_log SET actor = 'sua-len'
WHERE id = (SELECT min(id) FROM core.audit_log WHERE tenant_id = 'xa-a');
SELECT pg_temp.expect('sửa lén dòng của đơn vị: chỉ ra đúng dòng',
    (SELECT problem_id || ' ' || problem || ' ' || problem_own FROM core.audit_verify_tenant('xa-a')),
    (SELECT min(id) FROM core.audit_log WHERE tenant_id = 'xa-a') || ' nội dung dòng này đã bị sửa true');
SELECT pg_temp.expect('sửa lén dòng của đơn vị khác: báo hỏng, không thuộc đơn vị',
    (SELECT problem_own::text FROM core.audit_verify_tenant('xa-b')), 'false');

-- Sửa lén băm của một hồ sơ đã niêm phong (smoke vừa niêm phong hồ sơ core-sealed): hàm của một hồ sơ báo.
UPDATE core.case_seals SET hash = sha256('sua-len')
WHERE case_id = (SELECT case_id FROM core.case_seals ORDER BY sealed_at DESC LIMIT 1);
SELECT pg_temp.expect('sửa lén băm niêm phong: hàm của một hồ sơ báo',
    core.case_seal_unlogged((SELECT case_id FROM core.case_seals ORDER BY sealed_at DESC LIMIT 1)),
    'băm niêm phong khác băm ghi trong nhật ký lúc niêm phong');

ROLLBACK;
