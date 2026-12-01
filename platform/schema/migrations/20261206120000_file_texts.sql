-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Chữ nhận dạng (OCR) của ảnh và PDF scan đã tải lên (ADR 0092). Mỗi tệp của core.files có nhiều nhất một dòng; dịch
-- vụ ocr (platform/services/ocr, profile `ocr`) thêm dòng khi nhận tệp từ hàng chờ và ghi kết quả bằng vai trò CSDL
-- `ocr` (core/postgres/roles.sh tạo). Tenant và tên chép từ dòng của tệp. Người dùng đọc qua GraphQL, lọc theo tenant
-- trong token (platform/schema/hasura/tables.yaml); trợ lý hỏi văn bản tìm trong chữ này bằng chính token người hỏi.

-- migrate:up
CREATE TABLE platform.file_texts (
    file_id    uuid PRIMARY KEY REFERENCES core.files (id) ON DELETE CASCADE,
    tenant_id  text NOT NULL REFERENCES core.tenants (id) ON DELETE CASCADE,
    -- Tên tệp lúc tải lên, làm tên văn bản trong câu trích của trợ lý.
    name       text NOT NULL,
    -- working: đang nhận dạng; done: có chữ; skipped: không phải ảnh hay PDF, hay không thấy chữ; failed: lỗi, kèm lý do.
    status     text NOT NULL CHECK (status IN ('working', 'done', 'skipped', 'failed')),
    -- Chữ từng trang theo thứ tự, mỗi phần tử là một chuỗi; các đoạn trong trang cách nhau bằng một dòng trống.
    pages      jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(pages) = 'array'),
    -- Động cơ và bản đã nhận dạng, ví dụ "tesseract 5.5.0 (vie)".
    engine     text,
    -- Lý do khi skipped hay failed; ghi chú khi done mà chỉ lưu một phần (giới hạn trang, ký tự).
    reason     text,
    attempts   integer NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (status <> 'done' OR jsonb_array_length(pages) > 0)
);

CREATE INDEX file_texts_tenant ON platform.file_texts (tenant_id);
CREATE INDEX file_texts_working ON platform.file_texts (updated_at) WHERE status = 'working';

-- Chữ nhận dạng là căn cứ mà trợ lý trích, nên mọi lần ghi có nhật ký (ADR 0009).
SELECT core.audit_attach('platform.file_texts');

-- Dịch vụ ocr chỉ đọc các cột cần để chọn tệp, không đọc băm hay người tải; không xóa dòng kết quả.
GRANT USAGE ON SCHEMA core TO ocr;
GRANT SELECT (id, tenant_id, name, content_type, status, created_at) ON core.files TO ocr;
GRANT USAGE ON SCHEMA platform TO ocr;
GRANT SELECT, INSERT, UPDATE ON platform.file_texts TO ocr;

-- migrate:down
REVOKE ALL ON platform.file_texts FROM ocr;
REVOKE USAGE ON SCHEMA platform FROM ocr;
REVOKE SELECT (id, tenant_id, name, content_type, status, created_at) ON core.files FROM ocr;
REVOKE USAGE ON SCHEMA core FROM ocr;
SELECT core.audit_detach('platform.file_texts');
DROP TABLE platform.file_texts;
