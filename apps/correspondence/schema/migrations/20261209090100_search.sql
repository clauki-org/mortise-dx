-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Tìm toàn văn trên hai sổ (ADR 0093) và chữ nhận dạng của tệp đính kèm (ADR 0092): ô tìm chung tìm văn bản đến theo
-- trích yếu, nơi gửi, số và ký hiệu; văn bản đi theo trích yếu, nơi nhận; tệp theo tên và chữ. Cột tìm trùng
-- global_search của catalog/incoming.yaml, catalog/outgoing.yaml; hasura/tables.yaml đăng ký các hàm do lệnh dưới sinh.
-- `make check-fast` đối chiếu ba nơi.

-- migrate:up
SELECT platform.search_attach('app_correspondence.incoming', ARRAY['summary', 'sender', 'doc_ref']);
SELECT platform.search_attach('app_correspondence.outgoing', ARRAY['summary', 'recipients']);
SELECT platform.file_text_attach('app_correspondence.incoming_files', 'file_id');
SELECT platform.file_text_attach('app_correspondence.outgoing_files', 'file_id');

-- migrate:down
SELECT platform.file_text_detach('app_correspondence.outgoing_files');
SELECT platform.file_text_detach('app_correspondence.incoming_files');
SELECT platform.search_detach('app_correspondence.outgoing');
SELECT platform.search_detach('app_correspondence.incoming');
