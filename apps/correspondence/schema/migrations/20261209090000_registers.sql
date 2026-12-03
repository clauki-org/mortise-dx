-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Migration đầu tiên của gói công văn: cấu hình ký hiệu của đơn vị, loại văn bản, sổ văn bản đến, sổ văn bản đi và tệp
-- đính kèm của hai sổ. Bảng theo dõi migration nằm ngoài lược đồ (public.correspondence_schema_migrations, ADR 0005).
-- Gói chỉ gồm khai báo (ADR 0022): không hàm, không trigger; nhật ký qua core.audit_attach (ADR 0009), cột sửa cuối qua
-- platform.row_version_attach (ADR 0067). Ai ghi được dòng nào nằm ở hasura/tables.yaml; ở đây chỉ là luật mọi vai trò
-- phải theo, kể cả khi lệnh đi thẳng qua GraphQL.
--
-- Số đến và số văn bản đi do văn thư, người duyệt gõ, CSDL chặn trùng trong một năm: cấp số tự động cần hàm hay
-- trigger, gói khai báo không có. Ký hiệu của văn bản đi do view outgoing_references ghép từ cấu hình của đơn vị, nên
-- mỗi org đặt chữ viết tắt của mình, không có tên đơn vị nào viết trong gói.

-- migrate:up
CREATE SCHEMA app_correspondence;

-- Cấu hình của đơn vị, mỗi tenant một dòng: chữ viết tắt tên đơn vị dùng trong ký hiệu văn bản đi.
CREATE TABLE app_correspondence.settings (
    tenant_id  text PRIMARY KEY REFERENCES core.tenants (id) ON DELETE RESTRICT,
    -- Chữ in hoa, số và gạch nối, như "UBND" hay "LN": ký hiệu nối các nhóm chữ bằng gạch nối.
    org_code   text NOT NULL CHECK (org_code ~ '^[A-ZĐ0-9]+(-[A-ZĐ0-9]+)*$' AND length(org_code) <= 30),
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- Loại văn bản của đơn vị. abbreviation là chữ viết tắt tên loại trong ký hiệu (Quyết định: QĐ); để trống với công văn,
-- loại mà ký hiệu dùng chữ viết tắt tên đơn vị và đơn vị soạn thảo thay cho tên loại.
CREATE TABLE app_correspondence.doc_types (
    tenant_id    text NOT NULL REFERENCES core.tenants (id) ON DELETE RESTRICT,
    code         text NOT NULL CHECK (code ~ '^[a-z0-9]+(-[a-z0-9]+)*$' AND length(code) <= 50),
    label        text NOT NULL CHECK (btrim(label) <> '' AND length(label) <= 100),
    abbreviation text CHECK (abbreviation ~ '^[A-ZĐa-z0-9]+$' AND length(abbreviation) <= 10),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, code)
);

-- Sổ văn bản đến. Số đến do văn thư gõ, liên tiếp trong năm của ngày đến; chỉ mục bên dưới chặn hai văn bản cùng số
-- đến trong một năm.
CREATE TABLE app_correspondence.incoming (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       text NOT NULL REFERENCES core.tenants (id) ON DELETE RESTRICT,
    arrival_no      integer NOT NULL CHECK (arrival_no > 0),
    received_on     date NOT NULL DEFAULT current_date,
    sender          text NOT NULL CHECK (btrim(sender) <> '' AND length(sender) <= 300),
    -- Số và ký hiệu ghi trên văn bản của nơi gửi, chép nguyên văn.
    doc_ref         text CHECK (btrim(doc_ref) <> '' AND length(doc_ref) <= 100),
    doc_date        date,
    type_code       text,
    summary         text NOT NULL CHECK (btrim(summary) <> '' AND length(summary) <= 1000),
    -- sub và tên đăng nhập trong token của người vào sổ, do quyền thêm dòng đặt (set), trình duyệt không gửi.
    created_by      text NOT NULL CHECK (created_by <> ''),
    created_by_name text NOT NULL DEFAULT '',
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, type_code) REFERENCES app_correspondence.doc_types (tenant_id, code) ON DELETE RESTRICT,
    -- Đích của khóa ngoại ghép từ bảng tệp đính kèm.
    UNIQUE (tenant_id, id)
);
CREATE UNIQUE INDEX incoming_arrival_no ON app_correspondence.incoming
    (tenant_id, (EXTRACT(YEAR FROM received_on)), arrival_no);

