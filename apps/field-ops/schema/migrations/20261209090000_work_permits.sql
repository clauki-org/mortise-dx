-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Phiếu công tác an toàn điện (ADR 0107): phần "cấp phiếu" theo QCVN 25:2025/BCT (mục 46, Phụ lục A phần 1), ghi một
-- lần khi người cấp phiếu lập. Các phần sau của phiếu (cho phép, tiếp nhận nơi làm việc, kết thúc, khóa phiếu) là các
-- bước của quy trình bpmn/work-permit.bpmn20.xml và được niêm phong khi hồ sơ kết thúc (ADR 0053), vì quy trình của gói
-- khai báo không ghi được dòng (ADR 0067). Dòng ở đây không sửa, không xóa được qua API: hasura/ không cho vai trò nào
-- quyền đó. Gói khai báo không viết được trigger (ADR 0022), nên CSDL chưa tự từ chối lệnh UPDATE của người có quyền
-- trên chính CSDL; nhật ký (ADR 0009) ghi lại lệnh như vậy.

-- migrate:up
CREATE TABLE app_field_ops.work_permits (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       text NOT NULL,
    -- Số phiếu, duy nhất trong tenant.
    code            text NOT NULL CHECK (code <> '' AND length(code) <= 50),
    site_code       text NOT NULL,
    device_code     text NOT NULL,
    work_content    text NOT NULL CHECK (btrim(work_content) <> '' AND length(work_content) <= 1000),
    -- Phạm vi làm việc: phần thiết bị được làm, ranh giới với phần còn điện.
    scope           text NOT NULL CHECK (btrim(scope) <> '' AND length(scope) <= 1000),
    -- Điều kiện tiến hành (QCVN 25:2025/BCT mục 46.11): ba loại việc làm theo phiếu công tác của mục 45.1, không có điện,
    -- gần phần có điện, có điện. Mã lưu là cách ghi của gói.
    work_condition  text NOT NULL CHECK (work_condition IN ('no_voltage', 'near_live', 'live')),
    -- Biện pháp an toàn người cho phép phải làm và xác nhận: cắt điện, tiếp đất, rào chắn, biển báo.
    safety_measures text NOT NULL CHECK (btrim(safety_measures) <> '' AND length(safety_measures) <= 2000),
    hazards         text CHECK (length(hazards) <= 1000),
    work_unit       text NOT NULL CHECK (btrim(work_unit) <> '' AND length(work_unit) <= 200),
    -- Họ tên các chức danh, chữ tự do như người thực hiện của phiếu công việc: gói không đọc được danh bạ tài khoản.
    -- Người thật làm từng bước là tài khoản đã hoàn thành bước đó trong hồ sơ.
    issuer_name     text NOT NULL CHECK (btrim(issuer_name) <> '' AND length(issuer_name) <= 200),
    allower_name    text NOT NULL CHECK (btrim(allower_name) <> '' AND length(allower_name) <= 200),
    leader_name     text NOT NULL CHECK (btrim(leader_name) <> '' AND length(leader_name) <= 200),
    work_lead_name  text CHECK (length(work_lead_name) <= 200),
    supervisor_name text CHECK (length(supervisor_name) <= 200),
    members         text NOT NULL CHECK (btrim(members) <> '' AND length(members) <= 2000),
    -- Thời gian dự kiến có cả giờ như mục 46.10, nhập theo giờ Việt Nam bằng ô ngày giờ của biểu mẫu (ADR 0110). Giờ
    -- thật của từng bước nằm trong hồ sơ.
    planned_from    timestamptz NOT NULL,
    planned_to      timestamptz NOT NULL,
    -- sub trong token của người lập dòng, do quyền thêm dòng đặt (set), trình duyệt không gửi.
    issued_by       text NOT NULL CHECK (issued_by <> ''),
    created_at      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT work_permits_period CHECK (planned_to >= planned_from),
    -- Ghi cùng một họ tên cho người cấp phiếu và người cho phép bị từ chối ngay lúc lập. Đây là phép so chữ; bốn mắt
    -- trên tài khoản do workflow-api chặn ở bước cho phép.
    CONSTRAINT work_permits_issuer_not_allower
        CHECK (lower(btrim(issuer_name)) <> lower(btrim(allower_name))),
    -- RESTRICT: thiết bị còn phiếu công tác không xóa được, phiếu giữ được điểm và thiết bị nó nói tới.
    FOREIGN KEY (tenant_id, site_code, device_code)
        REFERENCES app_field_ops.devices (tenant_id, site_code, code) ON DELETE RESTRICT,
    UNIQUE (tenant_id, code)
);

SELECT core.audit_attach('app_field_ops.work_permits');

-- Danh mục đọc view này. reading_device là tên trên MQTT của thiết bị có số đo tại nơi làm việc, cho khối số đo trên
-- chi tiết phiếu (ADR 0105): chính thiết bị của phiếu nếu nó gửi số đo, không thì công tơ đầu tiên của cùng điểm, vì
-- công suất ở công tơ cho biết điểm còn phát điện hay không (bộ biến tần và tấm pin của dữ liệu demo không gửi số đo).
-- Không có thì trống, khối không hiện. Mọi phép nối ghép kèm tenant_id; Hasura lọc view theo tenant trong token.
CREATE VIEW app_field_ops.work_permit_list AS
SELECT p.id, p.tenant_id, p.code, p.site_code, s.name AS site_name, p.device_code, p.work_content, p.scope,
       p.work_condition, p.safety_measures, p.hazards, p.work_unit, p.issuer_name, p.allower_name, p.leader_name,
       p.work_lead_name, p.supervisor_name, p.members, p.planned_from, p.planned_to, p.issued_by, p.created_at,
       coalesce(d.device_name, (
           SELECT m.device_name FROM app_field_ops.devices m
           WHERE m.tenant_id = p.tenant_id AND m.site_code = p.site_code AND m.kind = 'meter'
             AND m.device_name IS NOT NULL
           ORDER BY m.code LIMIT 1)) AS reading_device
FROM app_field_ops.work_permits p
JOIN app_field_ops.sites s ON s.tenant_id = p.tenant_id AND s.code = p.site_code
JOIN app_field_ops.devices d ON d.tenant_id = p.tenant_id AND d.site_code = p.site_code AND d.code = p.device_code;

-- migrate:down
DROP VIEW app_field_ops.work_permit_list;
DROP TABLE app_field_ops.work_permits;
