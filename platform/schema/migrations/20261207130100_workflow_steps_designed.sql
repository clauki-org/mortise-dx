-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Khai báo bước do trình thiết kế quy trình đặt cho bước mới (ADR 0102). Cột designed để bộ cài gói
-- (scripts/app-deploy.py) không xóa các dòng này khi cài lại: chúng không có trong tệp khai báo của gói, mà phiên bản
-- quy trình do org thiết kế, hay hồ sơ còn chạy trên nó, vẫn cần chúng. workflow-api ghi bằng vai trò workflow_api.

-- migrate:up
ALTER TABLE platform.workflow_steps ADD COLUMN designed boolean NOT NULL DEFAULT false;

GRANT USAGE ON SCHEMA platform TO workflow_api;
GRANT SELECT, INSERT, UPDATE ON platform.workflow_steps TO workflow_api;

-- migrate:down
REVOKE SELECT, INSERT, UPDATE ON platform.workflow_steps FROM workflow_api;
REVOKE USAGE ON SCHEMA platform FROM workflow_api;
ALTER TABLE platform.workflow_steps DROP COLUMN designed;
