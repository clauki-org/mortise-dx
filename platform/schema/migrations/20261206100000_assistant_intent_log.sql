-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Nhật ký câu hỏi ghi thêm phần của trợ lý hỏi dữ liệu theo ý định (ADR 0084): ý định mô hình dịch ra, các mã luật đã
-- quyết định (V1 tới E4) và loại quyết định. Lời từ chối vì quyền (K2) cũng là một dòng, để người viết gói thấy câu
-- hỏi nào bị chặn và vì luật nào. Như các cột trước, không có cột cho dòng kết quả hay câu trả lời theo mẫu (nó chứa số
-- của dòng). Dòng của các đường khác để trống cả ba cột.

-- migrate:up
ALTER TABLE platform.assistant_questions
    ADD COLUMN intent jsonb,
    ADD COLUMN rule_codes text[],
    -- answer: trả lời; K1: hỏi lại; K2: ngoài phạm vi tài khoản; K3: chưa hỗ trợ. Trống khi lỗi trước bước luật.
    ADD COLUMN decision text CHECK (decision IN ('answer', 'K1', 'K2', 'K3'));

-- migrate:down
ALTER TABLE platform.assistant_questions
    DROP COLUMN decision,
    DROP COLUMN rule_codes,
    DROP COLUMN intent;
