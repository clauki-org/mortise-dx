-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Người thực hiện phiếu công việc là cán bộ của đơn vị: tài khoản đang mở trong danh bạ core.users (ADR 0097), không
-- giữ vai trò lãnh đạo (manager) hay quản trị (tenant_admin). Lãnh đạo lập và theo dõi phiếu, không nhận phiếu. Ô chọn
-- "Người thực hiện" đọc view dưới đây. Gói chỉ gồm tệp khai báo (ADR 0022) nên không có trigger chặn lệnh ghi thẳng
-- qua Hasura; cột vẫn là tên hiển thị như trước, phiếu cũ mang tên gõ tay vẫn sửa được.

-- migrate:up
CREATE VIEW app_field_ops.work_order_assignees AS
SELECT u.tenant_id, u.display_name
FROM core.users u
WHERE u.enabled AND NOT (u.roles && ARRAY['manager', 'tenant_admin']::text[]);

-- migrate:down
DROP VIEW app_field_ops.work_order_assignees;
