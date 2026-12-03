-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Thời gian dự kiến của phiếu công tác có cả giờ như QCVN 25:2025/BCT mục 46.10, nhập theo giờ Việt Nam bằng ô ngày
-- giờ của biểu mẫu (ADR 0110). PostgreSQL không đổi kiểu cột mà một view đang đọc, nên bỏ view, đổi kiểu, dựng lại
-- view y như migration 20261209090000. Dòng cũ chỉ có ngày: bắt đầu là 00:00, kết thúc là 23:59 của ngày đó theo giờ
-- Việt Nam, để khoảng thời gian cũ vẫn trọn ngày.

-- migrate:up
DROP VIEW app_field_ops.work_permit_list;

ALTER TABLE app_field_ops.work_permits
    ALTER COLUMN planned_from TYPE timestamptz USING planned_from::timestamp AT TIME ZONE 'Asia/Ho_Chi_Minh',
    ALTER COLUMN planned_to TYPE timestamptz
        USING (planned_to + 1)::timestamp AT TIME ZONE 'Asia/Ho_Chi_Minh' - interval '1 minute';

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

ALTER TABLE app_field_ops.work_permits
    ALTER COLUMN planned_from TYPE date USING (planned_from AT TIME ZONE 'Asia/Ho_Chi_Minh')::date,
    ALTER COLUMN planned_to TYPE date USING (planned_to AT TIME ZONE 'Asia/Ho_Chi_Minh')::date;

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
