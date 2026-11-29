-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Gói khai giữ dữ liệu cần bảo vệ (`protected_data` trong app.yaml, ADR 0079). Bộ cài gói (scripts/app-deploy.py) ghi;
-- trang "Đăng nhập" của quản trị org đọc qua platform.apps_by_tenant để phần tư vấn biết org đang bật gói như vậy.
-- Gói cài trước migration này giữ false cho tới khi cài lại.

-- migrate:up
ALTER TABLE platform.apps ADD COLUMN protected_data boolean NOT NULL DEFAULT false;

-- Thêm cột ở cuối, nên CREATE OR REPLACE giữ được quyền Hasura đang trỏ vào view.
CREATE OR REPLACE VIEW platform.apps_by_tenant AS
SELECT r.tenant_id, r.root_tenant_id, a.app, a.name, a.description, a.requires,
       coalesce(s.enabled, true) AS enabled, a.protected_data
FROM platform.tenant_roots r
CROSS JOIN platform.apps a
LEFT JOIN platform.app_states s ON s.root_tenant_id = r.root_tenant_id AND s.app = a.app;

-- migrate:down
-- Bỏ cột khỏi view phải dựng lại view: CREATE OR REPLACE không bỏ được cột.
DROP VIEW platform.apps_by_tenant;
CREATE VIEW platform.apps_by_tenant AS
SELECT r.tenant_id, r.root_tenant_id, a.app, a.name, a.description, a.requires,
       coalesce(s.enabled, true) AS enabled
FROM platform.tenant_roots r
CROSS JOIN platform.apps a
LEFT JOIN platform.app_states s ON s.root_tenant_id = r.root_tenant_id AND s.app = a.app;
ALTER TABLE platform.apps DROP COLUMN protected_data;
