-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Ai chưa xác nhận đã đọc một tin phải đọc (ADR 0097): mọi tài khoản đang mở của đơn vị trong danh bạ core.users của
-- lõi, trừ người đã có dòng xác nhận. Danh bạ chỉ có tài khoản Keycloak đã đồng bộ (`make users-sync`, trang "Người
-- dùng"); tài khoản đã khóa không tính, vì người nghỉ không còn đọc được tin.

-- migrate:up
CREATE VIEW app_bulletin.post_unread AS
SELECT p.tenant_id, p.id AS post_id, u.sub AS user_id, u.username, u.display_name
FROM app_bulletin.posts p
JOIN core.users u ON u.tenant_id = p.tenant_id AND u.enabled
WHERE p.must_ack
  AND NOT EXISTS (
      SELECT 1 FROM app_bulletin.acknowledgements a
      WHERE a.tenant_id = p.tenant_id AND a.post_id = p.id AND a.user_id = u.sub
  );

-- migrate:down
DROP VIEW app_bulletin.post_unread;
