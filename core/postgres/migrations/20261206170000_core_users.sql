-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Danh bạ người dùng theo đơn vị và nhật ký quản lý tài khoản (ADR 0097). Keycloak là nguồn gốc của tài khoản;
-- core.users là bản sao đọc được qua Hasura để gói hiện tên người và biết ai chưa làm gì. workflow-api ghi danh bạ sau
-- mỗi lần sửa trên trang "Người dùng" và khi chạy `make users-sync` (seed chạy lệnh đó); sửa thẳng trên trang quản trị
-- Keycloak chỉ vào danh bạ ở lần đồng bộ sau.

-- migrate:up
-- Không có cột email hay số điện thoại: danh bạ cho người cùng đơn vị đọc, chỉ cần tên và vai trò. Không đặt khóa ngoại
-- tới core.tenants: group trên Keycloak có thể có trước dòng tenant (seed tạo tài khoản trước), và lần đồng bộ sau sửa.
CREATE TABLE core.users (
    -- sub của token, id của tài khoản trên Keycloak.
    sub          text PRIMARY KEY,
    tenant_id    text NOT NULL,
    username     text NOT NULL,
    display_name text NOT NULL,
    -- Vai trò realm hiệu lực (gồm vai trò gộp và của group), như realm_access.roles của token.
    roles        text[] NOT NULL DEFAULT '{}',
    -- Vai trò client otp_required gán riêng cho tài khoản (ADR 0011); người duyệt nhập OTP qua manager dù cột này false.
    otp_required boolean NOT NULL DEFAULT false,
    enabled      boolean NOT NULL,
    updated_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX users_tenant ON core.users (tenant_id, username);
SELECT core.audit_attach('core.users');

-- Mỗi lần quản trị đơn vị sửa một tài khoản trên trang "Người dùng": ai sửa, tài khoản nào, việc gì, trước và sau. Không
-- có mật khẩu: lần đặt mật khẩu tạm chỉ ghi là đã đặt.
CREATE TABLE core.user_admin_changes (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id   text NOT NULL,
    -- sub và tên đăng nhập trong token của người sửa.
    actor       text NOT NULL,
    actor_name  text NOT NULL,
    target      text NOT NULL,
    target_name text NOT NULL,
    action      text NOT NULL CHECK (action IN ('create', 'roles', 'enable', 'disable', 'reset_password')),
    before      jsonb,
    after       jsonb,
    changed_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX user_admin_changes_tenant ON core.user_admin_changes (tenant_id, changed_at DESC);
-- Chỉ thêm: sửa hay xóa dòng là xóa dấu vết của một lần cấp quyền.
CREATE TRIGGER user_admin_changes_append_only BEFORE UPDATE OR DELETE ON core.user_admin_changes
    FOR EACH ROW EXECUTE FUNCTION core.audit_refuse();
SELECT core.audit_attach('core.user_admin_changes');

GRANT SELECT, INSERT, UPDATE, DELETE ON core.users TO workflow_api;
GRANT SELECT, INSERT ON core.user_admin_changes TO workflow_api;

-- migrate:down
REVOKE SELECT, INSERT ON core.user_admin_changes FROM workflow_api;
REVOKE SELECT, INSERT, UPDATE, DELETE ON core.users FROM workflow_api;
SELECT core.audit_detach('core.user_admin_changes');
DROP TABLE core.user_admin_changes;
SELECT core.audit_detach('core.users');
DROP TABLE core.users;
