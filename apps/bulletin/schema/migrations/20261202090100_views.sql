-- SPDX-FileCopyrightText: 2026 Mortise DX contributors
-- SPDX-License-Identifier: Apache-2.0
--
-- View của gói bảng tin: danh sách "Tin cần đọc" và số cho bảng điều hành (ADR 0033). View không biết người xem:
-- "tôi chưa xác nhận" do quyền đọc của Hasura lọc trên pending_posts (hasura/tables.yaml), vì điều kiện có tên của
-- danh mục gửi từ trình duyệt không mang được sub của token.

-- migrate:up
-- Tin phải đọc còn hiệu lực theo ngày của CSDL; tin không có hạn luôn còn hiệu lực.
CREATE VIEW app_bulletin.pending_posts AS
SELECT p.id, p.tenant_id, p.title, p.body, p.category, p.event_on, p.expires_on, p.author_name, p.created_at
FROM app_bulletin.posts p
WHERE p.must_ack AND (p.expires_on IS NULL OR p.expires_on >= current_date);

-- Số tin và số lượt xác nhận của cả tenant, mỗi tenant một dòng kể cả khi chưa có tin, để thẻ số hiện 0. must_ack_count
-- đếm mọi tin phải đọc, kể cả tin đã hết hạn, để khớp điều kiện must-ack của danh mục bảng tin.
CREATE VIEW app_bulletin.bulletin_summary AS
SELECT t.id AS tenant_id,
       (SELECT count(*) FROM app_bulletin.posts p WHERE p.tenant_id = t.id)::integer AS post_count,
       (SELECT count(*) FROM app_bulletin.posts p WHERE p.tenant_id = t.id AND p.must_ack)::integer AS must_ack_count,
       (SELECT count(*) FROM app_bulletin.acknowledgements a WHERE a.tenant_id = t.id)::integer AS ack_count
FROM core.tenants t;

-- Số lượt xác nhận của từng tin phải đọc. Chỉ là số người đã xác nhận; không có số người chưa xác nhận vì gói không có
-- danh bạ người dùng.
CREATE VIEW app_bulletin.post_ack_counts AS
SELECT p.tenant_id, p.id AS post_id, p.title, p.created_at, count(a.id)::integer AS ack_count
FROM app_bulletin.posts p
LEFT JOIN app_bulletin.acknowledgements a ON a.tenant_id = p.tenant_id AND a.post_id = p.id
WHERE p.must_ack
GROUP BY p.tenant_id, p.id, p.title, p.created_at;

-- migrate:down
DROP VIEW app_bulletin.post_ack_counts;
DROP VIEW app_bulletin.bulletin_summary;
DROP VIEW app_bulletin.pending_posts;
