-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Lớp ngữ nghĩa của gói cho trợ lý hỏi dữ liệu (ADR 0084): nội dung tệp `semantics` của app.yaml, do bộ cài gói
-- (scripts/app-deploy.py) ghi cùng dòng của gói, đã đối chiếu với quyền Hasura lúc cài. Trợ lý đọc qua view dưới đây
-- bằng token người hỏi; quyền đọc ở platform/schema/hasura/tables.yaml.

-- migrate:up

-- Một cột của platform.apps chứ không một dòng mỗi tenant như menu_items: lớp ngữ nghĩa là của gói, không org nào
-- chỉnh, và tenant thêm sau khi cài gói vẫn thấy nó mà không phải cài lại.
ALTER TABLE platform.apps ADD COLUMN semantics jsonb;

-- Một dòng cho mỗi tenant và mỗi gói đang bật ở tenant đó có khai lớp ngữ nghĩa. Gói tắt và gói chưa cài không có
-- dòng, như menu của chúng, nên trợ lý không phải lọc lại.
CREATE VIEW platform.semantic_layers AS
SELECT b.tenant_id, a.app, a.semantics AS layer
FROM platform.apps a
JOIN platform.apps_by_tenant b ON b.app = a.app AND b.enabled
WHERE a.semantics IS NOT NULL;

-- migrate:down
DROP VIEW platform.semantic_layers;
ALTER TABLE platform.apps DROP COLUMN semantics;
