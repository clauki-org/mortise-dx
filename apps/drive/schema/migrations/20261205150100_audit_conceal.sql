-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Thư mục riêng chỉ người tạo đọc được (hasura/tables.yaml), kể cả quản trị đơn vị không đọc được. Nhật ký thay đổi
-- chép nguyên dòng, nên màn hình "Nhật ký thay đổi" chỉ hiện ai sửa, lúc nào, không hiện giá trị của ba bảng này
-- (ADR 0089).

-- migrate:up
SELECT core.audit_conceal('app_drive.folders');
SELECT core.audit_conceal('app_drive.documents');
SELECT core.audit_conceal('app_drive.document_files');

-- migrate:down
-- Không bỏ dòng ở core.audit_concealed: gỡ gói thì dòng nhật ký cũ của gói vẫn còn, và giá trị của chúng phải tiếp tục
-- bị giấu.
