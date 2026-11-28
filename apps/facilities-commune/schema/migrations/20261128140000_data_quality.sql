-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- Chỉ số chất lượng dữ liệu của bảng cơ sở (ADR 0072): mỗi cột đếm cơ sở thiếu một thứ mà các số khác dựa vào. Cơ sở
-- không có tọa độ không hiện trên bản đồ; không có tòa nhà thì không có phòng, diện tích đang dùng thiếu phần của nó mà
-- trang không báo gì. Mỗi điều kiện ở đây có một bản viết bằng bool_exp của Hasura trong presets của
-- catalog/facilities.yaml, để con số trên bảng điều hành mở đúng các cơ sở đó; sửa một bên thì sửa bên kia,
-- tests/data-quality.sh so hai bên trên dữ liệu thật. Một dòng cho mọi tenant như facility_coverage: thẻ số cần đúng
-- một dòng. Chỉ đọc, không có dữ liệu riêng nên không gắn nhật ký.

-- migrate:up
CREATE VIEW app_facilities_commune.data_quality AS
SELECT t.id AS tenant_id,
       count(f.id)::integer AS facility_count,
       -- Cùng nghĩa với _regex của Hasura (toán tử ~ của PostgreSQL): trống hay chỉ có khoảng trắng.
       count(f.id) FILTER (WHERE f.address IS NULL OR f.address ~ '^[[:space:]]*$')::integer AS missing_address,
       -- Bảng buộc vĩ độ và kinh độ cùng có hay cùng trống (facilities_location_pair), nên xét một cột là đủ.
       count(f.id) FILTER (WHERE f.latitude IS NULL)::integer AS missing_location,
       count(f.id) FILTER (WHERE NOT EXISTS (
           SELECT 1 FROM app_facilities_commune.buildings b
           WHERE b.tenant_id = f.tenant_id AND b.facility_id = f.id))::integer AS without_buildings
FROM core.tenants t
LEFT JOIN app_facilities_commune.facilities f ON f.tenant_id = t.id
GROUP BY t.id;

-- migrate:down
DROP VIEW app_facilities_commune.data_quality;
