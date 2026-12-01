-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Việc đã đóng (xong hay hủy) cho kho lạnh (mục `archive` của app.yaml, ADR 0087). Mốc đóng là updated_at:
-- platform.row_version_attach đặt lại cột này mỗi lần sửa, nên mốc chỉ đi tới, và việc sửa sau khi đóng được xuất lại
-- bản mới. View đơn giản trên một bảng để PostgreSQL xóa được qua nó nếu sau này gói bật delete_hot; hiện gói giữ việc
-- trong CSDL vì bảng điều hành đếm việc đã xong.

-- migrate:up
CREATE VIEW app_tasks.closed_tasks AS
SELECT * FROM app_tasks.tasks WHERE status IN ('done', 'cancelled');

-- migrate:down
DROP VIEW app_tasks.closed_tasks;
