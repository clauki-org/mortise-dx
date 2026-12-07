-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Tin công khai lấy cơ sở từ hồ sơ rà soát. Bước chờ `publication` khai mortise:record="facilityId", nên workflow-api
-- ghi mã cơ sở của hồ sơ vào core.case_deadlines.record_id cùng với hạn công khai. Người đăng tin chỉ chọn hồ sơ: ô chọn
-- hiện mã và tên cơ sở, trigger điền cơ sở và từ chối tin ghi cơ sở khác với cơ sở của hồ sơ. Hồ sơ vào bước công khai
-- trước bản này không có record_id: người đăng phải gửi cơ sở như trước.

-- migrate:up
-- Mã cơ sở ghi kèm hạn công khai mới nhất của hồ sơ; NULL khi không có hay không phải uuid (giá trị do người lập gửi).
CREATE FUNCTION app_facilities_commune.publication_facility(p_case text) RETURNS uuid
LANGUAGE sql STABLE
SET search_path = pg_catalog
AS $$
    SELECT CASE WHEN d.record_id ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
                THEN d.record_id::uuid END
    FROM core.case_deadlines d
    WHERE d.case_id = p_case AND d.process = 'facilities-review' AND d.activity_id = 'publication'
    ORDER BY d.due_at DESC
    LIMIT 1
$$;

CREATE OR REPLACE FUNCTION app_facilities_commune.open_notice() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
DECLARE
    owner text;
    opened timestamptz;
    due timestamptz;
    recorded uuid;
BEGIN
    SELECT p.tenant_id, p.opened_at, p.due_at INTO owner, opened, due
    FROM app_facilities_commune.publication_of(NEW.case_id) p;
    -- tenant của hồ sơ suy ra từ dòng hạn của lõi; tenant_id do quyền Hasura đặt từ token, nên khác nhau là người của
    -- xã khác đăng tin cho hồ sơ không phải của mình.
    IF owner IS NULL OR owner <> NEW.tenant_id THEN
        RAISE EXCEPTION 'Hồ sơ này chưa vào bước công khai của xã bạn: chỉ đăng tin cho hồ sơ đang công khai.'
            USING ERRCODE = 'check_violation';
    END IF;
    IF now() >= due THEN
        RAISE EXCEPTION 'Đã hết thời hạn công khai của hồ sơ này: không đăng tin sau hạn.'
            USING ERRCODE = 'check_violation';
    END IF;
    recorded := app_facilities_commune.publication_facility(NEW.case_id);
    IF recorded IS NOT NULL THEN
        IF NEW.facility_id IS NOT NULL AND NEW.facility_id <> recorded THEN
            RAISE EXCEPTION 'Tin phải nói về đúng cơ sở của hồ sơ rà soát: bỏ trống cơ sở để lấy theo hồ sơ.'
                USING ERRCODE = 'check_violation';
        END IF;
        NEW.facility_id := recorded;
    ELSIF NEW.facility_id IS NULL THEN
        RAISE EXCEPTION 'Hồ sơ này không ghi cơ sở đi kèm (vào bước công khai trước bản cập nhật): lập hồ sơ mới.'
            USING ERRCODE = 'check_violation';
    END IF;
    -- check_notice_facility chạy trước trigger này, khi cơ sở chưa được điền: kiểm lại cơ sở đã thanh lý ở đây.
    IF EXISTS (SELECT 1 FROM app_facilities_commune.facilities f
               WHERE f.tenant_id = NEW.tenant_id AND f.id = NEW.facility_id AND f.status = 'disposed') THEN
        RAISE EXCEPTION 'Cơ sở này đã thanh lý: không đăng tin công khai.' USING ERRCODE = 'check_violation';
    END IF;
    NEW.opened_at := opened;
    NEW.due_at := due;
    SELECT f.address INTO NEW.address
    FROM app_facilities_commune.facilities f
    WHERE f.tenant_id = NEW.tenant_id AND f.id = NEW.facility_id;
    RETURN NEW;
END
$$;

-- Nhãn có mã và tên cơ sở để người đăng nhận ra hồ sơ; hồ sơ không ghi cơ sở thì nhãn như cũ.
CREATE OR REPLACE VIEW app_facilities_commune.publication_cases AS
SELECT d.tenant_id,
       d.case_id,
       max(d.due_at) AS due_at,
       coalesce(min(f.code || ' ' || f.name) || ', h', 'H') || 'ồ sơ ' || left(d.case_id, 8) || ', công khai đến '
           || app_facilities_commune.vn_time(max(d.due_at)) AS label
FROM core.case_deadlines d
LEFT JOIN app_facilities_commune.facilities f
    ON f.tenant_id = d.tenant_id AND f.id = app_facilities_commune.publication_facility(d.case_id)
WHERE d.process = 'facilities-review' AND d.activity_id = 'publication'
  AND NOT EXISTS (SELECT 1 FROM app_facilities_commune.notices n WHERE n.case_id = d.case_id)
GROUP BY d.tenant_id, d.case_id
HAVING now() < max(d.due_at);

-- migrate:down
CREATE OR REPLACE VIEW app_facilities_commune.publication_cases AS
SELECT d.tenant_id,
       d.case_id,
       max(d.due_at) AS due_at,
       'Hồ sơ ' || left(d.case_id, 8) || ', công khai đến ' || app_facilities_commune.vn_time(max(d.due_at)) AS label
FROM core.case_deadlines d
WHERE d.process = 'facilities-review' AND d.activity_id = 'publication'
  AND NOT EXISTS (SELECT 1 FROM app_facilities_commune.notices n WHERE n.case_id = d.case_id)
GROUP BY d.tenant_id, d.case_id
HAVING now() < max(d.due_at);

CREATE OR REPLACE FUNCTION app_facilities_commune.open_notice() RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
DECLARE
    owner text;
    opened timestamptz;
    due timestamptz;
BEGIN
    SELECT p.tenant_id, p.opened_at, p.due_at INTO owner, opened, due
    FROM app_facilities_commune.publication_of(NEW.case_id) p;
    IF owner IS NULL OR owner <> NEW.tenant_id THEN
        RAISE EXCEPTION 'Hồ sơ này chưa vào bước công khai của xã bạn: chỉ đăng tin cho hồ sơ đang công khai.'
            USING ERRCODE = 'check_violation';
    END IF;
    IF now() >= due THEN
        RAISE EXCEPTION 'Đã hết thời hạn công khai của hồ sơ này: không đăng tin sau hạn.'
            USING ERRCODE = 'check_violation';
    END IF;
    NEW.opened_at := opened;
    NEW.due_at := due;
    SELECT f.address INTO NEW.address
    FROM app_facilities_commune.facilities f
    WHERE f.tenant_id = NEW.tenant_id AND f.id = NEW.facility_id;
    RETURN NEW;
END
$$;

DROP FUNCTION app_facilities_commune.publication_facility(text);
