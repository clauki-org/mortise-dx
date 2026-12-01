-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Tìm toàn văn trên tin của bảng tin (ADR 0093): chỉ mục và hàm posts_search trên tiêu đề và nội dung, đúng cột mà
-- catalog/posts.yaml khai ở global_search; hasura/tables.yaml đăng ký hàm. `make check-fast` đối chiếu ba nơi.

-- migrate:up
SELECT platform.search_attach('app_bulletin.posts', ARRAY['title', 'body']);

-- migrate:down
SELECT platform.search_detach('app_bulletin.posts');
