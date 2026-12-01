-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Kho lạnh theo lịch (ADR 0087, bổ sung ADR 0014). Ba bảng của cold-archive:
--   core.cold_sources  khai báo `archive` trong app.yaml của gói đã cài; scripts/app-deploy.py ghi khi cài, xóa khi gỡ
--   core.cold_exports  mỗi tệp Parquet đã kiểm của dữ liệu nghiệp vụ đã đóng hay số đo thiết bị; chỉ thêm
--   core.cold_runs     mỗi lần chạy theo lịch hay bằng tay: bắt đầu, kết thúc, số dòng theo nguồn, kết quả kiểm

-- migrate:up
CREATE TABLE core.cold_sources (
    app              text NOT NULL,
    -- Lược đồ của gói (database.schema trong app.yaml) và bảng hay view trong đó giữ bản ghi đã đóng.
    db_schema        text NOT NULL CHECK (db_schema ~ '^app_[a-z0-9_]+$'),
    relation         text NOT NULL CHECK (relation ~ '^[a-z_][a-z0-9_]*$'),
    key_column       text NOT NULL CHECK (key_column ~ '^[a-z_][a-z0-9_]*$'),
    closed_at_column text NOT NULL CHECK (closed_at_column ~ '^[a-z_][a-z0-9_]*$'),
    after_days       integer NOT NULL CHECK (after_days >= 1),
    -- Mặc định giữ dòng trong CSDL nóng; chỉ xóa khi gói khai rõ (ADR 0087).
    delete_hot       boolean NOT NULL DEFAULT false,
    updated_at       timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (app, relation)
);

CREATE TABLE core.cold_exports (
    id           bigserial PRIMARY KEY,
    kind         text NOT NULL CHECK (kind IN ('closed', 'readings')),
    -- closed: gói và bảng hay view nguồn; readings: tenant của Scorpio.
    app          text,
    relation     text,
    tenant_id    text,
    -- Khoảng thời gian của tệp: closed là mốc đóng (cũ hơn window_end); readings là [window_start, window_end) theo
    -- observedAt, và window_end của tệp cuối là chỗ lần sau bắt đầu.
    window_start timestamptz,
    window_end   timestamptz NOT NULL,
    rows         integer NOT NULL CHECK (rows > 0),
    deleted      integer NOT NULL DEFAULT 0,
    object_key   text NOT NULL UNIQUE,
    -- SHA-256 của tệp, và SHA-256 của danh sách băm từng dòng (hex, sắp xếp, nối bằng xuống dòng).
    file_sha256  bytea NOT NULL CHECK (octet_length(file_sha256) = 32),
    rows_sha256  bytea NOT NULL CHECK (octet_length(rows_sha256) = 32),
    created_at   timestamptz NOT NULL DEFAULT now(),
    CHECK ((kind = 'closed' AND app IS NOT NULL AND relation IS NOT NULL)
        OR (kind = 'readings' AND tenant_id IS NOT NULL))
);
CREATE INDEX cold_exports_readings ON core.cold_exports (tenant_id, window_end) WHERE kind = 'readings';
CREATE INDEX cold_exports_closed ON core.cold_exports (app, relation) WHERE kind = 'closed';

-- Chỉ thêm, như core.audit_segments: truy vấn gộp chỉ đọc tệp có dòng ở đây, nên xóa dòng là giấu tệp.
CREATE TRIGGER cold_exports_append_only BEFORE UPDATE OR DELETE ON core.cold_exports
    FOR EACH ROW EXECUTE FUNCTION core.audit_refuse();

CREATE TABLE core.cold_runs (
    id          bigserial PRIMARY KEY,
    -- schedule: dịch vụ cold-scheduler; manual: make cold-run.
    trigger     text NOT NULL CHECK (trigger IN ('schedule', 'manual')),
    started_at  timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    -- NULL khi đang chạy hay tiến trình chết giữa chừng; false khi có nguồn lỗi hay kiểm không khớp.
    ok          boolean,
    -- Mỗi nguồn một mục: số dòng xuất, số dòng xóa, kết quả kiểm, lỗi nếu có.
    report      jsonb NOT NULL DEFAULT '[]'
);

-- Bản JSON chuẩn của một dòng, nguồn của băm từng dòng. Chữ của timestamptz, interval và số thực trong to_jsonb tùy
-- TimeZone, IntervalStyle và extra_float_digits của phiên; cold-archive băm cùng một dòng qua hai phiên khác nhau (DuckDB
-- đọc PostgreSQL lúc xuất, pg8000 lúc đối chiếu và xóa), nên cố định ba thiết lập ở đây. Thiếu bước này thì cùng một
-- dòng có hai băm, và dòng không bao giờ được xóa hay đối chiếu khớp.
CREATE FUNCTION core.cold_row_json(r anyelement) RETURNS text
LANGUAGE sql STABLE
SET TimeZone = 'UTC'
SET IntervalStyle = 'postgres'
SET extra_float_digits = 1
AS $$ SELECT to_jsonb(r)::text $$;

-- migrate:down
DROP FUNCTION core.cold_row_json(anyelement);
DROP TABLE core.cold_runs;
DROP TABLE core.cold_exports;
DROP TABLE core.cold_sources;
