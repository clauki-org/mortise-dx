-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Kiểm thương hiệu của org ở mức CSDL (ADR 0108): chỉ tenant gốc có bản ghi, logo tải lên phải là ảnh PNG, WebP đã quét
-- sạch, không quá 512 KB, của chính org, và trường logo phải trỏ đúng tệp đó; mỗi lần ghi có dòng nhật ký với người sửa.
-- Chạy bằng superuser trong một giao dịch rồi ROLLBACK, nên không để lại gì; scripts/smoke.sh gọi.
\set ON_ERROR_STOP 1
BEGIN;

CREATE FUNCTION pg_temp.rejects(name text, statement text, pattern text) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    BEGIN
        EXECUTE statement;
    EXCEPTION WHEN OTHERS THEN
        IF SQLERRM !~ pattern THEN
            RAISE EXCEPTION 'FAIL %: lỗi khác mong đợi: %', name, SQLERRM;
        END IF;
        RAISE NOTICE 'PASS %', name;
        RETURN;
    END;
    RAISE EXCEPTION 'FAIL %: câu lệnh được nhận, mong bị từ chối', name;
END
$$;

CREATE FUNCTION pg_temp.expect(name text, actual text, wanted text) RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    IF actual IS DISTINCT FROM wanted THEN
        RAISE EXCEPTION 'FAIL %: muốn %, nhận %', name, wanted, actual;
    END IF;
    RAISE NOTICE 'PASS %', name;
END
$$;

-- Câu ghi như workflow-api ghi: một dòng cho mỗi tenant gốc, ghi lại thì sửa.
CREATE FUNCTION pg_temp.put(tenant text, logo text, file uuid) RETURNS text
LANGUAGE sql AS $$
    SELECT format('INSERT INTO core.org_branding (tenant_id, branding, logo_file_id, updated_by, updated_by_name)
                   VALUES (%L, %L::jsonb, %L::uuid, %L, %L)
                   ON CONFLICT (tenant_id) DO UPDATE SET branding = EXCLUDED.branding,
                       logo_file_id = EXCLUDED.logo_file_id',
                  tenant, jsonb_build_object('name', 'Org thử', 'short_name', 'Thử', 'color', 'blue')
                      || CASE WHEN logo IS NULL THEN '{}'::jsonb ELSE jsonb_build_object('logo', logo) END,
                  file, 's-ob', 'admin.ob')
$$;

INSERT INTO core.tenants (id, name, parent_id) VALUES
    ('ob-root', 'Gốc thử', NULL), ('ob-child', 'Con thử', 'ob-root'), ('ob-other', 'Gốc khác', NULL);
INSERT INTO core.files (id, tenant_id, name, content_type, size, sha256, uploaded_by, status) VALUES
    ('00000000-0000-4000-8000-000000000001', 'ob-root', 'logo.png', 'image/png', 2048, repeat('a', 64), 's', 'clean'),
    ('00000000-0000-4000-8000-000000000002', 'ob-other', 'logo.png', 'image/png', 2048, repeat('a', 64), 's', 'clean'),
    ('00000000-0000-4000-8000-000000000003', 'ob-root', 'logo.svg', 'image/svg+xml', 2048, repeat('a', 64), 's', 'clean'),
    ('00000000-0000-4000-8000-000000000004', 'ob-root', 'logo.png', 'image/png', 2048, repeat('a', 64), 's',
     'unscanned'),
    ('00000000-0000-4000-8000-000000000005', 'ob-root', 'lon.png', 'image/png', 524289, repeat('a', 64), 's', 'clean');

SELECT pg_temp.rejects('Tenant con không có thương hiệu riêng', pg_temp.put('ob-child', NULL, NULL), 'chỉ tenant gốc');
SELECT pg_temp.rejects('Logo là tệp của tenant khác',
    pg_temp.put('ob-root', '/brand/org-logo-00000000-0000-4000-8000-000000000002.png',
                '00000000-0000-4000-8000-000000000002'), 'không phải ảnh PNG, WebP');
SELECT pg_temp.rejects('Logo SVG tải lên',
    pg_temp.put('ob-root', '/brand/org-logo-00000000-0000-4000-8000-000000000003.svg+xml',
                '00000000-0000-4000-8000-000000000003'), 'không phải ảnh PNG, WebP');
SELECT pg_temp.rejects('Logo chưa quét',
    pg_temp.put('ob-root', '/brand/org-logo-00000000-0000-4000-8000-000000000004.png',
                '00000000-0000-4000-8000-000000000004'), 'không phải ảnh PNG, WebP');
SELECT pg_temp.rejects('Logo quá 512 KB',
    pg_temp.put('ob-root', '/brand/org-logo-00000000-0000-4000-8000-000000000005.png',
                '00000000-0000-4000-8000-000000000005'), 'không phải ảnh PNG, WebP');
SELECT pg_temp.rejects('Trường logo trỏ tệp khác với logo_file_id',
    pg_temp.put('ob-root', '/brand/org-logo-00000000-0000-4000-8000-000000000002.png',
                '00000000-0000-4000-8000-000000000001'), 'không trỏ tới tệp');
SELECT pg_temp.rejects('Tên tệp tải lên mà không có logo_file_id',
    pg_temp.put('ob-root', '/brand/org-logo-00000000-0000-4000-8000-000000000001.png', NULL), 'thiếu logo_file_id');

SELECT set_config('mortise.actor', 's-ob', true);
DO $$ BEGIN EXECUTE pg_temp.put('ob-root', '/brand/logo.svg', NULL); END $$;
DO $$ BEGIN
    EXECUTE pg_temp.put('ob-root', '/brand/org-logo-00000000-0000-4000-8000-000000000001.png',
                        '00000000-0000-4000-8000-000000000001');
END $$;
SELECT pg_temp.expect('Logo PNG sạch của org được nhận, ghi lại thì sửa dòng cũ',
    (SELECT count(*) || ' ' || (branding ->> 'logo') FROM core.org_branding WHERE tenant_id = 'ob-root'
     GROUP BY branding),
    '1 /brand/org-logo-00000000-0000-4000-8000-000000000001.png');
SELECT pg_temp.expect('Nhật ký ghi lần tạo và lần sửa với người sửa',
    (SELECT string_agg(op || ' ' || actor, ',' ORDER BY id) FROM core.audit_log
     WHERE table_name = 'core.org_branding' AND tenant_id = 'ob-root'),
    'INSERT s-ob,UPDATE s-ob');

ROLLBACK;
