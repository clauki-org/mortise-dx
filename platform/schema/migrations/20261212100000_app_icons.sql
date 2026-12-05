-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Ý nghĩa biểu tượng của gói (`icon` trong app.yaml) cho ô chuyển app (ADR 0078): mỗi gói một hình riêng, thay cho
-- hình của mục menu đầu tiên mà nhiều gói dùng chung. Chỉ gói đang bật ở tenant; không có tên, mô tả hay gói đã tắt.
-- View riêng thay vì thêm cột vào platform.apps_by_tenant: bỏ cột khỏi view đó phải dựng lại cả các view đọc nó.

-- migrate:up
CREATE VIEW platform.app_icons AS
SELECT b.tenant_id, a.app, a.icon
FROM platform.apps a
JOIN platform.apps_by_tenant b ON b.app = a.app AND b.enabled
WHERE a.icon IS NOT NULL;

-- migrate:down
DROP VIEW platform.app_icons;