-- Sổ văn bản đi. Người lập (vai trò user) soạn bản nháp; người duyệt (manager) khác người lập gõ số, ngày rồi phát hành,
-- và thành người ký. Hasura chặn người lập tự phát hành; hai ràng buộc CHECK chặn lại ở CSDL.
CREATE TABLE app_correspondence.outgoing (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       text NOT NULL REFERENCES core.tenants (id) ON DELETE RESTRICT,
    type_code       text NOT NULL,
    -- Chữ viết tắt đơn vị soạn thảo hay lĩnh vực, chỉ dùng trong ký hiệu của công văn, như "VP".
    drafting_unit   text CHECK (drafting_unit ~ '^[A-ZĐ0-9]+(-[A-ZĐ0-9]+)*$' AND length(drafting_unit) <= 20),
    summary         text NOT NULL CHECK (btrim(summary) <> '' AND length(summary) <= 1000),
    recipients      text NOT NULL CHECK (btrim(recipients) <> '' AND length(recipients) <= 1000),
    -- Chữ tự do trỏ tới văn bản đến được trả lời (số đến, số và ký hiệu): gói không nối bấm được giữa hai sổ.
    related_label   text CHECK (length(related_label) <= 200),
    status          text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'issued')),
    number          integer CHECK (number > 0),
    issued_on       date,
    -- Người ký là người duyệt phát hành: sub và tên đăng nhập do quyền sửa của manager đặt từ token.
    signer_id       text CHECK (signer_id <> ''),
    signer_name     text,
    created_by      text NOT NULL CHECK (created_by <> ''),
    created_by_name text NOT NULL DEFAULT '',
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, type_code) REFERENCES app_correspondence.doc_types (tenant_id, code) ON DELETE RESTRICT,
    UNIQUE (tenant_id, id),
    -- Văn bản đã phát hành phải có số, ngày và người ký.
    CONSTRAINT outgoing_issued_complete CHECK (
        status <> 'issued' OR (number IS NOT NULL AND issued_on IS NOT NULL AND signer_id IS NOT NULL)),
    -- Người lập không tự ký, chặn ở CSDL: người ký không là người lập, dù lệnh sửa lọt qua lớp quyền.
    CONSTRAINT outgoing_four_eyes CHECK (signer_id IS NULL OR signer_id <> created_by)
);
-- Số văn bản đi duy nhất trong năm ban hành của đơn vị; bản nháp chưa có số.
CREATE UNIQUE INDEX outgoing_number ON app_correspondence.outgoing
    (tenant_id, (EXTRACT(YEAR FROM issued_on)), number) WHERE number IS NOT NULL;

-- Tệp của hai sổ: bản quét văn bản đến, tệp kết quả xử lý, bản văn bản đi. Mỗi dòng nối một dòng của sổ với một tệp đã
-- qua quét mã độc (core.files, ADR 0041). Không ai sửa hay xóa dòng nối (hasura/tables.yaml): tệp đã đính kèm là hồ sơ.
CREATE TABLE app_correspondence.incoming_files (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       text NOT NULL,
    incoming_id     uuid NOT NULL,
    file_id         uuid NOT NULL REFERENCES core.files (id) ON DELETE RESTRICT,
    note            text CHECK (length(note) <= 500),
    created_by      text NOT NULL CHECK (created_by <> ''),
    created_by_name text NOT NULL DEFAULT '',
    created_at      timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, incoming_id) REFERENCES app_correspondence.incoming (tenant_id, id) ON DELETE CASCADE,
    UNIQUE (tenant_id, incoming_id, file_id)
);

CREATE TABLE app_correspondence.outgoing_files (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       text NOT NULL,
    outgoing_id     uuid NOT NULL,
    file_id         uuid NOT NULL REFERENCES core.files (id) ON DELETE RESTRICT,
    note            text CHECK (length(note) <= 500),
    created_by      text NOT NULL CHECK (created_by <> ''),
    created_by_name text NOT NULL DEFAULT '',
    created_at      timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, outgoing_id) REFERENCES app_correspondence.outgoing (tenant_id, id) ON DELETE CASCADE,
    UNIQUE (tenant_id, outgoing_id, file_id)
);

CREATE INDEX incoming_tenant_received ON app_correspondence.incoming (tenant_id, received_on DESC);
CREATE INDEX outgoing_tenant_status ON app_correspondence.outgoing (tenant_id, status);

SELECT core.audit_attach('app_correspondence.settings');
SELECT core.audit_attach('app_correspondence.doc_types');
SELECT core.audit_attach('app_correspondence.incoming');
SELECT core.audit_attach('app_correspondence.outgoing');
SELECT core.audit_attach('app_correspondence.incoming_files');
SELECT core.audit_attach('app_correspondence.outgoing_files');
SELECT platform.row_version_attach('app_correspondence.settings');
SELECT platform.row_version_attach('app_correspondence.doc_types');
SELECT platform.row_version_attach('app_correspondence.incoming');
SELECT platform.row_version_attach('app_correspondence.outgoing');

-- Số và ký hiệu của văn bản đi đã phát hành, ghép theo cấu hình của đơn vị: số có ít nhất hai chữ số (lpad với độ dài
-- cố định cắt số dài hơn, nên độ dài là số lớn hơn giữa 2 và số chữ số), rồi "/", rồi ký
-- hiệu. Loại có chữ viết tắt: <loại>-<đơn vị>, như 05/QĐ-UBND. Công văn (loại không có chữ viết tắt): <đơn vị>-<đơn vị
-- soạn thảo>, như 12/UBND-VP. Đơn vị chưa có dòng cấu hình thì không có ký hiệu (NULL), danh mục để trống ô đó.
CREATE VIEW app_correspondence.outgoing_references AS
SELECT o.id, o.tenant_id,
       lpad(o.number::text, greatest(2, length(o.number::text)), '0') || '/' ||
       CASE WHEN t.abbreviation IS NULL THEN s.org_code || coalesce('-' || o.drafting_unit, '')
            ELSE t.abbreviation || '-' || s.org_code END AS reference
FROM app_correspondence.outgoing o
JOIN app_correspondence.doc_types t ON t.tenant_id = o.tenant_id AND t.code = o.type_code
JOIN app_correspondence.settings s ON s.tenant_id = o.tenant_id
WHERE o.status = 'issued';

-- migrate:down
-- CASCADE xóa bảng, view cùng phần nhật ký và cột sửa cuối gắn trên chúng; dòng đã ghi trong core.audit_log vẫn còn.
DROP SCHEMA app_correspondence CASCADE;
