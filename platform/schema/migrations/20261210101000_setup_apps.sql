-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Phần gói của trang thiết lập lần đầu (ADR 0109): đọc gói đã cài và bật, tắt gói cho tenant gốc của bản cài đang chờ
-- thiết lập (core.setup_state, migration 20261210100000_core_setup.sql của lõi). Nằm ở Tầng 2 vì platform.apps và
-- platform.app_states (ADR 0065) thuộc lược đồ này, mà migration của lõi chạy trước khi lược đồ có. workflow_api chỉ
-- gọi hai hàm, không có quyền trên hai bảng: hàm chỉ chạy khi bản cài còn chờ thiết lập, và ghi qua trigger
-- app_states_guard như trang "Ứng dụng".

-- migrate:up
-- Mọi gói đã cài, kèm trạng thái hiện tại ở tenant gốc; rỗng khi bản cài không chờ thiết lập.
CREATE FUNCTION platform.setup_apps()
RETURNS TABLE (app text, name text, description text, requires text[], enabled boolean)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog
AS $$
    SELECT a.app, a.name, a.description, a.requires, platform.app_enabled(s.root_tenant_id, a.app)
    FROM core.setup_state s
    CROSS JOIN platform.apps a
    WHERE s.completed_at IS NULL
    ORDER BY a.name, a.app
$$;

-- Bật hay tắt một gói ở tenant gốc của lần thiết lập. workflow-api gọi trong giao dịch hoàn tất, sau core.setup_begin,
-- theo thứ tự gói cần trước khi bật, ngược lại khi tắt; trigger app_states_guard vẫn từ chối thứ tự sai.
CREATE FUNCTION platform.setup_app_state(package text, on_off boolean) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE
    root text;
BEGIN
    SELECT s.root_tenant_id INTO root FROM core.setup_state s WHERE s.completed_at IS NULL;
    IF root IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = 'check_violation', MESSAGE =
            'Bản cài không chờ thiết lập: bật, tắt gói trên trang "Ứng dụng" (ADR 0109)';
    END IF;
    INSERT INTO platform.app_states (root_tenant_id, app, enabled) VALUES (root, package, on_off)
    ON CONFLICT (root_tenant_id, app) DO UPDATE SET enabled = EXCLUDED.enabled;
END
$$;

REVOKE ALL ON FUNCTION platform.setup_apps(), platform.setup_app_state(text, boolean) FROM PUBLIC;
GRANT USAGE ON SCHEMA platform TO workflow_api;
GRANT EXECUTE ON FUNCTION platform.setup_apps(), platform.setup_app_state(text, boolean) TO workflow_api;

-- migrate:down
DROP FUNCTION platform.setup_app_state(text, boolean);
DROP FUNCTION platform.setup_apps();
