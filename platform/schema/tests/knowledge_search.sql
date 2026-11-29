-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Kiểm hàm tìm theo nghĩa platform.search_passages (ADR 0080) ở mức CSDL, không cần mô hình: véc-tơ cố định ba chiều
-- ghi thẳng trong tệp. Đoạn riêng của tenant này không bao giờ trả cho tenant khác, kể cả khi câu hỏi trùng hẳn véc-tơ
-- của nó; phiên không có tenant không nhận gì; đoạn đã bị thay, véc-tơ của mô hình hay digest khác, véc-tơ lỗi thời
-- sau khi chữ của đoạn đổi đều bị bỏ trong câu tìm. Chạy bằng superuser trong một giao dịch rồi ROLLBACK, nên không để
-- lại gì; scripts/smoke.sh gọi. Lớp quyền của Hasura trên cùng đường này kiểm qua cổng trong scripts/smoke.sh.
\set ON_ERROR_STOP 1
BEGIN;

CREATE FUNCTION pg_temp.expect(name text, actual text, wanted text) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    IF actual IS DISTINCT FROM wanted THEN
        RAISE EXCEPTION 'FAIL %: muốn %, nhận %', name, wanted, actual;
    END IF;
    RAISE NOTICE 'PASS %', name;
END
$$;

-- Phiên như Hasura điền từ token của người hỏi.
CREATE FUNCTION pg_temp.session(tenant text) RETURNS json
LANGUAGE sql AS $$ SELECT json_build_object('x-hasura-role', 'user', 'x-hasura-tenant-id', tenant) $$;

-- Đoạn tìm được, dạng `tenant/văn bản/đoạn` theo thứ tự độ tương đồng giảm dần.
CREATE FUNCTION pg_temp.found(session json, vector text, documents jsonb, k integer DEFAULT 10,
                              model text DEFAULT 'test-model', digest text DEFAULT 'sha256:test') RETURNS text
LANGUAGE sql AS $$
    SELECT coalesce(string_agg(m.tenant_id || '/' || m.document_id || '/' || m.passage_id, ',' ORDER BY m.similarity DESC),
                    '')
    FROM platform.search_passages(session, vector, model, digest, 'ks-app', documents, k) m
$$;

INSERT INTO core.tenants (id, name, parent_id) VALUES ('ks-a', 'Tenant A thử', NULL), ('ks-b', 'Tenant B thử', NULL);

-- Văn bản chung có ở cả hai tenant (như bộ cài chép); `private` chỉ có ở ks-a.
INSERT INTO platform.knowledge_documents (tenant_id, app, document_id, title, source_url, source_sha256, retrieved)
VALUES ('ks-a', 'ks-app', 'shared', 'Chung', 'https://example.invalid/a', 'x', '2026-11-29'),
       ('ks-b', 'ks-app', 'shared', 'Chung', 'https://example.invalid/a', 'x', '2026-11-29'),
       ('ks-a', 'ks-app', 'private', 'Riêng của A', 'https://example.invalid/b', 'y', '2026-11-29');

INSERT INTO platform.knowledge_passages
    (tenant_id, app, document_id, passage_id, position, label, text, superseded_by_document, superseded_by_passage)
VALUES ('ks-a', 'ks-app', 'shared', 'p1', 0, 'Điều 1', 'Đoạn chung một.', NULL, NULL),
       ('ks-b', 'ks-app', 'shared', 'p1', 0, 'Điều 1', 'Đoạn chung một.', NULL, NULL),
       ('ks-b', 'ks-app', 'shared', 'p2', 1, 'Điều 2', 'Đoạn chung hai.', NULL, NULL),
       ('ks-b', 'ks-app', 'shared', 'old', 2, 'Điều 3', 'Đoạn đã bị thay.', 'shared', 'p2'),
       ('ks-a', 'ks-app', 'private', 'secret', 0, 'Điều 1', 'Đoạn riêng của A.', NULL, NULL);

INSERT INTO platform.knowledge_passage_embeddings
    (tenant_id, app, document_id, passage_id, model, model_digest, content_sha256, dimensions, embedding)
SELECT p.tenant_id, p.app, p.document_id, p.passage_id, 'test-model', 'sha256:test',
       platform.passage_content_sha256(p.label, p.text), 3, v.embedding::vector
