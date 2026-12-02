-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Trạng thái thiết lập lần đầu của bản cài (ADR 0109). Bản cài theo mẫu có `setup: true` (presets/blank) mở trang
-- /setup: scripts/setup-code.sh ghi một dòng với băm SHA-256 của mã thiết lập dùng một lần, hạn dùng và số lần nhập sai
-- trước mỗi lần khóa tạm; workflow-api (core/workflow-api/app/setup_routes.py) gọi các hàm dưới đây để kiểm mã và hoàn tất. Không có
-- dòng là bản cài không có bước thiết lập: mọi lời gọi bị từ chối, nên migration này không mở gì trên bản cài đã có.
-- Hoàn tất rồi thì dòng không sửa, không xóa được nữa (trigger), nên /setup khóa vĩnh viễn kể cả khi chạy lại bộ cài.
-- workflow_api không có quyền trên bảng, chỉ gọi hàm (SECURITY DEFINER): hàm tự kiểm mã và trạng thái trước khi ghi,
-- nên dịch vụ không đổi được tên tenant hay mở lại /setup bằng một câu SQL khác.

-- migrate:up
CREATE TABLE core.setup_state (
    -- Một dòng cho cả bản cài: cột chỉ nhận true.
    singleton       boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    -- Tenant gốc mà trang thiết lập đặt tên; mã cố định từ lúc cài (preset.yaml), trang không đổi được.
    root_tenant_id  text NOT NULL REFERENCES core.tenants (id),
    -- SHA-256 (hex) của mã đã chuẩn hóa (chữ hoa, bỏ ký tự ngoài chữ và số); mã gốc chỉ in ra terminal lúc cài.
    code_hash       text CHECK (code_hash ~ '^[0-9a-f]{64}$'),
    expires_at      timestamptz,
    -- Cứ đủ số lần sai này thì khóa tạm (setup_check); không có khóa vĩnh viễn, để người lạ gửi mã sai không chặn được
    -- người vận hành giữ mã đúng.
    attempts_per_lock integer NOT NULL CHECK (attempts_per_lock BETWEEN 1 AND 100),
    failed_attempts integer NOT NULL DEFAULT 0 CHECK (failed_attempts >= 0),
    locked_until    timestamptz,
    completed_at    timestamptz,
    -- Tên đăng nhập của tài khoản quản trị đầu tiên.
    completed_by    text,
    updated_at      timestamptz NOT NULL DEFAULT now(),
    CHECK ((completed_at IS NULL) = (completed_by IS NULL)),
    -- Còn mở thì phải có mã và hạn; xong thì mã bị xóa.
    CHECK ((completed_at IS NULL) = (code_hash IS NOT NULL AND expires_at IS NOT NULL))
);

-- Xong là khóa: không sửa, không xóa, để không câu lệnh nào (kể cả bộ cài chạy lại) mở lại /setup. Tenant gốc không
-- đổi sau khi cấp mã, để mã cấp cho org này không đặt tên cho tenant khác.
CREATE FUNCTION core.setup_state_guard() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
BEGIN
    IF OLD.completed_at IS NOT NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', MESSAGE =
            'Bản cài đã thiết lập xong: trang /setup khóa vĩnh viễn (ADR 0109)';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    IF NEW.root_tenant_id <> OLD.root_tenant_id THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', MESSAGE = format(
            'Bản cài đang chờ thiết lập tenant %s, không đổi sang %s được', OLD.root_tenant_id, NEW.root_tenant_id);
    END IF;
    NEW.updated_at := now();
    RETURN NEW;
END
$$;

CREATE TRIGGER setup_state_guard BEFORE UPDATE OR DELETE ON core.setup_state
    FOR EACH ROW EXECUTE FUNCTION core.setup_state_guard();
-- Cấp mã, mỗi lần nhập sai và lần hoàn tất đều có dòng nhật ký (ADR 0009).
SELECT core.audit_attach('core.setup_state', 'root_tenant_id');

-- Trạng thái cho trang /setup trước khi nhập mã: none (bản cài không có bước thiết lập), open, done.
CREATE FUNCTION core.setup_status() RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
    SELECT coalesce((SELECT CASE WHEN completed_at IS NULL THEN 'open' ELSE 'done' END FROM core.setup_state), 'none')
$$;

-- Kiểm một mã: ok, wrong (đã tính một lần sai), expired, locked (đang khóa tạm), done, none, kèm số lần sai còn lại
-- trước lần khóa tạm sau và số giây còn khóa. Cứ đủ attempts_per_lock lần sai thì khóa tạm 1, 2, 4... phút, trần 30
-- phút; trong lúc khóa, kể cả mã đúng cũng bị từ chối và không tính thêm lần sai. Mã khoảng 99 bit nên khóa tạm đủ
-- chặn đoán mò, còn khóa vĩnh viễn thì cho người lạ chặn /setup bằng vài lần gửi mã sai. Gọi ngoài giao dịch dài để
-- lần sai được ghi ngay; NOWAIT để lần kiểm gửi trong lúc một lần hoàn tất đang giữ dòng nhận lỗi lock_not_available
-- (workflow-api trả 409) thay vì chờ.
CREATE FUNCTION core.setup_check(hash text)
RETURNS TABLE (outcome text, attempts_left integer, retry_after integer)
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE
    s core.setup_state;
