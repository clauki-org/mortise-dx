-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Số điện thoại của người liên hệ tại cơ sở (người trực, bảo vệ), là dữ liệu cá nhân (ADR 0094): app.yaml khai ở
-- `personal_data`. Lãnh đạo và quản trị xã đọc bản gốc; vai trò user chỉ đọc computed field contact_phone_masked do
-- hàm dưới đây tính, hasura/tables.yaml đăng ký. Bảng đã gắn nhật ký (core.audit_attach) nên số mới vào nhật ký như
-- mọi cột khác; nhật ký chỉ quản trị đơn vị đọc.

-- migrate:up
ALTER TABLE app_facilities_commune.facilities ADD COLUMN contact_phone text CHECK (length(contact_phone) <= 30);

-- Hàm nhận cả dòng để Hasura đăng ký làm computed field của bảng; STABLE vì Hasura chỉ nhận hàm STABLE hay IMMUTABLE.
CREATE FUNCTION app_facilities_commune.facilities_contact_phone_masked(facility app_facilities_commune.facilities)
RETURNS text
LANGUAGE sql STABLE
AS $$
    SELECT platform.mask_phone(facility.contact_phone)
$$;

-- migrate:down
DROP FUNCTION app_facilities_commune.facilities_contact_phone_masked(app_facilities_commune.facilities);
ALTER TABLE app_facilities_commune.facilities DROP COLUMN contact_phone;
