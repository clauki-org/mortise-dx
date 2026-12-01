-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Màn hình "Nhật ký thay đổi" (ADR 0089). Quản trị đơn vị đọc nhật ký của đơn vị mình qua view core.audit_entries
-- (Hasura, core/hasura/tables.yaml); bảng mà quản trị đơn vị không được đọc hết dòng thì view giấu giá trị trước và
-- sau (core.audit_conceal). workflow-api kiểm chuỗi băm và dòng niêm phong qua hai hàm SECURITY DEFINER bọc đúng
-- core.audit_verify và core.case_seals_unlogged, vì vai trò workflow_api không đọc được core.audit_log.

-- migrate:up
-- Trang lọc theo tenant rồi xếp theo id giảm dần; không có chỉ mục này thì mỗi trang quét cả bảng.
CREATE INDEX audit_log_tenant_id ON core.audit_log (tenant_id, id DESC);

-- Bảng có dòng mà quản trị đơn vị không được đọc hết qua quyền của chính bảng đó: dòng của riêng một người (thông
-- báo, thư mục riêng, tệp chỉ đọc được khi biết mã) hay dòng chỉ đơn vị cấp trên đọc (bảng phân cấp). Giá trị trước và sau là bản sao nguyên dòng,
-- nên đưa nguyên ra là vượt quyền của bảng gốc.
CREATE TABLE core.audit_concealed (
    table_name text PRIMARY KEY
);

-- Gói gọi trong migration của mình cho bảng có dòng riêng: SELECT core.audit_conceal('app_x.private_notes'). Không có
-- hàm gỡ: gỡ gói thì dòng nhật ký cũ của bảng vẫn còn, giá trị của chúng phải tiếp tục bị giấu.
CREATE FUNCTION core.audit_conceal(target regclass) RETURNS void
LANGUAGE sql
SET search_path = pg_catalog
AS $$
    INSERT INTO core.audit_concealed (table_name)
    SELECT n.nspname || '.' || c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE c.oid = target
    ON CONFLICT DO NOTHING
$$;

SELECT core.audit_conceal('core.notifications');
SELECT core.audit_conceal('core.step_authorities');
-- Tên tệp: tệp nộp vào thư mục riêng của một người cũng nằm ở đây, và files-api chỉ cho đọc khi biết mã tệp.
SELECT core.audit_conceal('core.files');

-- Không có prev_hash, hash_version, db_role: không giúp người đọc hiểu thay đổi, và băm trước đã nằm trong băm.
CREATE VIEW core.audit_entries AS
SELECT l.id, l.at, l.tenant_id, l.table_name, l.op, l.row_key,
       CASE WHEN c.table_name IS NULL THEN l.before END AS before,
       CASE WHEN c.table_name IS NULL THEN l.after END AS after,
       c.table_name IS NOT NULL AS values_hidden,
       l.actor, l.actor_role, encode(l.hash, 'hex') AS hash
FROM core.audit_log l
LEFT JOIN core.audit_concealed c ON c.table_name = l.table_name;

-- Kiểm chuỗi cho một đơn vị. Chuỗi là chung cho mọi tenant, nên chỉ nối các dòng của một tenant thì luôn đứt; hàm
-- chạy core.audit_verify() trên cả chuỗi và chỉ trả dòng hỏng đầu tiên cùng việc dòng đó có thuộc tenant không.
-- workflow-api giấu mã dòng của đơn vị khác. row_count là số dòng của tenant còn trong CSDL, không tính phần đã lưu trữ.
CREATE FUNCTION core.audit_verify_tenant(tenant text)
RETURNS TABLE (row_count bigint, problem_id bigint, problem text, problem_own boolean)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
    SELECT (SELECT count(*) FROM core.audit_log l WHERE l.tenant_id = tenant),
           f.id, f.problem,
           coalesce((SELECT l.tenant_id = tenant FROM core.audit_log l WHERE l.id = f.id), false)
    FROM (SELECT 1) one
    LEFT JOIN (SELECT v.id, v.problem FROM core.audit_verify() v ORDER BY v.id LIMIT 1) f ON true
$$;

-- Dòng niêm phong của một hồ sơ khác dòng nhật ký ghi lúc niêm phong; NULL nếu khớp.
CREATE FUNCTION core.case_seal_unlogged(target text) RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
    SELECT u.problem FROM core.case_seals_unlogged() u WHERE u.case_id = target LIMIT 1
$$;

-- Hàm mới mặc định cho PUBLIC gọi; hai hàm trên chạy bằng quyền chủ bảng nhật ký nên chỉ workflow_api được gọi.
REVOKE ALL ON FUNCTION core.audit_verify_tenant(text), core.case_seal_unlogged(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION core.audit_verify_tenant(text), core.case_seal_unlogged(text) TO workflow_api;
REVOKE ALL ON FUNCTION core.audit_conceal(regclass) FROM PUBLIC;

-- migrate:down
DROP FUNCTION core.case_seal_unlogged(text);
DROP FUNCTION core.audit_verify_tenant(text);
DROP VIEW core.audit_entries;
DROP FUNCTION core.audit_conceal(regclass);
DROP TABLE core.audit_concealed;
DROP INDEX core.audit_log_tenant_id;
