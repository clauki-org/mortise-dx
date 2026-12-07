-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Người thực hiện phiếu công việc là cán bộ của đơn vị: tài khoản đang mở trong danh bạ core.users (ADR 0097), không
-- giữ vai trò lãnh đạo (manager) hay quản trị (tenant_admin). Lãnh đạo lập và theo dõi phiếu, không nhận phiếu. Ô chọn
-- "Người thực hiện" đọc view dưới đây; trigger chặn cả lệnh ghi thẳng qua Hasura. Cột vẫn là tên hiển thị như trước,
-- và trigger chỉ xét khi người thực hiện đổi, nên phiếu cũ mang tên gõ tay vẫn sửa được các cột khác.

-- migrate:up
CREATE VIEW app_field_ops.work_order_assignees AS
SELECT u.tenant_id, u.display_name
FROM core.users u
WHERE u.enabled AND NOT (u.roles && ARRAY['manager', 'tenant_admin']::text[]);

CREATE FUNCTION app_field_ops.check_work_order_assignee() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
BEGIN
    IF NEW.assignee IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM app_field_ops.work_order_assignees a
        WHERE a.tenant_id = NEW.tenant_id AND a.display_name = NEW.assignee) THEN
        RAISE EXCEPTION 'Người thực hiện phải là cán bộ của đơn vị, không phải lãnh đạo hay quản trị: '
                        'chọn trong danh sách.'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER check_assignee_insert BEFORE INSERT ON app_field_ops.work_orders
    FOR EACH ROW EXECUTE FUNCTION app_field_ops.check_work_order_assignee();
CREATE TRIGGER check_assignee_update BEFORE UPDATE OF assignee ON app_field_ops.work_orders
    FOR EACH ROW WHEN (NEW.assignee IS DISTINCT FROM OLD.assignee)
    EXECUTE FUNCTION app_field_ops.check_work_order_assignee();

-- migrate:down
DROP TRIGGER check_assignee_update ON app_field_ops.work_orders;
DROP TRIGGER check_assignee_insert ON app_field_ops.work_orders;
DROP FUNCTION app_field_ops.check_work_order_assignee();
DROP VIEW app_field_ops.work_order_assignees;
