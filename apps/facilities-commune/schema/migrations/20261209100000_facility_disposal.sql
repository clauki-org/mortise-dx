-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Thanh lý cơ sở (ADR 0118): cơ sở hết vòng đời chuyển sang tình trạng disposed thay vì bị xóa, nên tòa, phòng, giấy
-- tờ, tin công khai và nhật ký thay đổi của nó vẫn còn. Các số đã lọc theo in_use hay surplus (area_summary,
-- facility_status_counts, area_by_type, facility_rollup) tự bỏ cơ sở đã thanh lý; hai view chất lượng dữ liệu dưới đây
-- đếm mọi cơ sở nên được dựng lại để bỏ chúng, cùng điều kiện với presets của catalog/facilities.yaml. Ai được đặt
-- disposed nằm ở quyền update của hasura/tables.yaml (cán bộ phụ trách không được).

-- migrate:up
ALTER TABLE app_facilities_commune.facilities
    DROP CONSTRAINT facilities_status_check,
    ADD CONSTRAINT facilities_status_check CHECK (status IN ('in_use', 'surplus', 'disposed'));

-- Cơ sở đã thanh lý không còn ai trông coi, không cần địa chỉ hay tọa độ: đếm nó vào các số "chưa có..." thì bảng điều
-- hành báo thiếu sót mà xã không phải sửa.
CREATE OR REPLACE VIEW app_facilities_commune.facility_coverage AS
SELECT t.id AS tenant_id,
       count(f.id)::integer AS facility_count,
       count(f.id) FILTER (WHERE NOT EXISTS (
           SELECT 1 FROM app_facilities_commune.facility_assignments a
           WHERE a.tenant_id = f.tenant_id AND a.facility_id = f.id AND a.duty = 'custodian'))::integer
           AS without_custodian,
       count(f.id) FILTER (WHERE NOT EXISTS (
           SELECT 1 FROM app_facilities_commune.facility_assignments a
           WHERE a.tenant_id = f.tenant_id AND a.facility_id = f.id AND a.duty = 'approver'))::integer
           AS without_approver
FROM core.tenants t
LEFT JOIN app_facilities_commune.facilities f ON f.tenant_id = t.id AND f.status <> 'disposed'
GROUP BY t.id;

CREATE OR REPLACE VIEW app_facilities_commune.data_quality AS
SELECT t.id AS tenant_id,
       count(f.id)::integer AS facility_count,
       count(f.id) FILTER (WHERE f.address IS NULL OR f.address ~ '^[[:space:]]*$')::integer AS missing_address,
       count(f.id) FILTER (WHERE f.latitude IS NULL)::integer AS missing_location,
       count(f.id) FILTER (WHERE NOT EXISTS (
           SELECT 1 FROM app_facilities_commune.buildings b
           WHERE b.tenant_id = f.tenant_id AND b.facility_id = f.id))::integer AS without_buildings
FROM core.tenants t
LEFT JOIN app_facilities_commune.facilities f ON f.tenant_id = t.id AND f.status <> 'disposed'
GROUP BY t.id;

-- Cơ sở đang có tin công khai còn hạn nhận đăng ký thì chưa thanh lý được: đơn vị khác đang đăng ký nhận diện tích của
-- nó. Hồ sơ rà soát nằm trong Flowable, CSDL của gói không thấy, nên hồ sơ chưa tới bước công khai không bị chặn ở đây.
-- Lỗi mang mã check_violation để giao diện hiện nguyên lý do (platform/web/src/formInsert.ts).
CREATE FUNCTION app_facilities_commune.check_disposal() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM app_facilities_commune.notices n
               WHERE n.tenant_id = NEW.tenant_id AND n.facility_id = NEW.id AND n.due_at > now()) THEN
        RAISE EXCEPTION 'Cơ sở đang có tin công khai còn hạn nhận đăng ký: chỉ thanh lý sau khi hết hạn.'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER check_disposal BEFORE UPDATE OF status ON app_facilities_commune.facilities
    FOR EACH ROW WHEN (NEW.status = 'disposed' AND OLD.status IS DISTINCT FROM 'disposed')
    EXECUTE FUNCTION app_facilities_commune.check_disposal();

-- Không đăng tin công khai cho cơ sở đã thanh lý: danh sách chọn cơ sở của biểu mẫu đăng tin không lọc được theo tình
-- trạng, nên CSDL chặn. Chạy trước open_notice (tên xếp theo bảng chữ cái) để người đăng thấy lý do này trước.
CREATE FUNCTION app_facilities_commune.check_notice_facility() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM app_facilities_commune.facilities f
               WHERE f.tenant_id = NEW.tenant_id AND f.id = NEW.facility_id AND f.status = 'disposed') THEN
        RAISE EXCEPTION 'Cơ sở này đã thanh lý: không đăng tin công khai.' USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END
$$;
CREATE TRIGGER check_notice_facility BEFORE INSERT ON app_facilities_commune.notices
    FOR EACH ROW EXECUTE FUNCTION app_facilities_commune.check_notice_facility();

-- migrate:down
-- Cơ sở đã thanh lý không còn giá trị nào hợp lệ để quay về; dừng thay vì đoán in_use hay surplus.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM app_facilities_commune.facilities WHERE status = 'disposed') THEN
        RAISE EXCEPTION 'Còn cơ sở đã thanh lý: đổi tình trạng của chúng trước khi lùi migration này.';
    END IF;
END
$$;
DROP TRIGGER check_notice_facility ON app_facilities_commune.notices;
DROP FUNCTION app_facilities_commune.check_notice_facility();
DROP TRIGGER check_disposal ON app_facilities_commune.facilities;
DROP FUNCTION app_facilities_commune.check_disposal();
CREATE OR REPLACE VIEW app_facilities_commune.data_quality AS
SELECT t.id AS tenant_id,
       count(f.id)::integer AS facility_count,
       count(f.id) FILTER (WHERE f.address IS NULL OR f.address ~ '^[[:space:]]*$')::integer AS missing_address,
       count(f.id) FILTER (WHERE f.latitude IS NULL)::integer AS missing_location,
       count(f.id) FILTER (WHERE NOT EXISTS (
           SELECT 1 FROM app_facilities_commune.buildings b
           WHERE b.tenant_id = f.tenant_id AND b.facility_id = f.id))::integer AS without_buildings
FROM core.tenants t
LEFT JOIN app_facilities_commune.facilities f ON f.tenant_id = t.id
GROUP BY t.id;
CREATE OR REPLACE VIEW app_facilities_commune.facility_coverage AS
SELECT t.id AS tenant_id,
       count(f.id)::integer AS facility_count,
       count(f.id) FILTER (WHERE NOT EXISTS (
           SELECT 1 FROM app_facilities_commune.facility_assignments a
           WHERE a.tenant_id = f.tenant_id AND a.facility_id = f.id AND a.duty = 'custodian'))::integer
           AS without_custodian,
       count(f.id) FILTER (WHERE NOT EXISTS (
           SELECT 1 FROM app_facilities_commune.facility_assignments a
           WHERE a.tenant_id = f.tenant_id AND a.facility_id = f.id AND a.duty = 'approver'))::integer
           AS without_approver
FROM core.tenants t
LEFT JOIN app_facilities_commune.facilities f ON f.tenant_id = t.id
GROUP BY t.id;
ALTER TABLE app_facilities_commune.facilities
    DROP CONSTRAINT facilities_status_check,
    ADD CONSTRAINT facilities_status_check CHECK (status IN ('in_use', 'surplus'));
