-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Kênh ngoài ứng dụng của thông báo (ADR 0085): email và Web Push, mỗi người tự chọn. workflow-api ghi cả ba bảng:
-- lựa chọn và đăng ký đẩy qua route của người dùng (lọc theo tenant và sub trong token), hàng đợi gửi trong cùng câu
-- lệnh thêm thông báo (core.notifications, ADR 0073). Luồng gửi của workflow-api đọc hàng đợi, gửi, thử lại khi lỗi.
-- Không bảng nào đăng ký với Hasura: trình duyệt chỉ đi qua route của workflow-api.

-- migrate:up
CREATE TABLE core.notification_settings (
    tenant_id     text NOT NULL,
    -- sub của người dùng trong token.
    recipient     text NOT NULL,
    -- Địa chỉ lấy từ claim `email` của token khi claim `email_verified` là true; không nhận địa chỉ trình duyệt gửi.
    -- NULL khi tài khoản chưa có địa chỉ đã xác minh.
    email_address text CHECK (length(email_address) BETWEEN 3 AND 254),
    -- NULL là người dùng chưa chọn: có địa chỉ thì gửi, không có thì không.
    email_enabled boolean,
    updated_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, recipient)
);
SELECT core.audit_attach('core.notification_settings');

-- Một đăng ký đẩy thuộc một trình duyệt trên một thiết bị. endpoint duy nhất trên toàn bảng: người sau đăng nhập trên
-- cùng trình duyệt và bật đẩy thì dòng chuyển sang người đó, người trước không nhận thông báo của mình trên máy người
-- khác nữa.
CREATE TABLE core.push_subscriptions (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id  text NOT NULL,
    recipient  text NOT NULL,
    endpoint   text NOT NULL UNIQUE CHECK (length(endpoint) BETWEEN 1 AND 1000),
    -- Khóa công khai P-256 và bí mật xác thực của trình duyệt (RFC 8291), base64url.
    p256dh     text NOT NULL CHECK (length(p256dh) BETWEEN 80 AND 100),
    auth       text NOT NULL CHECK (length(auth) BETWEEN 16 AND 32),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX push_subscriptions_recipient ON core.push_subscriptions (tenant_id, recipient);
SELECT core.audit_attach('core.push_subscriptions');

-- Hàng đợi gửi. Lần quét chỉ thêm dòng ở đây, luồng gửi làm phần chậm (SMTP, dịch vụ đẩy), nên máy chủ thư chậm
-- không làm chậm thông báo trong ứng dụng. Không gắn nhật ký: người dùng không sửa được bảng này.
CREATE TABLE core.notification_outbox (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    notification_id uuid NOT NULL REFERENCES core.notifications (id) ON DELETE CASCADE,
    channel         text NOT NULL CHECK (channel IN ('email', 'push')),
    -- Trình duyệt nhận với kênh push; xóa đăng ký thì bỏ luôn việc gửi tới nó.
    subscription_id uuid REFERENCES core.push_subscriptions (id) ON DELETE CASCADE,
    attempts        integer NOT NULL DEFAULT 0,
    next_at         timestamptz NOT NULL DEFAULT now(),
    sent_at         timestamptz,
    -- Hết lượt thử hay không gửi được nữa (không có địa chỉ, người dùng tắt kênh trước lúc gửi).
    dropped_at      timestamptz,
    last_error      text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    CHECK ((channel = 'push') = (subscription_id IS NOT NULL)),
    -- Một thông báo, một kênh, một nơi nhận: chặn gửi hai lần nếu cùng thông báo được xếp lại. NULLS NOT DISTINCT để
    -- hai dòng email (không có trình duyệt) của cùng thông báo cũng tính là trùng.
    UNIQUE NULLS NOT DISTINCT (notification_id, channel, subscription_id)
);
CREATE INDEX notification_outbox_due ON core.notification_outbox (next_at)
    WHERE sent_at IS NULL AND dropped_at IS NULL;

GRANT SELECT, INSERT, UPDATE ON core.notification_settings TO workflow_api;
GRANT SELECT, INSERT, UPDATE, DELETE ON core.push_subscriptions TO workflow_api;
GRANT SELECT, INSERT, UPDATE ON core.notification_outbox TO workflow_api;
-- Thêm thông báo rồi xếp hàng trong một câu (INSERT ... RETURNING) cần đọc các cột trả về; luồng gửi đọc câu và
-- loại của thông báo để dựng thư.
GRANT SELECT (id, tenant_id, recipient, kind, title) ON core.notifications TO workflow_api;

-- migrate:down
REVOKE SELECT (id, tenant_id, recipient, kind, title) ON core.notifications FROM workflow_api;
DROP TABLE core.notification_outbox;
SELECT core.audit_detach('core.push_subscriptions');
DROP TABLE core.push_subscriptions;
SELECT core.audit_detach('core.notification_settings');
DROP TABLE core.notification_settings;
