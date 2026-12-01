-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Kho dữ liệu tổng hợp trên kho lạnh (ADR 0095). cold-archive dựng bảng tổng hợp sau mỗi lần chạy kho lạnh, mỗi
-- bảng mỗi tenant một tệp Parquet, và ghi tệp vào core.lake_files. lake-api (route /v1/lake) đọc tệp mới nhất của
-- từng bảng và tenant, và đọc dòng gốc đã lưu trữ qua core.cold_exports, bằng vai trò lake_api chỉ đọc.

-- migrate:up
CREATE TABLE core.lake_files (
    id           bigserial PRIMARY KEY,
    -- Danh sách cố định, cùng danh sách với core/cold-archive/app/lake.py; thêm bảng là quyết định về quyền (ADR 0095).
    aggregate    text NOT NULL CHECK (aggregate IN ('readings_daily', 'closed_monthly', 'audit_daily')),
    tenant_id    text NOT NULL,
    rows         integer NOT NULL CHECK (rows >= 0),
    object_key   text NOT NULL UNIQUE CHECK (object_key ~ '^lake/[a-z_]+/[a-z0-9-]+/[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}\.parquet$'),
    file_sha256  bytea NOT NULL CHECK (octet_length(file_sha256) = 32),
    -- SHA-256 của nội dung các dòng: lần dựng sau giống hệt thì không ghi tệp mới.
    rows_sha256  bytea NOT NULL CHECK (octet_length(rows_sha256) = 32),
    built_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX lake_files_latest ON core.lake_files (aggregate, tenant_id, id DESC);

-- Chỉ thêm, như core.cold_exports: lake-api đọc tệp có dòng ở đây, nên sửa dòng là tráo tệp.
CREATE TRIGGER lake_files_append_only BEFORE UPDATE OR DELETE ON core.lake_files
    FOR EACH ROW EXECUTE FUNCTION core.audit_refuse();

-- Vai trò lake_api do core/postgres/roles.sh tạo trước migration. Chỉ đọc danh mục tệp và quan hệ cha con của tenant;
-- không đọc bảng nghiệp vụ nào, nên dịch vụ bị chiếm cũng không đọc được CSDL nóng.
GRANT USAGE ON SCHEMA core TO lake_api;
GRANT SELECT ON core.lake_files, core.cold_exports, core.cold_sources, core.audit_concealed TO lake_api;
GRANT SELECT (id, parent_id) ON core.tenants TO lake_api;

-- migrate:down
REVOKE ALL ON core.lake_files, core.cold_exports, core.cold_sources, core.audit_concealed FROM lake_api;
REVOKE ALL ON core.tenants FROM lake_api;
REVOKE USAGE ON SCHEMA core FROM lake_api;
DROP TABLE core.lake_files;
