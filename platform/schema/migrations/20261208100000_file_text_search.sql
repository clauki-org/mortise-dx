-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Tìm toàn văn trong tệp (ADR 0093, bổ sung): tên tệp và chữ nhận dạng của platform.file_texts (ADR 0092), cùng cách
-- chuẩn hóa và câu tiền tố với danh mục (platform.search_normalize, platform.search_query). Hàm tìm trả đúng kiểu dòng
-- của bảng nên Hasura áp quyền đọc của file_texts theo token người hỏi; đoạn trích là computed field nhận câu tìm, để
-- trang kết quả không phải tải chữ của mọi trang. Trang kết quả (platform/web/src/searchFiles.ts) chỉ hiện tệp khi
-- người hỏi thấy dòng gắn tệp đó trong một danh mục: quyền của gói (thư mục riêng chẳng hạn) quyết định.

-- migrate:up

-- Chữ mọi trang nối lại, cho chỉ mục. Khai IMMUTABLE vì chỉ đọc giá trị truyền vào; tên kèm lược đồ như search_normalize
-- để REINDEX khi khôi phục (search_path rỗng) vẫn chạy.
CREATE FUNCTION platform.file_text_body(pages jsonb) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE
AS $$
    SELECT coalesce(pg_catalog.string_agg(page, ' '), '')
    FROM pg_catalog.jsonb_array_elements_text(CASE WHEN pg_catalog.jsonb_typeof(pages) = 'array' THEN pages END)
        AS page
$$;

-- Chỉ mục và hàm tìm dùng đúng biểu thức này, để PostgreSQL dùng được chỉ mục. Dịch vụ ocr giới hạn số ký tự mỗi tệp
-- (OCR_MAX_CHARS trong compose.yaml), nên tài liệu ở xa dưới trần 1 MB của tsvector.
CREATE INDEX file_texts_search_idx ON platform.file_texts USING gin ((
    pg_catalog.to_tsvector('pg_catalog.simple'::regconfig,
        platform.search_normalize(name || ' ' || platform.file_text_body(pages)))
));

-- Hàm tìm: lọc theo tenant trong phiên trước (để giới hạn số dòng của Hasura không bị dòng tenant khác chiếm chỗ), rồi
-- Hasura áp quyền đọc của bảng cho vai trò người hỏi. Tệp đang nhận dạng chưa có chữ, chỉ khớp theo tên.
CREATE FUNCTION platform.file_texts_search(hasura_session json, q text) RETURNS SETOF platform.file_texts
LANGUAGE sql STABLE
AS $$
    SELECT t.* FROM platform.file_texts AS t
    WHERE t.tenant_id = hasura_session ->> 'x-hasura-tenant-id'
      AND pg_catalog.to_tsvector('pg_catalog.simple'::regconfig,
            platform.search_normalize(t.name || ' ' || platform.file_text_body(t.pages))) @@ platform.search_query(q)
    ORDER BY pg_catalog.ts_rank(pg_catalog.to_tsvector('pg_catalog.simple'::regconfig,
            platform.search_normalize(t.name || ' ' || platform.file_text_body(t.pages))), platform.search_query(q)) DESC,
        t.updated_at DESC
$$;

-- Đoạn trích quanh chỗ khớp trong chữ nhận dạng: chọn trang khớp nhiều từ của câu tìm nhất (trang đầu khi bằng nhau),
-- lấy chữ gốc quanh từ khớp đầu tiên trên trang đó. Không dùng ts_headline: trên chữ đã bỏ dấu nó trả chữ không dấu,
-- trên chữ gốc thì câu không dấu không khớp. So từng từ gốc sau khi chuẩn hóa, nên "truong" vẫn đánh dấu được "Trường".
-- NULL khi tệp chưa có chữ hay chỉ khớp theo tên. Mỗi lần gọi chuẩn hóa chữ mọi trang, nên trang kết quả chỉ hỏi đoạn
-- trích cho các tệp nó hiện, không cho mọi dòng hàm tìm trả.
CREATE FUNCTION platform.file_texts_snippet(file_text platform.file_texts, q text) RETURNS text
LANGUAGE sql STABLE
AS $$
    WITH words AS (
        SELECT word
        FROM pg_catalog.regexp_split_to_table(platform.search_normalize(coalesce(q, '')), '\s+') AS word
        WHERE word <> ''
        LIMIT 8
    ),
    -- Chọn trang bằng tsvector của cả trang, rồi mới tách từ trên đúng trang đó: tách mọi trang của một tệp dài tốn
    -- gấp nhiều lần.
    best AS (
        SELECT p.body
        FROM pg_catalog.jsonb_array_elements_text(file_text.pages) WITH ORDINALITY AS p(body, n),
            LATERAL (
                SELECT count(*) AS matched FROM words
                WHERE pg_catalog.to_tsvector('pg_catalog.simple'::regconfig, platform.search_normalize(p.body))
                    @@ pg_catalog.to_tsquery('pg_catalog.simple', pg_catalog.quote_literal(words.word) || ':*')
            ) AS m
        WHERE file_text.status = 'done' AND m.matched > 0
        ORDER BY m.matched DESC, p.n
        LIMIT 1
    ),
    tokens AS (
        SELECT t.n, t.token
        FROM best, pg_catalog.regexp_split_to_table(best.body, '\s+') WITH ORDINALITY AS t(token, n)
        WHERE t.token <> ''
    ),
    hit AS (
        SELECT min(tokens.n) AS at
        FROM tokens
        WHERE EXISTS (
            SELECT 1
            FROM words, pg_catalog.regexp_split_to_table(platform.search_normalize(tokens.token), '\s+') AS part
            WHERE part <> '' AND pg_catalog.starts_with(part, words.word)
        )
    )
    SELECT CASE WHEN min(tokens.n) > 1 THEN '… ' ELSE '' END
        || pg_catalog.string_agg(tokens.token, ' ' ORDER BY tokens.n)
        || CASE WHEN max(tokens.n) < (SELECT max(n) FROM tokens) THEN ' …' ELSE '' END
    FROM tokens, hit
    WHERE tokens.n BETWEEN hit.at - 12 AND hit.at + 20
$$;

-- migrate:down
DROP FUNCTION platform.file_texts_snippet(platform.file_texts, text);
DROP FUNCTION platform.file_texts_search(json, text);
DROP INDEX platform.file_texts_search_idx;
DROP FUNCTION platform.file_text_body(jsonb);
