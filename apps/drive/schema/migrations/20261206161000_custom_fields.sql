-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Trường tùy chỉnh cho thư mục (ADR 0059): quản trị org thêm thông tin cho thư mục mà gói không khai, và đặt chúng
-- lên biểu mẫu tạo thư mục bằng trình thiết kế biểu mẫu (ADR 0096). Gói khai báo không tự viết trigger (ADR 0022),
-- nên gọi hàm có sẵn của nền tảng; cột `custom` có trong quyền đọc, thêm ở hasura/tables.yaml.

-- migrate:up
SELECT platform.custom_fields_attach('app_drive.folders', 'drive');

-- migrate:down
-- Xóa cả định nghĩa trường của bảng (có nhật ký) cùng giá trị đã nhập.
SELECT platform.custom_fields_detach('app_drive.folders');
