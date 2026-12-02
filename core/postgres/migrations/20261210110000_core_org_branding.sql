-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Thương hiệu của org chỉnh trên trang "Thương hiệu" (ADR 0108). Mỗi tenant gốc có tối đa một dòng; workflow-api ghi
-- dòng của tenant gốc khai ở MORTISE_ORG_TENANT và phục vụ nó trước khi đăng nhập (/v1/branding). Không có dòng thì
-- giao diện, trang đăng nhập dùng branding.json của thư mục thương hiệu như trước. Nội dung cột `branding` đúng
-- contracts/branding.schema.json; workflow-api kiểm dạng trước khi ghi, trigger dưới đây chỉ giữ các luật mà một lần ghi
-- sai sẽ biến thành lỗ hổng: tenant con không có thương hiệu riêng, logo tải lên phải là ảnh đã quét sạch do chính người
-- sửa tải lên (logo đang dùng thì giữ được khi quản trị khác sửa phần còn lại).

-- migrate:up
CREATE TABLE core.org_branding (
    tenant_id       text PRIMARY KEY REFERENCES core.tenants (id),
    branding        jsonb NOT NULL CHECK (jsonb_typeof(branding) = 'object'),
    -- Logo tải qua files-api; NULL khi logo là tệp trong thư mục thương hiệu (/brand/<tệp>) hay không có logo.
    logo_file_id    uuid REFERENCES core.files (id),
    -- sub và tên đăng nhập trong token của người sửa gần nhất; nhật ký thay đổi (ADR 0009) giữ mọi lần sửa trước.
    updated_by      text NOT NULL,
    updated_by_name text NOT NULL,
    updated_at      timestamptz NOT NULL DEFAULT now()
);

-- Logo tải lên chỉ là PNG hay WebP: SVG chạy được script khi mở thẳng, và ClamAV không làm SVG an toàn. Cỡ 512 KB đủ cho
-- logo 512px, giữ trang chào nhẹ cho người mở lần đầu. Chỉ nhận tệp do chính người sửa tải lên: tệp khác của tenant
-- (văn bản, ảnh hồ sơ) không thành ảnh công khai trước đăng nhập. SECURITY DEFINER vì workflow-api không được đọc
-- core.files; search_path cố định để người gọi không chen được hàm hay bảng cùng tên.
CREATE FUNCTION core.org_branding_guard() RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog
AS $$
DECLARE
    file core.files;
    logo text := NEW.branding ->> 'logo';
BEGIN
    IF NOT EXISTS (SELECT 1 FROM core.tenants WHERE id = NEW.tenant_id AND parent_id IS NULL) THEN
        RAISE EXCEPTION 'Tenant % có tenant cha hay không có; chỉ tenant gốc có thương hiệu', NEW.tenant_id;
    END IF;
    IF NEW.logo_file_id IS NULL THEN
        IF logo LIKE '/brand/org-logo-%' THEN
            RAISE EXCEPTION 'Logo % là tệp tải lên nhưng thiếu logo_file_id', logo;
        END IF;
        RETURN NEW;
    END IF;
    SELECT * INTO file FROM core.files WHERE id = NEW.logo_file_id;
    IF file.tenant_id IS DISTINCT FROM NEW.tenant_id OR file.status <> 'clean'
        OR file.content_type NOT IN ('image/png', 'image/webp') OR file.size > 524288 THEN
        RAISE EXCEPTION 'Logo % không phải ảnh PNG, WebP đã quét sạch, tối đa 512 KB, của tenant %',
            NEW.logo_file_id, NEW.tenant_id;
    END IF;
    -- Logo đang dùng thì giữ được. Xét theo dòng đang có chứ không theo TG_OP: INSERT ... ON CONFLICT DO UPDATE chạy
    -- trigger BEFORE INSERT trước cả khi gặp dòng trùng.
    IF NOT EXISTS (SELECT 1 FROM core.org_branding b
                   WHERE b.tenant_id = NEW.tenant_id AND b.logo_file_id = NEW.logo_file_id)
        AND file.uploaded_by IS DISTINCT FROM NEW.updated_by THEN
        RAISE EXCEPTION 'Logo % không do người sửa % tải lên', NEW.logo_file_id, NEW.updated_by;
    END IF;
    IF logo IS DISTINCT FROM format('/brand/org-logo-%s.%s', NEW.logo_file_id, split_part(file.content_type, '/', 2))
    THEN
        RAISE EXCEPTION 'Trường logo % không trỏ tới tệp %', logo, NEW.logo_file_id;
    END IF;
    RETURN NEW;
END
$$;

CREATE TRIGGER org_branding_guard BEFORE INSERT OR UPDATE ON core.org_branding
    FOR EACH ROW EXECUTE FUNCTION core.org_branding_guard();
SELECT core.audit_attach('core.org_branding');

-- workflow-api kiểm logo trước khi ghi để trả lời rõ cho trang, mà không có quyền đọc core.files: hàm chỉ trả bốn cột
-- của một tệp thuộc đúng tenant đã cho.
CREATE FUNCTION core.brand_logo_file(file_id uuid, tenant text)
RETURNS TABLE (uploaded_by text, content_type text, size bigint, status text)
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog
AS $$
    SELECT f.uploaded_by, f.content_type, f.size, f.status FROM core.files f
    WHERE f.id = file_id AND f.tenant_id = tenant
$$;
REVOKE ALL ON FUNCTION core.brand_logo_file(uuid, text) FROM PUBLIC;

-- workflow-api ghi, xóa (về branding.json) và kiểm tệp logo qua hàm trên; files-api chỉ đọc để biết tệp nào là logo
-- đang dùng, được phục vụ không cần token.
GRANT SELECT, INSERT, UPDATE, DELETE ON core.org_branding TO workflow_api;
GRANT EXECUTE ON FUNCTION core.brand_logo_file(uuid, text) TO workflow_api;
GRANT SELECT ON core.org_branding TO files_api;

-- migrate:down
REVOKE SELECT ON core.org_branding FROM files_api;
REVOKE EXECUTE ON FUNCTION core.brand_logo_file(uuid, text) FROM workflow_api;
REVOKE SELECT, INSERT, UPDATE, DELETE ON core.org_branding FROM workflow_api;
SELECT core.audit_detach('core.org_branding');
DROP TABLE core.org_branding;
DROP FUNCTION core.brand_logo_file(uuid, text);
DROP FUNCTION core.org_branding_guard();
