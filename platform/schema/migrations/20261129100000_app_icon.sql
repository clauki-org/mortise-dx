-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Ý nghĩa biểu tượng của gói (`icon` trong app.yaml) cho thẻ của gói trên trang chào công khai (ADR 0077). Bộ cài
-- gói (scripts/app-deploy.py) ghi, scripts/welcome-apps.sh đọc. Không có CHECK theo danh mục: danh mục nằm ở
-- contracts/app.schema.json, giao diện bỏ giá trị lạ thay vì để một gói cũ hơn danh mục làm hỏng lần cài.

-- migrate:up
ALTER TABLE platform.apps ADD COLUMN icon text;

-- migrate:down
ALTER TABLE platform.apps DROP COLUMN icon;
