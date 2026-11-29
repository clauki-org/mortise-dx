-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Nhật ký đổi cách đăng nhập của đơn vị trên trang "Đăng nhập" (ADR 0079). workflow-api thêm một dòng sau mỗi lần
-- đổi vai trò của group trên Keycloak: ai đổi, đơn vị nào, chính sách trước và sau, lúc nào. Quản trị org đọc các dòng
-- của org mình qua GET /v1/workflow/login-policies (lọc theo root_tenant_id); không vai trò Hasura nào đọc bảng này.
-- Đổi bằng `make tenant-login` hay trên trang quản trị Keycloak không đi qua đây nên không có dòng.

-- migrate:up
-- Không đặt khóa ngoại tới core.tenants, như core.audit_log: bảng chỉ thêm, và xóa tenant thì dấu vết vẫn phải còn.
CREATE TABLE core.login_policy_changes (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tenant_id      text NOT NULL,
    -- Tenant gốc của người đổi lúc đổi: dòng thuộc org đó, kể cả khi sau này đơn vị đổi cha.
    root_tenant_id text NOT NULL,
    -- sub và tên đăng nhập trong token của người đổi.
    actor          text NOT NULL,
    actor_name     text NOT NULL,
    otp_before     text NOT NULL CHECK (otp_before IN ('all', 'approvers')),
    otp_after      text NOT NULL CHECK (otp_after IN ('all', 'approvers')),
    passkey_before boolean NOT NULL,
    passkey_after  boolean NOT NULL,
    changed_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX login_policy_changes_root ON core.login_policy_changes (root_tenant_id, changed_at DESC);

-- Chỉ thêm: sửa hay xóa dòng là xóa dấu vết của một lần đổi cách đăng nhập.
CREATE TRIGGER login_policy_changes_append_only BEFORE UPDATE OR DELETE ON core.login_policy_changes
    FOR EACH ROW EXECUTE FUNCTION core.audit_refuse();
SELECT core.audit_attach('core.login_policy_changes');

GRANT SELECT, INSERT ON core.login_policy_changes TO workflow_api;

-- migrate:down
REVOKE SELECT, INSERT ON core.login_policy_changes FROM workflow_api;
SELECT core.audit_detach('core.login_policy_changes');
DROP TABLE core.login_policy_changes;
