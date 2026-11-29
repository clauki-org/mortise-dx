-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Tìm đoạn văn bản theo nghĩa (ADR 0080): mỗi đoạn của platform.knowledge_passages có một véc-tơ trong bảng phụ, kèm
-- tên và digest của mô hình đã tính nó. Bộ cài gói (scripts/app_embeddings.py) ghi véc-tơ sau khi nạp văn bản, hay
-- `make assistant-embed`. Trợ lý gọi platform.search_passages qua GraphQL bằng token người hỏi: Hasura truyền phiên
-- của token vào hàm, nên tìm gần đúng, lọc tenant và bỏ đoạn đã bị thay xảy ra trong cùng một câu truy vấn, trước
-- LIMIT; quyền đọc của bảng kết quả và của knowledge_passages vẫn lọc thêm một lần nữa.

-- migrate:up

-- Băm của chữ được tính véc-tơ (nhãn và nội dung). Bộ cài sửa đoạn tại chỗ khi văn bản đổi, nên véc-tơ cũ phải bị nhận
-- ra là lỗi thời: tìm và tính lại đều so băm này với băm lưu kèm véc-tơ. Một hàm dùng chung cho hai nơi, để không
-- có hai cách băm lệch nhau. CSDL mortise mã hóa UTF8, nên convert_to cho cùng kết quả mọi lần.
CREATE FUNCTION platform.passage_content_sha256(label text, body text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT
SET search_path = pg_catalog
AS $$ SELECT encode(sha256(convert_to(label || E'\n' || body, 'UTF8')), 'hex') $$;

-- Một véc-tơ cho mỗi đoạn. Đổi mô hình thì `make assistant-embed` ghi đè; dòng của mô hình khác không bao giờ được so
-- với câu hỏi. Số chiều theo mô hình (bge-m3 là 1024), nên cột không cố định chiều và lưu số chiều riêng cho chỉ mục.
-- Không gắn nhật ký (ADR 0009): đây là dữ liệu dẫn xuất tính lại được từ đoạn, người dùng không sửa; nhật ký từng
-- véc-tơ chỉ làm phình chuỗi băm mà không ghi thêm điều gì về văn bản.
CREATE TABLE platform.knowledge_passage_embeddings (
    tenant_id      text NOT NULL,
    app            text NOT NULL,
    document_id    text NOT NULL,
    passage_id     text NOT NULL,
    model          text NOT NULL,
    model_digest   text NOT NULL,
    content_sha256 text NOT NULL,
    dimensions     integer NOT NULL,
    embedding      vector NOT NULL,
    embedded_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, app, document_id, passage_id),
    -- Gỡ gói hay bỏ đoạn khỏi tệp thì véc-tơ đi theo.
    FOREIGN KEY (tenant_id, app, document_id, passage_id)
        REFERENCES platform.knowledge_passages (tenant_id, app, document_id, passage_id) ON DELETE CASCADE,
    CHECK (dimensions = vector_dims(embedding))
);

-- HNSW cần số chiều cố định, nên mỗi số chiều một chỉ mục từng phần trên biểu thức ép kiểu: 1024 cho bge-m3, 768 cho
-- mô hình thứ hai đã xét (ADR 0080). Câu tìm phải lặp đúng biểu thức và điều kiện này, không thì CSDL quét cả bảng.
-- Mô hình với số chiều khác vẫn tìm đúng, chỉ không có chỉ mục.
CREATE INDEX knowledge_passage_embeddings_hnsw_1024 ON platform.knowledge_passage_embeddings
    USING hnsw ((embedding::vector(1024)) vector_cosine_ops) WHERE dimensions = 1024;
CREATE INDEX knowledge_passage_embeddings_hnsw_768 ON platform.knowledge_passage_embeddings
    USING hnsw ((embedding::vector(768)) vector_cosine_ops) WHERE dimensions = 768;

