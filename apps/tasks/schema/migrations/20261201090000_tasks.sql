-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Migration đầu tiên của gói giao việc: lược đồ riêng, bảng việc và ba view (số cho bảng điều hành, việc quá hạn, việc
-- người xem đã nhận). Bảng theo dõi migration nằm ngoài lược đồ này (public.tasks_schema_migrations, ADR 0005). Gói
-- chỉ gồm khai báo (ADR 0022): nhật ký qua core.audit_attach (ADR 0009), cột sửa cuối qua platform.row_version_attach
-- (ADR 0067). Ai được nhận việc, ai được đặt "Xong" nằm ở quyền Hasura (hasura/tables.yaml); ở đây chỉ chặn điều mọi
-- vai trò đều phải theo.

-- migrate:up
CREATE SCHEMA app_tasks;

CREATE TABLE app_tasks.tasks (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       text NOT NULL REFERENCES core.tenants (id) ON DELETE RESTRICT,
    title           text NOT NULL CHECK (title <> '' AND length(title) <= 200),
    description     text CHECK (length(description) <= 4000),
    priority        text NOT NULL DEFAULT 'normal' CHECK (priority IN ('low', 'normal', 'high')),
    due_on          date,
    status          text NOT NULL DEFAULT 'todo'
                    CHECK (status IN ('todo', 'doing', 'review', 'done', 'cancelled')),
    -- sub và tên đăng nhập trong token của người thêm việc, do quyền thêm dòng đặt (set), trình duyệt không gửi.
    created_by      text NOT NULL CHECK (created_by <> ''),
    created_by_name text CHECK (length(created_by_name) <= 200),
    -- Người nhận cũng do token đặt khi cán bộ chuyển thẻ: gói không đọc được danh bạ tài khoản, nên không ai "giao
    -- cho" một người khác được. Tên không có ràng buộc khác rỗng: token thiếu preferred_username thì Hasura đặt "".
    assignee_id     text CHECK (assignee_id <> ''),
    assignee_name   text CHECK (length(assignee_name) <= 200),
    -- Chữ tự do trỏ tới việc liên quan (số hồ sơ, mã phiếu): gói không đọc bảng của gói khác.
    related_label   text CHECK (length(related_label) <= 200),
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    -- Việc đang làm, chờ xác nhận hay đã xong phải có người nhận. Không có ràng buộc này thì lãnh đạo (quyền sửa
    -- trạng thái không đặt người nhận) đưa được việc chưa ai nhận sang "Đang làm", và số "đang làm" không có ai làm.
    CONSTRAINT tasks_assignee_when_started CHECK (status IN ('todo', 'cancelled') OR assignee_id IS NOT NULL),
    -- Đích của quan hệ ghép từ view việc quá hạn.
    UNIQUE (tenant_id, id)
);

CREATE INDEX tasks_tenant_status ON app_tasks.tasks (tenant_id, status);
CREATE INDEX tasks_tenant_assignee ON app_tasks.tasks (tenant_id, assignee_id);

SELECT core.audit_attach('app_tasks.tasks');
SELECT platform.row_version_attach('app_tasks.tasks');

-- Việc quá hạn: còn mở (cần làm, đang làm, chờ xác nhận) mà hạn trước ngày hôm nay theo giờ của CSDL. Tính ở đây chứ
-- không ở điều kiện của danh mục, vì bool_exp của Hasura không so được với ngày hôm nay; danh mục đi qua quan hệ tới
-- view này. Việc không có hạn không bao giờ quá hạn.
CREATE VIEW app_tasks.overdue_tasks AS
SELECT t.id, t.tenant_id, t.title, t.status, t.due_on, t.assignee_name,
       (current_date - t.due_on)::integer AS days_overdue
FROM app_tasks.tasks t
WHERE t.status IN ('todo', 'doing', 'review') AND t.due_on < current_date;

-- Số việc của cả tenant, mỗi tenant một dòng kể cả khi chưa có việc nào, để thẻ số hiện 0 thay vì "chưa có dữ liệu".
-- Quá hạn đếm đúng các dòng của overdue_tasks, nên số trên thẻ bằng số dòng của danh sách mở từ thẻ.
CREATE VIEW app_tasks.task_summary AS
SELECT t.id AS tenant_id,
       count(k.id) FILTER (WHERE k.status = 'todo' AND k.assignee_id IS NULL)::integer AS unassigned_count,
       count(k.id) FILTER (WHERE k.status = 'doing')::integer AS doing_count,
       count(k.id) FILTER (WHERE k.status = 'review')::integer AS review_count,
       (SELECT count(*) FROM app_tasks.overdue_tasks o WHERE o.tenant_id = t.id)::integer AS overdue_count,
       count(k.id) FILTER (WHERE k.status = 'done')::integer AS done_count
FROM core.tenants t
LEFT JOIN app_tasks.tasks k ON k.tenant_id = t.id
GROUP BY t.id;

-- Việc đã có người nhận. View không lọc theo người: quyền Hasura của view lọc assignee_id theo sub trong token, nên
-- mỗi người chỉ đọc được việc của mình.
CREATE VIEW app_tasks.my_tasks AS
SELECT t.id, t.tenant_id, t.title, t.priority, t.due_on, t.status, t.assignee_id, t.related_label, t.updated_at
FROM app_tasks.tasks t
WHERE t.assignee_id IS NOT NULL;

-- migrate:down
DROP VIEW app_tasks.my_tasks;
DROP VIEW app_tasks.task_summary;
DROP VIEW app_tasks.overdue_tasks;
DROP TABLE app_tasks.tasks;
DROP SCHEMA app_tasks;
