-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Tìm toàn văn (ADR 0093): chuẩn hóa chữ tiếng Việt về dạng không dấu, câu tìm theo tiền tố từ, và hàm gắn chỉ mục
-- toàn văn vào một bảng của gói. Migration của gói gọi platform.search_attach cho từng bảng được tìm, cùng cột mà cấu
-- hình danh mục khai ở `global_search`; `make check-fast` (scripts/check-search.py) đối chiếu hai nơi và quyền Hasura.
-- Hàm tìm sinh ra trả đúng kiểu dòng của bảng, nên Hasura lọc kết quả bằng quyền đọc của chính bảng đó theo token
-- của người hỏi, như mọi truy vấn khác.

-- migrate:up

-- unaccent là phần mở rộng tin cậy (trusted) của PostgreSQL, chủ CSDL tự bật được; bật ở đây thay vì trong
-- core/postgres/init/ để bản cài đã có dữ liệu cũng nhận được.
CREATE EXTENSION IF NOT EXISTS unaccent SCHEMA public;

-- Chữ về dạng so khớp: NFC trước để chữ gõ kiểu tổ hợp (nguyên âm cộng dấu rời) thành cùng ký tự với chữ dựng sẵn, đ
-- thành d bằng translate cho chắc chắn, bỏ dấu, về chữ thường, rồi mọi ký tự ngoài chữ và số thành khoảng trắng. Bước
-- cuối để tài liệu và câu tìm tách cùng một cách: bộ tách từ của PostgreSQL giữ "1.5", "155/2025" hay địa chỉ email
-- thành một từ, còn câu tìm tách theo ký tự ngoài chữ số, nên thiếu bước này thì "155/2025" không tìm ra chính nó.
-- Khai IMMUTABLE để dùng được trong chỉ mục; mọi tên đều kèm lược đồ vì khi khôi phục bản sao lưu và REINDEX,
-- search_path rỗng và tên trần không tìm thấy.
CREATE FUNCTION platform.search_normalize(value text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
AS $$
    SELECT pg_catalog.regexp_replace(pg_catalog.lower(public.unaccent('public.unaccent'::regdictionary,
        pg_catalog.translate(pg_catalog.normalize(value, 'NFC'), 'đĐ', 'dD'))), '[^[:alnum:]]+', ' ', 'g')
$$;

-- Câu tìm: mỗi từ đã chuẩn hóa là một tiền tố, mọi từ phải có ("mam non" khớp "Trường mầm non"). Tối đa 8 từ để một
-- câu dài không thành truy vấn nặng. Không còn từ nào thì trả NULL, và `@@ NULL` không khớp dòng nào.
CREATE FUNCTION platform.search_query(query text) RETURNS tsquery
LANGUAGE sql IMMUTABLE PARALLEL SAFE
AS $$
    SELECT pg_catalog.to_tsquery('pg_catalog.simple',
        pg_catalog.string_agg(pg_catalog.quote_literal(word) || ':*', ' & '))
    FROM (
        SELECT word
        FROM pg_catalog.regexp_split_to_table(platform.search_normalize(coalesce(query, '')), '[^[:alnum:]]+') AS word
        WHERE word <> ''
        LIMIT 8
    ) AS words
$$;

-- Biểu thức tài liệu của một bảng: các cột nối bằng khoảng trắng, chuẩn hóa, tách từ bằng cấu hình `simple` (không
-- rút gốc từ: cấu hình theo ngôn ngữ khác sẽ cắt, bỏ từ tiếng Việt). Chỉ mục và hàm tìm dùng đúng chuỗi này, để
-- PostgreSQL dùng được chỉ mục. Ghép bằng || chứ không concat_ws: concat_ws không IMMUTABLE nên không vào chỉ mục được.
-- alias NULL là biểu thức của chỉ mục (tên cột trần); hàm không STRICT để nhận NULL đó.
CREATE FUNCTION platform.search_document_sql(columns text[], alias text) RETURNS text
LANGUAGE sql IMMUTABLE
AS $$
    SELECT format('pg_catalog.to_tsvector(''pg_catalog.simple''::regconfig, platform.search_normalize(%s))',
        string_agg(format('coalesce(%s%I, '''')', coalesce(alias || '.', ''), c), ' || '' '' || ' ORDER BY n))
    FROM unnest(columns) WITH ORDINALITY AS t(c, n)
$$;

-- Bỏ chỉ mục và hàm tìm của một bảng; migration down của gói gọi, và search_attach gọi trước khi gắn lại.
CREATE FUNCTION platform.search_detach(target regclass) RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
    schema_name text;
    table_name  text;
BEGIN
    SELECT n.nspname, c.relname INTO schema_name, table_name
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE c.oid = target;
    EXECUTE format('DROP FUNCTION IF EXISTS %I.%I(json, text)', schema_name, table_name || '_search');
    EXECUTE format('DROP INDEX IF EXISTS %I.%I', schema_name, table_name || '_search_idx');
END
$$;

-- Gắn tìm toàn văn vào một bảng của gói: chỉ mục GIN trên biểu thức tài liệu (không thêm cột, nên nhật ký thay đổi và
-- view của bảng không đổi) và hàm <bảng>_search(hasura_session, q) trong lược đồ của bảng. Hàm lọc theo tenant trong
-- phiên mà Hasura điền từ token, rồi Hasura áp quyền đọc của bảng (lọc dòng, cột) cho vai trò của người hỏi; gói đăng
-- ký hàm trong hasura/*.yaml với session_argument. Chỉ nhận bảng thật và cột kiểu chữ: biểu thức của cột kiểu khác
-- (ngày giờ chẳng hạn) đổi theo múi giờ của phiên, không vào chỉ mục được.
CREATE FUNCTION platform.search_attach(target regclass, columns text[], tenant_column text DEFAULT 'tenant_id')
RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
    schema_name text;
    table_name  text;
    kind        "char";
    missing     text;
BEGIN
    SELECT n.nspname, c.relname, c.relkind INTO schema_name, table_name, kind
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE c.oid = target;
    IF kind <> 'r' THEN
        RAISE EXCEPTION 'search_attach: % không phải bảng; tìm toàn văn chỉ gắn vào bảng của gói', target;
    END IF;
    IF coalesce(cardinality(columns), 0) = 0 THEN
        RAISE EXCEPTION 'search_attach: % cần ít nhất một cột để tìm', target;
    END IF;
    SELECT string_agg(c, ', ') INTO missing
    FROM unnest(columns || tenant_column) AS c
    WHERE NOT EXISTS (
        SELECT 1 FROM pg_attribute a
        WHERE a.attrelid = target AND a.attname = c AND NOT a.attisdropped AND a.attnum > 0
          AND (c = tenant_column OR a.atttypid IN ('text'::regtype, 'varchar'::regtype, 'bpchar'::regtype))
    );
    IF missing IS NOT NULL THEN
        RAISE EXCEPTION 'search_attach: % không có cột kiểu chữ: %', target, missing;
    END IF;
    PERFORM platform.search_detach(target);
    -- Tên bảng ghi kèm lược đồ (%I.%I), không qua regclass::text: lược đồ của gói nằm trong search_path thì regclass
    -- in tên trần, và thân hàm sinh ra hỏng khi chạy với search_path khác.
    EXECUTE format('CREATE INDEX %I ON %I.%I USING gin ((%s))',
        table_name || '_search_idx', schema_name, table_name, platform.search_document_sql(columns, NULL));
    -- STABLE và SQL để Hasura đăng ký làm truy vấn; SETOF bảng để quyền đọc của bảng áp lên kết quả. Không LIMIT ở
    -- đây: giới hạn số dòng do Hasura đặt sau khi đã lọc theo quyền, nên không dòng nào của người khác chiếm chỗ.
    EXECUTE format(
        'CREATE FUNCTION %1$I.%2$I(hasura_session json, q text) RETURNS SETOF %1$I.%3$I LANGUAGE sql STABLE AS $f$ '
        'SELECT t.* FROM %1$I.%3$I AS t WHERE t.%4$I = hasura_session ->> ''x-hasura-tenant-id'' '
        'AND %5$s @@ platform.search_query(q) '
        'ORDER BY pg_catalog.ts_rank(%5$s, platform.search_query(q)) DESC $f$',
        schema_name, table_name || '_search', table_name, tenant_column, platform.search_document_sql(columns, 't'));
END
$$;

-- migrate:down
DROP FUNCTION platform.search_attach(regclass, text[], text);
DROP FUNCTION platform.search_detach(regclass);
DROP FUNCTION platform.search_document_sql(text[], text);
DROP FUNCTION platform.search_query(text);
DROP FUNCTION platform.search_normalize(text);
DROP EXTENSION IF EXISTS unaccent;
