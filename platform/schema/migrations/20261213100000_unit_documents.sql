-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Văn bản của trợ lý do quản trị đơn vị tải lên (ADR 0119): cùng bảng với văn bản của gói, chủ sở hữu `app = 'unit'`,
-- nên mọi đường đọc qua Hasura bằng token người hỏi và hàm tìm theo nghĩa (ADR 0080) áp như với văn bản của gói. Dịch
-- vụ trợ lý ghi bằng vai trò CSDL `assistant`; mọi câu của dịch vụ lọc theo tenant trong token đã kiểm, câu ghi và xóa
-- văn bản còn ghim `app = 'unit'`. Bảng văn bản và đoạn đã gắn nhật ký thay đổi (20261121170000_knowledge.sql), nên
-- tải lên và xóa có dòng trong "Nhật ký thay đổi" với người làm là người tải.

-- migrate:up
-- Bản gốc .docx trong core.files (đọc qua /v1/files theo tenant) và người tải lên; trống với văn bản của gói.
-- created_at để sắp và hiện ngày nạp; dòng đã có lấy giờ chạy migration.
ALTER TABLE platform.knowledge_documents
    ADD COLUMN file_id     uuid,
    ADD COLUMN uploaded_by text,
    ADD COLUMN created_at  timestamptz NOT NULL DEFAULT now();

-- Đọc danh sách văn bản và đoạn để hiện trạng thái véc-tơ; thêm văn bản và đoạn khi tải lên; xóa văn bản (đoạn và véc-tơ
-- đi theo khóa ngoại ON DELETE CASCADE, chạy bằng quyền chủ bảng). Ghi véc-tơ còn thiếu như bộ cài gói
-- (scripts/app_embeddings.py) khi quản trị bấm tính lại.
GRANT SELECT, INSERT, DELETE ON platform.knowledge_documents TO assistant;
GRANT SELECT, INSERT ON platform.knowledge_passages TO assistant;
GRANT SELECT, INSERT, UPDATE ON platform.knowledge_passage_embeddings TO assistant;

-- migrate:down
REVOKE SELECT, INSERT, UPDATE ON platform.knowledge_passage_embeddings FROM assistant;
REVOKE SELECT, INSERT ON platform.knowledge_passages FROM assistant;
REVOKE SELECT, INSERT, DELETE ON platform.knowledge_documents FROM assistant;
ALTER TABLE platform.knowledge_documents DROP COLUMN created_at, DROP COLUMN uploaded_by, DROP COLUMN file_id;
