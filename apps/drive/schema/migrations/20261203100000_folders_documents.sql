-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Migration đầu tiên của gói ổ đĩa đơn vị: thư mục → tài liệu → các bản tệp của tài liệu. Bảng theo dõi migration
-- nằm ngoài lược đồ (public.drive_schema_migrations, ADR 0005). Gói chỉ gồm khai báo (ADR 0022): nhật ký qua
-- core.audit_attach (ADR 0009), cột sửa cuối qua platform.row_version_attach (ADR 0067). Ai thấy, ai ghi được dòng
-- nào nằm ở hasura/tables.yaml; ở đây chỉ là những luật CSDL tự giữ dù lệnh đi thẳng qua GraphQL.

-- migrate:up
CREATE SCHEMA app_drive;

-- Thư mục một cấp. kind quyết định ai nộp được tài liệu (hasura/tables.yaml): shared chỉ lãnh đạo, quản trị; open mọi
-- người trong đơn vị; private chỉ người tạo thấy và nộp. Tài liệu nối về thư mục bằng mã, để dữ liệu demo và cấu hình
-- danh mục không phải biết id sinh tự động. Mã duy nhất trong tenant kể cả thư mục riêng: người đặt trùng mã thư mục
-- riêng của người khác bị từ chối, nên chỉ biết được là mã đó đã có, không đọc được gì trong thư mục.
CREATE TABLE app_drive.folders (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       text NOT NULL REFERENCES core.tenants (id) ON DELETE RESTRICT,
    code            text NOT NULL CHECK (code <> '' AND length(code) <= 50),
    name            text NOT NULL CHECK (name <> '' AND length(name) <= 200),
    kind            text NOT NULL CHECK (kind IN ('shared', 'open', 'private')),
    -- sub và tên đăng nhập trong token của người tạo, do quyền thêm dòng đặt (set), trình duyệt không gửi. Token
    -- không có tên thì Hasura đặt chuỗi rỗng, nên tên không bắt buộc khác rỗng.
    created_by      text NOT NULL CHECK (created_by <> ''),
    created_by_name text NOT NULL DEFAULT '',
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, code)
);

-- Tài liệu trong thư mục. Văn bản đang hiệu lực phải có số, để chỉ mục bên dưới so được; bản nháp và tài liệu không
-- có số (biểu mẫu, ghi chép) để trống doc_no.
CREATE TABLE app_drive.documents (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       text NOT NULL,
    folder_code     text NOT NULL,
    title           text NOT NULL CHECK (title <> '' AND length(title) <= 300),
    doc_no          text CHECK (doc_no <> '' AND length(doc_no) <= 100),
    status          text NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'effective', 'superseded')),
    issued_on       date,
    created_by      text NOT NULL CHECK (created_by <> ''),
    created_by_name text NOT NULL DEFAULT '',
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT documents_effective_numbered CHECK (status <> 'effective' OR doc_no IS NOT NULL),
    -- Khóa ngoại ghép kèm tenant_id: không đặt được tài liệu vào thư mục của tenant khác dù lớp API có lọt. RESTRICT:
    -- xóa thư mục còn tài liệu bị từ chối.
    FOREIGN KEY (tenant_id, folder_code) REFERENCES app_drive.folders (tenant_id, code) ON DELETE RESTRICT,
    -- Đích của khóa ngoại ghép từ bảng các bản tệp.
    UNIQUE (tenant_id, id)
);

-- Mỗi số văn bản chỉ một bản đang hiệu lực trong đơn vị: ban hành bản thay thế thì phải chuyển bản cũ sang "đã thay
-- thế" trước. Chỉ mục xét cả tài liệu trong thư mục riêng; người thường không đặt được trạng thái hiệu lực (quyền
-- Hasura), nên thư mục riêng không chặn được số của lãnh đạo.
CREATE UNIQUE INDEX documents_one_effective ON app_drive.documents (tenant_id, doc_no) WHERE status = 'effective';

-- Các bản tệp của một tài liệu: mỗi dòng nối tài liệu với một tệp đã qua quét mã độc của files-api (core.files, ADR
-- 0041). Không có quyền sửa hay xóa dòng (hasura/tables.yaml): bản mới là một dòng thêm, bản cũ vẫn còn.
CREATE TABLE app_drive.document_files (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       text NOT NULL,
    document_id     uuid NOT NULL,
    -- Khóa ngoại một cột như các gói khác: core.files không có UNIQUE (tenant_id, id) và gói không sửa lược đồ core.
    -- Tệp của tenant khác gắn vào đây cũng không mở được, vì files-api chỉ trả tệp của tenant trong token.
    file_id         uuid NOT NULL REFERENCES core.files (id) ON DELETE RESTRICT,
    note            text CHECK (length(note) <= 500),
    created_by      text NOT NULL CHECK (created_by <> ''),
    created_by_name text NOT NULL DEFAULT '',
    created_at      timestamptz NOT NULL DEFAULT now(),
    -- CASCADE: dòng nối không xóa riêng được, nên xóa tài liệu (chỉ bản nháp, chỉ quản trị) kéo theo; tệp vẫn ở
    -- core.files và nhật ký giữ dòng đã xóa.
    FOREIGN KEY (tenant_id, document_id) REFERENCES app_drive.documents (tenant_id, id) ON DELETE CASCADE,
    -- Gửi lại cùng lệnh thêm dòng sau khi mất phản hồi không tạo bản thứ hai.
    UNIQUE (tenant_id, document_id, file_id)
);

SELECT core.audit_attach('app_drive.folders');
SELECT core.audit_attach('app_drive.documents');
SELECT core.audit_attach('app_drive.document_files');
SELECT platform.row_version_attach('app_drive.documents');

-- migrate:down
-- CASCADE xóa bảng cùng phần nhật ký và cột sửa cuối gắn trên chúng; dòng đã ghi trong core.audit_log vẫn còn.
DROP SCHEMA app_drive CASCADE;
