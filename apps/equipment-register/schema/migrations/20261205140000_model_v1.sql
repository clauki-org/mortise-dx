-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Sinh bởi scripts/model_gen.py (bộ sinh 1, mẫu 1) từ model.yaml, mô hình 1.
-- Không sửa tay: sửa model.yaml rồi chạy make model-gen APP=equipment-register (ADR 0088).

-- migrate:up
CREATE SCHEMA app_equipment_register;

CREATE TABLE app_equipment_register.phong (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id text NOT NULL REFERENCES core.tenants (id) ON DELETE RESTRICT,
    ma text NOT NULL CHECK (ma <> '' AND length(ma) <= 50),
    ten text NOT NULL CHECK (ten <> '' AND length(ten) <= 200),
    tang bigint,
    dien_tich numeric(14, 2),
    ghi_chu text CHECK (length(ghi_chu) <= 4000),
    created_by text NOT NULL CHECK (created_by <> ''),
    created_by_name text CHECK (length(created_by_name) <= 200),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, ma)
);
SELECT core.audit_attach('app_equipment_register.phong');
SELECT platform.row_version_attach('app_equipment_register.phong');
SELECT platform.custom_fields_attach('app_equipment_register.phong', 'equipment-register');

CREATE TABLE app_equipment_register.thiet_bi (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id text NOT NULL REFERENCES core.tenants (id) ON DELETE RESTRICT,
    phong_id uuid NOT NULL,
    ma text NOT NULL CHECK (ma <> '' AND length(ma) <= 50),
    ten text NOT NULL CHECK (ten <> '' AND length(ten) <= 200),
    ngay_mua date,
    gia_tri numeric(14, 2),
    con_bao_hanh boolean NOT NULL DEFAULT false,
    tinh_trang text NOT NULL DEFAULT 'dang_dung' CHECK (tinh_trang IN ('dang_dung', 'hong', 'thanh_ly')),
    created_by text NOT NULL CHECK (created_by <> ''),
    created_by_name text CHECK (length(created_by_name) <= 200),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    UNIQUE (tenant_id, ma),
    FOREIGN KEY (tenant_id, phong_id) REFERENCES app_equipment_register.phong (tenant_id, id) ON DELETE RESTRICT
);
CREATE INDEX thiet_bi_phong_id ON app_equipment_register.thiet_bi (tenant_id, phong_id);
SELECT core.audit_attach('app_equipment_register.thiet_bi');
SELECT platform.row_version_attach('app_equipment_register.thiet_bi');
SELECT platform.custom_fields_attach('app_equipment_register.thiet_bi', 'equipment-register');

CREATE TABLE app_equipment_register.bao_hong (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id text NOT NULL REFERENCES core.tenants (id) ON DELETE RESTRICT,
    thiet_bi_id uuid NOT NULL,
    tieu_de text NOT NULL CHECK (tieu_de <> '' AND length(tieu_de) <= 200),
    mo_ta text NOT NULL CHECK (mo_ta <> '' AND length(mo_ta) <= 4000),
    ngay_bao date NOT NULL,
    trang_thai text NOT NULL DEFAULT 'moi' CHECK (trang_thai IN ('moi', 'dang_sua', 'xong')),
    created_by text NOT NULL CHECK (created_by <> ''),
    created_by_name text CHECK (length(created_by_name) <= 200),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, thiet_bi_id) REFERENCES app_equipment_register.thiet_bi (tenant_id, id) ON DELETE RESTRICT
);
CREATE INDEX bao_hong_thiet_bi_id ON app_equipment_register.bao_hong (tenant_id, thiet_bi_id);
SELECT core.audit_attach('app_equipment_register.bao_hong');
SELECT platform.row_version_attach('app_equipment_register.bao_hong');
SELECT platform.custom_fields_attach('app_equipment_register.bao_hong', 'equipment-register');

CREATE TABLE app_equipment_register.sua_chua (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id text NOT NULL REFERENCES core.tenants (id) ON DELETE RESTRICT,
    bao_hong_id uuid NOT NULL,
    noi_dung text NOT NULL CHECK (noi_dung <> '' AND length(noi_dung) <= 200),
    ngay_sua date NOT NULL,
    chi_phi numeric(14, 2),
    created_by text NOT NULL CHECK (created_by <> ''),
    created_by_name text CHECK (length(created_by_name) <= 200),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, bao_hong_id) REFERENCES app_equipment_register.bao_hong (tenant_id, id) ON DELETE RESTRICT
);
CREATE INDEX sua_chua_bao_hong_id ON app_equipment_register.sua_chua (tenant_id, bao_hong_id);
SELECT core.audit_attach('app_equipment_register.sua_chua');
SELECT platform.row_version_attach('app_equipment_register.sua_chua');
SELECT platform.custom_fields_attach('app_equipment_register.sua_chua', 'equipment-register');

CREATE VIEW app_equipment_register.thiet_bi_theo_tinh_trang AS
SELECT n.id AS tenant_id, g.tinh_trang AS tinh_trang, count(t.id) AS value
FROM core.tenants n
CROSS JOIN (VALUES ('dang_dung'), ('hong'), ('thanh_ly')) AS g (tinh_trang)
LEFT JOIN app_equipment_register.thiet_bi t ON t.tenant_id = n.id AND t.tinh_trang = g.tinh_trang
GROUP BY n.id, g.tinh_trang;

CREATE VIEW app_equipment_register.tong_gia_tri_thiet_bi AS
SELECT n.id AS tenant_id, coalesce(sum(t.gia_tri), 0) AS value
FROM core.tenants n
LEFT JOIN app_equipment_register.thiet_bi t ON t.tenant_id = n.id
GROUP BY n.id;

CREATE VIEW app_equipment_register.bao_hong_theo_thang AS
SELECT t.tenant_id, date_trunc('month', t.ngay_bao)::date AS month, count(t.id) AS value
FROM app_equipment_register.bao_hong t
WHERE t.ngay_bao IS NOT NULL
GROUP BY t.tenant_id, date_trunc('month', t.ngay_bao)::date;

CREATE VIEW app_equipment_register.chi_phi_sua_trung_binh AS
SELECT n.id AS tenant_id, round(avg(t.chi_phi), 2) AS value
FROM core.tenants n
LEFT JOIN app_equipment_register.sua_chua t ON t.tenant_id = n.id
GROUP BY n.id;

-- migrate:down
SELECT platform.custom_fields_detach('app_equipment_register.sua_chua');
SELECT platform.custom_fields_detach('app_equipment_register.bao_hong');
SELECT platform.custom_fields_detach('app_equipment_register.thiet_bi');
SELECT platform.custom_fields_detach('app_equipment_register.phong');
DROP SCHEMA app_equipment_register CASCADE;
