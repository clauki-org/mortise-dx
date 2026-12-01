-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Chữ nhận dạng (ADR 0092) và tìm trong tệp (ADR 0093) chỉ đi qua dòng nối của gói, tức bảng gắn tệp vào một dòng
-- (phần tài liệu đính kèm, ADR 0041). Quyền của gói trên dòng nối quyết định ai đọc được chữ: thư mục riêng của gói
-- drive chỉ người tạo thấy, nên chữ của tệp trong đó cũng vậy. platform/schema/hasura/tables.yaml không cho vai trò
-- user đọc thẳng platform.file_texts ở gốc truy vấn nữa, chỉ qua quan hệ `file_text` mà gói khai trên dòng nối.
-- Migration của gói gọi platform.file_text_attach cho từng bảng nối; scripts/check-documents-config.py đối chiếu với
-- cấu hình danh mục và hasura/ của gói.

-- migrate:up

-- Bỏ hàm tìm của một bảng nối; migration down của gói gọi, và file_text_attach gọi trước khi gắn lại.
CREATE FUNCTION platform.file_text_detach(target regclass) RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
    schema_name text;
    table_name  text;
BEGIN
    SELECT n.nspname, c.relname INTO schema_name, table_name
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE c.oid = target;
    EXECUTE format('DROP FUNCTION IF EXISTS %I.%I(json, text)', schema_name, table_name || '_file_search');
END
$$;

-- Hàm <bảng>_file_search(hasura_session, q) trong lược đồ của bảng nối: dòng nối có tệp khớp câu tìm, trả đúng kiểu
-- dòng của bảng nối nên Hasura áp quyền đọc của bảng đó, như hàm tìm của danh mục (platform.search_attach). Tìm tệp
-- dùng lại platform.file_texts_search (chỉ mục, cách xếp hạng), hàm này không còn đăng ký trong Hasura. Ghép theo cả
-- tenant lẫn mã tệp: dòng nối do người dùng thêm, và mã tệp của tenant khác không được nối ra chữ.
CREATE FUNCTION platform.file_text_attach(target regclass, file_column text, tenant_column text DEFAULT 'tenant_id')
RETURNS void
LANGUAGE plpgsql
AS $$
DECLARE
    schema_name text;
    table_name  text;
    kind        "char";
BEGIN
    SELECT n.nspname, c.relname, c.relkind INTO schema_name, table_name, kind
    FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE c.oid = target;
    IF kind <> 'r' THEN
        RAISE EXCEPTION 'file_text_attach: % không phải bảng; chỉ gắn vào bảng nối của gói', target;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_attribute a
        WHERE a.attrelid = target AND a.attname = file_column AND NOT a.attisdropped AND a.atttypid = 'uuid'::regtype
    ) THEN
        RAISE EXCEPTION 'file_text_attach: % không có cột mã tệp kiểu uuid tên %', target, file_column;
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_attribute a
        WHERE a.attrelid = target AND a.attname = tenant_column AND NOT a.attisdropped AND a.attnum > 0
    ) THEN
        RAISE EXCEPTION 'file_text_attach: % không có cột tenant %', target, tenant_column;
    END IF;
    PERFORM platform.file_text_detach(target);
    -- WITH ORDINALITY giữ thứ tự xếp hạng của hàm tìm tệp. Không LIMIT: Hasura đặt giới hạn sau khi lọc theo quyền
    -- của bảng nối, nên dòng người hỏi không thấy không chiếm chỗ.
    EXECUTE format(
        'CREATE FUNCTION %1$I.%2$I(hasura_session json, q text) RETURNS SETOF %1$I.%3$I LANGUAGE sql STABLE AS $f$ '
        'SELECT l.* FROM platform.file_texts_search(hasura_session, q) WITH ORDINALITY AS t '
        'JOIN %1$I.%3$I AS l ON l.%4$I = t.file_id AND l.%5$I = t.tenant_id '
        'ORDER BY t.ordinality $f$',
        schema_name, table_name || '_file_search', table_name, file_column, tenant_column);
END
$$;

-- migrate:down
DROP FUNCTION platform.file_text_attach(regclass, text, text);
DROP FUNCTION platform.file_text_detach(regclass);
