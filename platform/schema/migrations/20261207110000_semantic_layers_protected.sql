-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Lớp ngữ nghĩa kèm cờ `protected_data` của gói (ADR 0079), để trợ lý biết không gửi dòng kết quả của gói đó ra API
-- mô hình ngoài khi viết lời giải thích (ADR 0100). Vai trò `user` không đọc cột này ở platform.apps_by_tenant; ở đây
-- nó là cấu trúc của gói, cùng loại với lớp ngữ nghĩa.

-- migrate:up
-- Thêm cột ở cuối, nên CREATE OR REPLACE giữ được quyền Hasura đang trỏ vào view.
CREATE OR REPLACE VIEW platform.semantic_layers AS
SELECT b.tenant_id, a.app, a.semantics AS layer, a.protected_data
FROM platform.apps a
JOIN platform.apps_by_tenant b ON b.app = a.app AND b.enabled
WHERE a.semantics IS NOT NULL;

-- migrate:down
-- Bỏ cột khỏi view phải dựng lại view: CREATE OR REPLACE không bỏ được cột.
DROP VIEW platform.semantic_layers;
CREATE VIEW platform.semantic_layers AS
SELECT b.tenant_id, a.app, a.semantics AS layer
FROM platform.apps a
JOIN platform.apps_by_tenant b ON b.app = a.app AND b.enabled
WHERE a.semantics IS NOT NULL;
