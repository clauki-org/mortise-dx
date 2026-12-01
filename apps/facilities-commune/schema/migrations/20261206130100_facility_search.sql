-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Tìm toàn văn trên cơ sở nhà, đất (ADR 0093): chỉ mục và hàm facilities_search trên mã, tên, địa chỉ, đúng cột mà
-- catalog/facilities.yaml khai ở global_search; hasura/tables.yaml đăng ký hàm. `make check-fast` đối chiếu ba nơi.

-- migrate:up
SELECT platform.search_attach('app_facilities_commune.facilities', ARRAY['code', 'name', 'address']);

-- migrate:down
SELECT platform.search_detach('app_facilities_commune.facilities');
