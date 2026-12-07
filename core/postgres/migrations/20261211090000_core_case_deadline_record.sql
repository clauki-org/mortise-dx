-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Dòng mà hồ sơ nói về, ghi kèm hạn của bước chờ (ADR 0053). Bước chờ khai `mortise:record="<biến>"` trong BPMN thì
-- workflow-api ghi giá trị biến đó vào record_id khi ghi hạn, ví dụ cơ sở của hồ sơ rà soát: gói đọc được hồ sơ đang
-- công khai thuộc cơ sở nào mà không phải hỏi Flowable. Giá trị do người lập gửi lúc khởi tạo, như mọi biến; gói phải
-- tự kiểm dòng đó thuộc tenant của hồ sơ trước khi dùng. Bước không khai thì cột để trống.

-- migrate:up
ALTER TABLE core.case_deadlines ADD COLUMN record_id text CHECK (length(record_id) BETWEEN 1 AND 200);

-- migrate:down
ALTER TABLE core.case_deadlines DROP COLUMN record_id;
