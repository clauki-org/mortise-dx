-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Trí nhớ hội thoại của trợ lý (ADR 0101): mỗi câu hỏi trong một cuộc hội thoại một dòng, gồm chữ người hỏi gõ và câu
-- đầy đủ đã đi qua bộ luật. Không có câu trả lời, dòng dữ liệu, phạm vi hay lựa chọn đã bấm: câu hỏi tiếp chỉ mượn chữ
-- của câu trước rồi được xét quyền như câu mới. platform/services/assistant đọc, thêm và xóa bằng vai trò CSDL
-- `assistant`; mọi câu lệnh của dịch vụ lọc theo tenant và `sub` của token đã kiểm. Bảng không đăng ký với Hasura: không
-- ai đọc được lịch sử của người khác qua GraphQL, kể cả quản trị đơn vị.
--
-- Không gắn nhật ký thay đổi (ADR 0009): nhật ký giữ ảnh của dòng, nên câu hỏi người dùng đã xóa hay đã quá hạn vẫn
-- còn ở đó. Câu hỏi đã có dấu vết trong nhật ký câu hỏi (platform.assistant_questions).

-- migrate:up
CREATE TABLE platform.assistant_conversation_turns (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       text NOT NULL REFERENCES core.tenants (id) ON DELETE CASCADE,
    -- `sub` trong token của người hỏi.
    asked_by        text NOT NULL,
    -- Mã do giao diện sinh; không duy nhất một mình: hai người trùng mã vẫn là hai cuộc hội thoại khác nhau.
    conversation_id uuid NOT NULL,
    asked_at        timestamptz NOT NULL DEFAULT now(),
    kind            text NOT NULL CHECK (kind IN ('documents', 'data')),
    app             text NOT NULL,
    question        text NOT NULL,
    -- Câu đầy đủ đã hỏi thay cho `question`; trống khi câu hỏi đứng được một mình.
    resolved        text
);

-- Đọc lượt trước của một cuộc hội thoại và danh sách cuộc hội thoại của một người.
CREATE INDEX assistant_conversation_turns_owner
    ON platform.assistant_conversation_turns (tenant_id, asked_by, conversation_id, asked_at);
-- Xóa dòng quá hạn giữ.
CREATE INDEX assistant_conversation_turns_asked_at ON platform.assistant_conversation_turns (asked_at);

GRANT SELECT, INSERT, DELETE ON platform.assistant_conversation_turns TO assistant;

-- migrate:down
REVOKE SELECT, INSERT, DELETE ON platform.assistant_conversation_turns FROM assistant;
DROP TABLE platform.assistant_conversation_turns;
