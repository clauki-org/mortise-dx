-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Thông báo trong ứng dụng (ADR 0073). workflow-api ghi một dòng cho từng người nhận khi có việc mới cho họ, khi việc
-- sắp quá hạn, khi hồ sơ của người lập sang bước mới hay kết thúc. Giao diện đọc và nhận dòng mới qua GraphQL
-- subscription của Hasura (core/hasura/tables.yaml): mỗi người chỉ thấy dòng của chính mình trong tenant của mình, và
-- chỉ đánh dấu được đã đọc. Dòng chỉ mang tên bước hay kết quả và mã việc, mã hồ sơ, không mang ý kiến, quyết định hay
-- người xử lý (như trang theo dõi hồ sơ, ADR 0032).

-- migrate:up
-- Không đặt khóa ngoại tới core.tenants, như core.audit_log: thông báo là bản sao của sự việc đã xảy ra ở Flowable,
-- không phải dữ liệu gốc của tenant.
CREATE TABLE core.notifications (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    -- Tenant của người nhận, không phải của hồ sơ: bước thuộc thẩm quyền tenant cha (ADR 0029) báo cho người của
    -- tenant cha, và quyền Hasura lọc theo tenant trong token của người nhận.
    tenant_id  text NOT NULL,
    -- sub của người nhận trong token.
    recipient  text NOT NULL,
    -- task: việc mới; due: việc sắp quá hạn; step: hồ sơ của người lập sang bước mới; ended: hồ sơ kết thúc.
    kind       text NOT NULL CHECK (kind IN ('task', 'due', 'step', 'ended')),
    process    text NOT NULL,
    case_id    text NOT NULL,
    -- Việc để mở khi bấm; NULL với thông báo hồ sơ kết thúc.
    task_id    text,
    title      text NOT NULL CHECK (length(title) BETWEEN 1 AND 300),
    -- Một sự việc, một người nhận, một dòng: lần quét định kỳ và lần quét ngay sau khi gọi API có thể chạy cùng lúc,
    -- hay workflow-api khởi động lại và quét lại; trùng khóa thì bỏ qua, người nhận không thấy hai dòng.
    event_key  text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now(),
    read_at    timestamptz
);
-- Chuông đọc dòng mới nhất của một người và đếm dòng chưa đọc.
CREATE INDEX notifications_recipient ON core.notifications (tenant_id, recipient, created_at DESC);

-- Người nhận chỉ đánh dấu đã đọc một lần, vào lúc máy chủ ghi; giá trị trình duyệt gửi bị bỏ qua. Cho đặt tùy ý thì
-- người nhận ghi được thời điểm đọc giả vào nhật ký, hay làm dòng đã đọc thành chưa đọc. Hasura chỉ cho sửa read_at,
-- trigger giữ nguyên các cột khác để lỡ quyền bị mở rộng thì nội dung thông báo vẫn không đổi.
CREATE FUNCTION core.notifications_read_once() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
BEGIN
    IF (NEW.id, NEW.tenant_id, NEW.recipient, NEW.kind, NEW.process, NEW.case_id, NEW.task_id, NEW.title,
        NEW.event_key, NEW.created_at)
       IS DISTINCT FROM
       (OLD.id, OLD.tenant_id, OLD.recipient, OLD.kind, OLD.process, OLD.case_id, OLD.task_id, OLD.title,
        OLD.event_key, OLD.created_at) THEN
        RAISE EXCEPTION 'chỉ đánh dấu được thông báo đã đọc';
    END IF;
    NEW.read_at := coalesce(OLD.read_at, now());
    RETURN NEW;
END
$$;

CREATE TRIGGER notifications_read_once BEFORE UPDATE ON core.notifications
    FOR EACH ROW EXECUTE FUNCTION core.notifications_read_once();

-- read_at do người dùng đổi qua Hasura, nên bảng gắn nhật ký (AGENTS.md, ADR 0009): ai đánh dấu đã đọc, lúc nào.
SELECT core.audit_attach('core.notifications');

-- workflow-api chỉ thêm dòng; ON CONFLICT DO NOTHING cần quyền SELECT trên cột của khóa trùng.
GRANT SELECT (event_key), INSERT ON core.notifications TO workflow_api;

-- migrate:down
REVOKE SELECT (event_key), INSERT ON core.notifications FROM workflow_api;
SELECT core.audit_detach('core.notifications');
DROP TABLE core.notifications;
DROP FUNCTION core.notifications_read_once();
