-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Dòng giám sát trợ lý (ADR 0091) nhận thêm mã lý do của bộ luật hỏi dữ liệu theo ý định (ADR 0084): rules_k1 (hỏi
-- lại vì chưa rõ phạm vi), rules_k2 (ngoài phạm vi tài khoản), rules_k3 (câu chưa hỗ trợ). Thiếu chúng thì CHECK từ
-- chối dòng của mọi lượt bộ luật từ chối, và màn hình giám sát đếm thiếu mà không báo.

-- migrate:up
ALTER TABLE platform.assistant_runs DROP CONSTRAINT assistant_runs_reason_code_check;
ALTER TABLE platform.assistant_runs ADD CONSTRAINT assistant_runs_reason_code_check CHECK (reason_code IN (
    'no_evidence', 'model_declined', 'unverified', 'guard', 'hasura', 'partial_draft', 'invalid_draft',
    'unexpected', 'upstream_error', 'unavailable', 'timeout', 'rules_k1', 'rules_k2', 'rules_k3'
));

-- migrate:down
-- Không chạy được khi đã có dòng mang mã của bộ luật: nhật ký giám sát không xóa dòng để lùi.
ALTER TABLE platform.assistant_runs DROP CONSTRAINT assistant_runs_reason_code_check;
ALTER TABLE platform.assistant_runs ADD CONSTRAINT assistant_runs_reason_code_check CHECK (reason_code IN (
    'no_evidence', 'model_declined', 'unverified', 'guard', 'hasura', 'partial_draft', 'invalid_draft',
    'unexpected', 'upstream_error', 'unavailable', 'timeout'
));
