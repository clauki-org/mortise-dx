-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Tổng diện tích thông thủy của một cơ sở, cho bảng từng cơ sở trong mẫu báo cáo rà soát diện tích (reports/,
-- ADR 0103). Thành phần báo cáo không cộng số trên trình duyệt, như bảng điều hành (ADR 0033), nên số của từng cơ sở
-- là một computed field của bảng facilities: dòng nào hiện vẫn do quyền đọc của bảng facilities quyết định
-- (hasura/tables.yaml), không phải chép quyền sang một view riêng. Ai đọc được cơ sở thì đọc được mọi phòng của nó, nên
-- số này không lộ phòng nào ngoài quyền. Chỉ đọc, không có dữ liệu riêng nên không gắn nhật ký.

-- migrate:up
-- Nhận cả dòng để Hasura đăng ký làm computed field; STABLE vì Hasura chỉ nhận hàm STABLE hay IMMUTABLE. Cơ sở chưa có
-- phòng nào là 0, không phải ô trống: báo cáo in 0 m² thay vì chặn tạo PDF vì thiếu số.
CREATE FUNCTION app_facilities_commune.facilities_clear_area_m2(facility app_facilities_commune.facilities)
RETURNS numeric
LANGUAGE sql STABLE
AS $$
    SELECT coalesce(sum(r.clear_area_m2), 0)
    FROM app_facilities_commune.rooms r
    JOIN app_facilities_commune.buildings b ON b.tenant_id = r.tenant_id AND b.id = r.building_id
    WHERE b.tenant_id = facility.tenant_id AND b.facility_id = facility.id
$$;

-- migrate:down
DROP FUNCTION app_facilities_commune.facilities_clear_area_m2(app_facilities_commune.facilities);
