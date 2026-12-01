-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Chữ nhận dạng của tệp đính kèm (ADR 0092, 0093): hàm document_files_file_search tìm tệp theo tên và chữ, trả dòng nối nên
-- quyền đọc của document_files quyết định ai tìm thấy. hasura/tables.yaml đăng ký hàm và quan hệ file_text; `make check-fast`
-- (scripts/check-documents-config.py) đối chiếu với phần tài liệu đính kèm của danh mục.

-- migrate:up
SELECT platform.file_text_attach('app_drive.document_files', 'file_id');

-- migrate:down
SELECT platform.file_text_detach('app_drive.document_files');
