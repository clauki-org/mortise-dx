-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Lịch sử trò chuyện của màn hình "Tạo ứng dụng bằng trợ lý" (ADR 0115, theo cách của ADR 0101): mỗi lần soạn có bản
-- nháp trả về một dòng, gồm tin quản trị đơn vị vừa gõ và nguyên phản hồi (lời trả lời, model.yaml, phần còn thiếu),
-- để mở lại cuộc trò chuyện cũ sau khi tải lại trang. Nhật ký bản nháp (platform.assistant_package_drafts) không đủ cho
-- việc này: nó không có mã cuộc trò chuyện, không có nội dung tệp. platform/services/assistant đọc, thêm và xóa bằng vai
-- trò CSDL `assistant`; mọi câu lệnh của dịch vụ lọc theo tenant và `sub` của token đã kiểm. Bảng không đăng ký với
-- Hasura: không ai đọc được cuộc trò chuyện của người khác qua GraphQL.
--
-- Không gắn nhật ký thay đổi (ADR 0009), như platform.assistant_conversation_turns: nhật ký giữ ảnh của dòng, nên dòng
-- đã quá hạn giữ vẫn còn ở đó. Lần soạn đã có dấu vết trong nhật ký bản nháp.

-- migrate:up
CREATE TABLE platform.assistant_draft_turns (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       text NOT NULL REFERENCES core.tenants (id) ON DELETE CASCADE,
    -- `sub` trong token của quản trị đơn vị.
    asked_by        text NOT NULL,
    -- Mã do giao diện sinh; không duy nhất một mình: hai người trùng mã vẫn là hai cuộc trò chuyện khác nhau.
    conversation_id uuid NOT NULL,
    asked_at        timestamptz NOT NULL DEFAULT now(),
    -- Tin vừa gõ, không gồm các tin trước: mở lại thì mỗi tin hiện đúng một lần.
    message         text NOT NULL,
    -- Phản hồi PackageDraft của contracts/assistant.openapi.json, đúng như đã trả cho giao diện.
    draft           jsonb NOT NULL
);

-- Đọc danh sách cuộc trò chuyện và các lượt của một cuộc của một người.
CREATE INDEX assistant_draft_turns_owner
    ON platform.assistant_draft_turns (tenant_id, asked_by, conversation_id, asked_at);
-- Xóa dòng quá hạn giữ.
CREATE INDEX assistant_draft_turns_asked_at ON platform.assistant_draft_turns (asked_at);

GRANT SELECT, INSERT, DELETE ON platform.assistant_draft_turns TO assistant;

-- migrate:down
REVOKE SELECT, INSERT, DELETE ON platform.assistant_draft_turns FROM assistant;
DROP TABLE platform.assistant_draft_turns;
