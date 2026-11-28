-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Migration đầu tiên của gói bảng tin nội bộ: lược đồ riêng, tin đăng và lượt xác nhận đã đọc. Bảng theo dõi migration
-- nằm ngoài lược đồ này (public.bulletin_schema_migrations, ADR 0005). Gói chỉ gồm khai báo (ADR 0022), nên mọi luật
-- dưới đây là ràng buộc của bảng, không có trigger riêng: nhật ký qua core.audit_attach (ADR 0009), cột sửa cuối qua
-- platform.row_version_attach (ADR 0067).

-- migrate:up
CREATE SCHEMA app_bulletin;

CREATE TABLE app_bulletin.posts (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   text NOT NULL REFERENCES core.tenants (id) ON DELETE RESTRICT,
    title       text NOT NULL CHECK (btrim(title) <> '' AND length(title) <= 200),
    body        text NOT NULL CHECK (btrim(body) <> '' AND length(body) <= 10000),
    category    text NOT NULL CHECK (category IN ('announcement', 'schedule', 'handbook')),
    event_on    date,
    must_ack    boolean NOT NULL DEFAULT false,
    expires_on  date,
    -- sub và tên đăng nhập trong token của người đăng, do quyền thêm dòng đặt (set); trình duyệt không gửi.
    created_by  text NOT NULL CHECK (created_by <> ''),
    author_name text NOT NULL CHECK (length(author_name) <= 200),
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now(),
    -- Tin hết hạn trước ngày diễn ra là nhập nhầm: lịch hiện một sự kiện mà danh sách "Tin cần đọc" đã bỏ.
    CHECK (expires_on IS NULL OR event_on IS NULL OR expires_on >= event_on),
    -- Đích của khóa ngoại từ bảng xác nhận: kèm must_ack để CSDL tự chặn xác nhận tin không phải đọc.
    UNIQUE (tenant_id, id, must_ack)
);

-- Mỗi dòng là một người xác nhận đã đọc một tin. Không có cột "chưa đọc": gói không có danh bạ người dùng, nên chỉ biết
-- ai đã xác nhận, không biết ai còn thiếu.
CREATE TABLE app_bulletin.acknowledgements (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id  text NOT NULL,
    post_id    uuid NOT NULL,
    -- Hằng true, không vai trò nào ghi được cột này; nằm trong khóa ngoại để chỉ trỏ được tới tin có must_ack = true.
    -- Bỏ cột thì chặn "chỉ tin phải đọc" chỉ còn ở quyền Hasura, lệnh ghi qua đường khác lọt.
    must_ack   boolean NOT NULL DEFAULT true CHECK (must_ack),
    -- sub và tên đăng nhập trong token, do quyền thêm dòng đặt (set): không ai xác nhận hộ người khác. Tên rỗng khi
    -- token không có preferred_username (Hasura đặt mặc định chuỗi rỗng), nên không chặn chuỗi rỗng.
    user_id    text NOT NULL CHECK (user_id <> ''),
    user_name  text NOT NULL CHECK (length(user_name) <= 200),
    -- Ô đánh dấu bắt buộc của biểu mẫu: lệnh gửi false bị từ chối thay vì thành một lượt xác nhận giả.
    confirmed  boolean NOT NULL CHECK (confirmed),
    created_at timestamptz NOT NULL DEFAULT now(),
    -- Khóa ngoại ghép kèm tenant_id: không xác nhận được tin của tenant khác. Bỏ dấu phải đọc của một tin đã có người
    -- xác nhận thì bị từ chối (NO ACTION), vì lượt xác nhận đó sẽ thành của một tin không cần đọc. Xóa tin kéo theo
    -- lượt xác nhận; nhật ký giữ dòng đã xóa.
    FOREIGN KEY (tenant_id, post_id, must_ack)
        REFERENCES app_bulletin.posts (tenant_id, id, must_ack) ON DELETE CASCADE,
    -- Mỗi người xác nhận một tin đúng một lần.
    UNIQUE (tenant_id, post_id, user_id)
);

SELECT core.audit_attach('app_bulletin.posts');
SELECT core.audit_attach('app_bulletin.acknowledgements');
SELECT platform.row_version_attach('app_bulletin.posts');

-- migrate:down
DROP SCHEMA app_bulletin CASCADE;