-- Kiểu kết quả của hàm tìm. Hasura chỉ nhận hàm trả SETOF một bảng đã đăng ký, và cần cột độ tương đồng mà
-- knowledge_passages không có; CHECK (false) giữ cho bảng không bao giờ có dòng. Nội dung đoạn đọc qua quan hệ
-- `passage`, tức qua quyền đọc của knowledge_passages.
CREATE TABLE platform.knowledge_passage_matches (
    tenant_id   text NOT NULL,
    app         text NOT NULL,
    document_id text NOT NULL,
    passage_id  text NOT NULL,
    similarity  double precision NOT NULL,
    CONSTRAINT knowledge_passage_matches_never_stored CHECK (false)
);

-- `hasura_session` do Hasura điền từ token (cấu hình session_argument trong platform/schema/hasura/tables.yaml), người
-- gọi không truyền được. Không có tenant trong phiên (ví dụ gọi bằng khóa quản trị) thì không trả gì. Lọc tenant,
-- gói, văn bản, mô hình, digest, băm và đoạn đã bị thay nằm trong câu tìm, trước LIMIT: lọc sau LIMIT thì k dòng gần
-- nhất có thể toàn là bản chép của tenant khác (bộ cài chép mỗi đoạn cho mọi tenant) và người hỏi nhận gần như không
-- gì. iterative_scan cho HNSW quét tiếp khi điều kiện loại bớt ứng viên; relaxed_order có thể trả lệch thứ tự chút ít,
-- nên câu ngoài xếp lại. Câu động vì số chiều của biểu thức ép kiểu phải là hằng thì chỉ mục từng phần mới được dùng.
CREATE FUNCTION platform.search_passages(
    hasura_session json, query_vector text, model text, model_digest text, app text, documents jsonb, k integer
) RETURNS SETOF platform.knowledge_passage_matches
LANGUAGE plpgsql STABLE
SET search_path = pg_catalog, public
SET hnsw.iterative_scan = 'relaxed_order'
AS $$
DECLARE
    tenant     text := hasura_session ->> 'x-hasura-tenant-id';
    dimensions integer;
BEGIN
    IF tenant IS NULL OR k IS NULL OR k < 1 OR jsonb_typeof(documents) IS DISTINCT FROM 'array' THEN
        RETURN;
    END IF;
    dimensions := vector_dims(query_vector::vector);
    RETURN QUERY EXECUTE format($query$
        SELECT m.tenant_id, m.app, m.document_id, m.passage_id, m.similarity FROM (
            SELECT e.tenant_id, e.app, e.document_id, e.passage_id,
                   1 - (e.embedding::vector(%1$s) <=> $1::vector(%1$s)) AS similarity
            FROM platform.knowledge_passage_embeddings e
            JOIN platform.knowledge_passages p USING (tenant_id, app, document_id, passage_id)
            WHERE e.dimensions = %1$s AND e.tenant_id = $2 AND e.app = $3
              AND e.document_id IN (SELECT jsonb_array_elements_text($4))
              AND e.model = $5 AND e.model_digest = $6
              AND p.superseded_by_passage IS NULL
              AND e.content_sha256 = platform.passage_content_sha256(p.label, p.text)
            ORDER BY e.embedding::vector(%1$s) <=> $1::vector(%1$s)
            LIMIT $7
        ) m
        ORDER BY m.similarity DESC
    $query$, dimensions)
    -- Trần 100 ứng viên: hàm mở cho mọi người dùng qua GraphQL, k lớn chỉ làm câu tìm chậm.
    USING query_vector, tenant, app, documents, model, model_digest, least(k, 100);
END
$$;

-- migrate:down
DROP FUNCTION platform.search_passages(json, text, text, text, text, jsonb, integer);
DROP TABLE platform.knowledge_passage_matches;
DROP TABLE platform.knowledge_passage_embeddings;
DROP FUNCTION platform.passage_content_sha256(text, text);
