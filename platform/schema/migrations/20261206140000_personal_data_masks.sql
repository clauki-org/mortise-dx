-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Che dữ liệu cá nhân (ADR 0094): một hàm cho mỗi kiểu che mà gói khai ở `personal_data` của app.yaml. Gói viết
-- computed field cho từng cột (hàm nhận dòng của bảng, gọi hàm ở đây) và Hasura cho vai trò không được đọc bản gốc
-- đọc computed field đó thay cho cột. Che ở CSDL nên danh mục, tệp xuất, trợ lý và mọi bên đọc qua Hasura nhận cùng
-- một bản đã che; không bên nào phải tự che. Hàm IMMUTABLE, tên kèm lược đồ: kết quả chỉ phụ thuộc giá trị vào.

-- migrate:up

-- Số điện thoại: giữ hai chữ số đầu và ba chữ số cuối, chữ số giữa thành *, giữ dấu cách và dấu chấm như bản gốc
-- ("0912 345 678" thành "09** *** 678"). Dưới sáu chữ số thì giữ lại năm chữ số là gần đủ cả số, nên che hết.
CREATE FUNCTION platform.mask_phone(value text) RETURNS text
LANGUAGE plpgsql IMMUTABLE STRICT PARALLEL SAFE
AS $$
DECLARE
    total integer := pg_catalog.length(pg_catalog.regexp_replace(value, '[^0-9]', '', 'g'));
    seen integer := 0;
    result text := '';
    ch text;
BEGIN
    FOREACH ch IN ARRAY pg_catalog.regexp_split_to_array(value, '') LOOP
        IF ch ~ '[0-9]' THEN
            seen := seen + 1;
            IF total >= 6 AND (seen <= 2 OR seen > total - 3) THEN
                result := result || ch;
            ELSE
                result := result || '*';
            END IF;
        ELSE
            result := result || ch;
        END IF;
    END LOOP;
    RETURN result;
END
$$;

-- Số giấy tờ (căn cước, hộ chiếu): chỉ giữ ba ký tự chữ số cuối, đủ để người dùng đối chiếu với giấy tờ trong tay.
CREATE FUNCTION platform.mask_id_number(value text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
AS $$
    SELECT pg_catalog.repeat('*', greatest(pg_catalog.length(value) - 3, 0)) || pg_catalog.right(value, 3)
$$;

-- Email: giữ ký tự đầu và tên miền, phần còn lại của tên hộp thư thành ba dấu * để không lộ độ dài.
CREATE FUNCTION platform.mask_email(value text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
AS $$
    SELECT CASE WHEN pg_catalog.strpos(value, '@') > 1
        THEN pg_catalog.left(value, 1) || '***' || pg_catalog.substr(value, pg_catalog.strpos(value, '@'))
        ELSE '***' END
$$;

-- Họ tên: chữ cái đầu của mỗi từ kèm dấu chấm ("Nguyễn Văn An" thành "N. V. A.").
CREATE FUNCTION platform.mask_name(value text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE
AS $$
    SELECT coalesce(pg_catalog.string_agg(pg_catalog.left(word, 1) || '.', ' ' ORDER BY n), '')
    FROM pg_catalog.regexp_split_to_table(pg_catalog.btrim(value), '\s+') WITH ORDINALITY AS t(word, n)
    WHERE word <> ''
$$;

-- migrate:down
DROP FUNCTION platform.mask_name(text);
DROP FUNCTION platform.mask_email(text);
DROP FUNCTION platform.mask_id_number(text);
DROP FUNCTION platform.mask_phone(text);