BEGIN
    SELECT * INTO s FROM core.setup_state FOR UPDATE NOWAIT;
    IF NOT FOUND THEN
        RETURN QUERY SELECT 'none', 0, 0;
    ELSIF s.completed_at IS NOT NULL THEN
        RETURN QUERY SELECT 'done', 0, 0;
    ELSIF s.expires_at <= now() THEN
        RETURN QUERY SELECT 'expired', 0, 0;
    ELSIF s.locked_until > now() THEN
        RETURN QUERY SELECT 'locked', 0, ceil(extract(epoch FROM s.locked_until - now()))::integer;
    ELSIF s.code_hash IS DISTINCT FROM hash THEN
        UPDATE core.setup_state SET failed_attempts = failed_attempts + 1,
            locked_until = CASE WHEN (failed_attempts + 1) % attempts_per_lock = 0
                THEN now() + make_interval(mins => least(30,
                    power(2, least((failed_attempts + 1) / attempts_per_lock - 1, 5))::integer))
                ELSE locked_until END
        RETURNING * INTO s;
        IF s.locked_until > now() THEN
            RETURN QUERY SELECT 'locked', 0, ceil(extract(epoch FROM s.locked_until - now()))::integer;
        ELSE
            RETURN QUERY SELECT 'wrong', s.attempts_per_lock - s.failed_attempts % s.attempts_per_lock, 0;
        END IF;
    ELSE
        RETURN QUERY SELECT 'ok', s.attempts_per_lock - s.failed_attempts % s.attempts_per_lock, 0;
    END IF;
END
$$;

-- Mở lần hoàn tất: giữ dòng tới hết giao dịch của người gọi (NOWAIT: lần gửi thứ hai nhận lock_not_available) và kiểm
-- lại mọi điều kiện, không tính lần sai (setup_check đã tính). Trả tenant gốc khi ok, NULL kèm lý do khi không.
CREATE FUNCTION core.setup_begin(hash text) RETURNS TABLE (outcome text, root_tenant_id text)
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE
    s core.setup_state;
BEGIN
    SELECT * INTO s FROM core.setup_state FOR UPDATE NOWAIT;
    IF NOT FOUND THEN
        RETURN QUERY SELECT 'none', NULL::text;
    ELSIF s.completed_at IS NOT NULL THEN
        RETURN QUERY SELECT 'done', NULL::text;
    ELSIF s.expires_at <= now() THEN
        RETURN QUERY SELECT 'expired', NULL::text;
    ELSIF s.locked_until > now() THEN
        RETURN QUERY SELECT 'locked', NULL::text;
    ELSIF s.code_hash IS DISTINCT FROM hash THEN
        RETURN QUERY SELECT 'wrong', NULL::text;
    ELSE
        RETURN QUERY SELECT 'ok', s.root_tenant_id;
    END IF;
END
$$;

-- Đóng lần hoàn tất trong cùng giao dịch với setup_begin: đặt tên hiển thị của tenant gốc (id giữ nguyên), xóa mã,
-- ghi lúc xong. Kiểm lại mã và trạng thái, nên gọi riêng (không qua setup_begin) cũng không khóa nhầm bản cài.
CREATE FUNCTION core.setup_finish(hash text, org_name text, admin_username text) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE
    s core.setup_state;
BEGIN
    SELECT * INTO s FROM core.setup_state FOR UPDATE;
    IF NOT FOUND OR s.completed_at IS NOT NULL OR s.locked_until > now() OR s.expires_at <= now()
       OR s.code_hash IS DISTINCT FROM hash THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', MESSAGE =
            'Bản cài không còn chờ thiết lập bằng mã này (ADR 0109)';
    END IF;
    IF org_name IS NULL OR org_name !~ '\S' OR length(org_name) > 100 THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', MESSAGE = 'Tên org dài 1 đến 100 ký tự';
    END IF;
    UPDATE core.tenants SET name = org_name WHERE id = s.root_tenant_id;
    UPDATE core.setup_state SET completed_at = now(), completed_by = admin_username, code_hash = NULL,
        expires_at = NULL;
    RETURN s.root_tenant_id;
END
$$;

REVOKE ALL ON FUNCTION core.setup_status(), core.setup_check(text), core.setup_begin(text),
    core.setup_finish(text, text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION core.setup_status(), core.setup_check(text), core.setup_begin(text),
    core.setup_finish(text, text, text) TO workflow_api;

-- migrate:down
DROP FUNCTION core.setup_finish(text, text, text);
DROP FUNCTION core.setup_begin(text);
DROP FUNCTION core.setup_check(text);
DROP FUNCTION core.setup_status();
SELECT core.audit_detach('core.setup_state');
DROP TABLE core.setup_state;
DROP FUNCTION core.setup_state_guard();