FROM platform.knowledge_passages p
JOIN (VALUES ('ks-a', 'p1', '[1,0,0]'), ('ks-b', 'p1', '[1,0,0]'), ('ks-b', 'p2', '[0.8,0.6,0]'),
             ('ks-b', 'old', '[0,0,1]'), ('ks-a', 'secret', '[0,0,1]')) AS v (tenant_id, passage_id, embedding)
    USING (tenant_id, passage_id)
WHERE p.app = 'ks-app';

SELECT pg_temp.expect('tenant A tìm thấy đoạn riêng của mình',
    pg_temp.found(pg_temp.session('ks-a'), '[0,0,1]', '["private"]'), 'ks-a/private/secret');
SELECT pg_temp.expect('tenant B hỏi đúng véc-tơ của đoạn riêng của A, hỏi cả văn bản riêng: không có gì',
    pg_temp.found(pg_temp.session('ks-b'), '[0,0,1]', '["private"]'), '');
SELECT pg_temp.expect('tenant B hỏi gần véc-tơ đó trên mọi văn bản: chỉ đoạn của B, không đoạn đã bị thay',
    pg_temp.found(pg_temp.session('ks-b'), '[0.1,0.1,1]', '["shared", "private"]'), 'ks-b/shared/p2,ks-b/shared/p1');
SELECT pg_temp.expect('k giới hạn trong tenant, trước LIMIT: k = 1 vẫn ra đoạn của B',
    pg_temp.found(pg_temp.session('ks-b'), '[1,0,0]', '["shared", "private"]', 1), 'ks-b/shared/p1');
SELECT pg_temp.expect('phiên không có tenant (khóa quản trị) không nhận gì',
    pg_temp.found('{"x-hasura-role": "admin"}'::json, '[1,0,0]', '["shared", "private"]'), '');
SELECT pg_temp.expect('véc-tơ của mô hình khác không được so',
    pg_temp.found(pg_temp.session('ks-b'), '[1,0,0]', '["shared"]', 10, 'other-model'), '');
SELECT pg_temp.expect('véc-tơ của digest khác không được so',
    pg_temp.found(pg_temp.session('ks-b'), '[1,0,0]', '["shared"]', 10, 'test-model', 'sha256:other'), '');
SELECT pg_temp.expect('documents không phải mảng thì không trả gì',
    pg_temp.found(pg_temp.session('ks-b'), '[1,0,0]', '"shared"'), '');

-- Bộ cài sửa chữ của đoạn tại chỗ; véc-tơ cũ không còn mô tả chữ mới nên bị bỏ cho tới khi tính lại.
UPDATE platform.knowledge_passages SET text = 'Đoạn chung một, đã sửa.'
WHERE tenant_id = 'ks-b' AND passage_id = 'p1' AND app = 'ks-app';
SELECT pg_temp.expect('véc-tơ lỗi thời sau khi chữ đổi bị bỏ',
    pg_temp.found(pg_temp.session('ks-b'), '[1,0,0]', '["shared"]'), 'ks-b/shared/p2');

SELECT pg_temp.expect('độ tương đồng là 1 trừ khoảng cách cosine',
    (SELECT round(similarity::numeric, 3)::text FROM platform.search_passages(
        pg_temp.session('ks-b'), '[1,0,0]', 'test-model', 'sha256:test', 'ks-app', '["shared"]', 5)), '0.800');

DELETE FROM platform.knowledge_passages WHERE tenant_id = 'ks-a' AND passage_id = 'secret';
SELECT pg_temp.expect('xóa đoạn thì véc-tơ đi theo',
    (SELECT count(*)::text FROM platform.knowledge_passage_embeddings WHERE tenant_id = 'ks-a' AND passage_id = 'secret'),
    '0');

DO $$
BEGIN
    INSERT INTO platform.knowledge_passage_matches VALUES ('ks-a', 'ks-app', 'shared', 'p1', 1);
    RAISE EXCEPTION 'FAIL bảng kết quả nhận dòng, mong bị từ chối';
EXCEPTION WHEN check_violation THEN
    RAISE NOTICE 'PASS bảng kết quả của hàm tìm không bao giờ có dòng';
END
$$;

ROLLBACK;
