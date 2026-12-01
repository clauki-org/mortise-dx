-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Giám sát trợ lý (ADR 0091): mỗi lượt hỏi văn bản, hỏi dữ liệu hay soạn bản nháp mà trợ lý đã xử lý một dòng, để
-- quản trị đơn vị đếm theo ngày, theo kết quả. Không có câu hỏi, câu trả lời, câu truy vấn hay dữ liệu đã đọc: mã lý
-- do là danh sách đóng, ràng buộc CHECK chặn chữ tự do. platform/services/assistant ghi bằng vai trò CSDL `assistant`,
-- chỉ được thêm dòng; quản trị của tenant đọc dòng của tenant mình qua Hasura.
--
-- Không gắn nhật ký thay đổi (ADR 0009): không ai sửa được dòng (không vai trò nào có UPDATE hay DELETE), và mỗi câu
-- hỏi đã có một dòng trong nhật ký câu hỏi có chuỗi băm. Gắn thêm thì mỗi câu hỏi thành hai dòng trên trang "Nhật ký
-- thay đổi" mà không thêm điều gì kiểm được.

-- migrate:up
CREATE TABLE platform.assistant_runs (
    id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id     text NOT NULL REFERENCES core.tenants (id) ON DELETE CASCADE,
    ran_at        timestamptz NOT NULL DEFAULT now(),
    -- `sub` trong token của người hỏi.
    asked_by      text NOT NULL,
    kind          text NOT NULL CHECK (kind IN ('documents', 'data', 'drafts')),
    -- error: lỗi phía máy chủ chặn câu trả lời (mô hình chưa chạy, quá giờ...). Lỗi đầu vào (4xx) không có dòng.
    outcome       text NOT NULL CHECK (outcome IN ('answered', 'refused', 'error')),
    reason_code   text CHECK (reason_code IN (
        'no_evidence', 'model_declined', 'unverified', 'guard', 'hasura', 'partial_draft', 'invalid_draft',
        'unexpected', 'upstream_error', 'unavailable', 'timeout'
    )),
    -- Mô hình theo cấu hình của dịch vụ; null với câu mẫu của hỏi dữ liệu, vốn không qua mô hình.
    model         text,
    model_provider text,
    duration_ms   integer NOT NULL CHECK (duration_ms >= 0),
    -- Lượt trả lời không có mã, trừ bản nháp chỉ dùng được một phần; từ chối hay lỗi luôn có mã.
    CHECK ((outcome = 'answered') = (reason_code IS NULL OR reason_code = 'partial_draft'))
);

-- Màn hình lọc theo tenant rồi khoảng ngày, mới nhất trước.
CREATE INDEX assistant_runs_tenant_ran_at ON platform.assistant_runs (tenant_id, ran_at DESC);

GRANT INSERT ON platform.assistant_runs TO assistant;

-- migrate:down
REVOKE INSERT ON platform.assistant_runs FROM assistant;
DROP TABLE platform.assistant_runs;
