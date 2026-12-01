-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Nhật ký của trình thiết kế quy trình (ADR 0102). workflow-api thêm một dòng sau mỗi lần quản trị org lưu (deploy
-- phiên bản mới) hay trả về bản của gói: ai, quy trình nào, từ phiên bản nào, deployment nào, các đơn vị đã nhận và lỗi
-- nếu hỏng giữa chừng. Quản trị org đọc dòng của org mình qua GET /v1/workflow/process-designs/{key}; không vai trò
-- Hasura nào đọc bảng này. Deploy bằng bộ cài gói (`make app-install`) không đi qua đây.

-- migrate:up
-- Không đặt khóa ngoại tới core.tenants, như core.login_policy_changes: bảng chỉ thêm, xóa tenant thì dấu vết còn.
CREATE TABLE core.process_designs (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    root_tenant_id text NOT NULL,
    process        text NOT NULL,
    action         text NOT NULL CHECK (action IN ('deploy', 'restore')),
    -- sub và tên đăng nhập trong token của người lưu.
    actor          text NOT NULL,
    actor_name     text NOT NULL,
    -- Phiên bản ở tenant gốc lúc người lưu mở trang.
    from_version   integer NOT NULL,
    deployment     text NOT NULL,
    tenants        text[] NOT NULL,
    failed         text,
    -- Danh sách bước đã lưu (trống khi trả về bản của gói): đọc lại được quy trình mà không cần Flowable.
    design         jsonb,
    created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX process_designs_root ON core.process_designs (root_tenant_id, process, created_at DESC);

-- Chỉ thêm: sửa hay xóa dòng là xóa dấu vết của một lần đổi quy trình.
CREATE TRIGGER process_designs_append_only BEFORE UPDATE OR DELETE ON core.process_designs
    FOR EACH ROW EXECUTE FUNCTION core.audit_refuse();
SELECT core.audit_attach('core.process_designs');

GRANT SELECT, INSERT ON core.process_designs TO workflow_api;
-- Bước mới đọc bảng phân cấp cần dòng gốc ở mọi đơn vị, không thì hồ sơ không mở được (ADR 0028); workflow-api chỉ
-- thêm dòng còn thiếu, không sửa dòng tenant cha đã chỉnh.
GRANT INSERT ON core.step_authorities TO workflow_api;

-- migrate:down
REVOKE INSERT ON core.step_authorities FROM workflow_api;
REVOKE SELECT, INSERT ON core.process_designs FROM workflow_api;
SELECT core.audit_detach('core.process_designs');
DROP TABLE core.process_designs;
