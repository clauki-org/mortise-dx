-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Mặc định của gói và vai trò được chọn cho từng dòng của bảng phân cấp (ADR 0086), cho trang "Phân cấp thẩm quyền".
-- Bộ cài (scripts/app-deploy.py) ghi bốn cột này mỗi lần cài, kể cả dòng tenant cha đã sửa; tenant_admin chỉ đọc
-- chúng qua Hasura (core/hasura/tables.yaml), vẫn chỉ sửa được role và above.

-- migrate:up
-- Dòng đã nạp trước migration này để trống cho tới lần cài gói sau: không biết dòng nào tenant cha đã sửa, nên chép
-- role sang default_role là có thể ghi sai mặc định.
ALTER TABLE core.step_authorities
    -- Tên bước gói khai trong tệp bảng phân cấp, để quản trị đọc thay cho id của userTask.
    ADD COLUMN title text,
    ADD COLUMN default_role text,
    ADD COLUMN default_above numeric,
    -- Vai trò gói cho chọn ở dòng này; NULL là gói chưa khai, khi đó chỉ luật dạng vai trò của cột role áp dụng.
    ADD COLUMN choices text[],
    -- Hasura cho tenant_admin sửa role nên CSDL phải chặn vai trò ngoài danh sách; chỉ kiểm ở giao diện thì gọi thẳng
    -- GraphQL vẫn giao bước cho một nhóm gói không định ra.
    ADD CONSTRAINT step_authorities_choices CHECK (
        choices IS NULL OR (role = ANY (choices) AND (default_role IS NULL OR default_role = ANY (choices)))
    );

-- migrate:down
ALTER TABLE core.step_authorities
    DROP CONSTRAINT step_authorities_choices,
    DROP COLUMN choices,
    DROP COLUMN default_above,
    DROP COLUMN default_role,
    DROP COLUMN title;
