<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Gói bảng tin nội bộ (`bulletin`)

Gói Tầng 3 dùng chung cho mọi org: đơn vị đăng thông báo, lịch công tác, sổ tay; tin "phải đọc" thì mỗi người xác nhận
đã đọc đúng một lần bằng danh tính trong token, và ai cũng có danh sách "Tin cần đọc" của riêng mình. Gói chỉ gồm tệp
khai báo, không có mã chạy ([ADR 0022](../../docs/adr/0022-declarative-packages.md)): `make check-fast` kiểm vì gói nằm
trong `DECLARATIVE_APPS` của Makefile. Gói không đọc bảng của gói khác.

## Bố cục

```
app.yaml             khai báo gói: lược đồ, Hasura, menu
schema/migrations/   migration dbmate; bảng theo dõi public.bulletin_schema_migrations (ADR 0005)
hasura/tables.yaml   bảng, view đăng ký và quyền theo tenant
catalog/             Bảng tin (bảng, thẻ, Lịch theo ngày diễn ra); Tin cần đọc (nút xác nhận đã đọc)
forms/post.yaml      biểu mẫu đăng tin
dashboards/          số tin, số tin phải đọc, lượt xác nhận, lượt xác nhận theo tin
seed/demo.yaml       dữ liệu demo hư cấu của xã Thanh Đông, xã Thanh Tây
tests/smoke.sh       kiểm qua cổng; bộ cài gói không đọc tests/
```

## Dữ liệu và quyền

Lược đồ `app_bulletin`; mọi bảng có nhật ký (`core.audit_attach`, ADR 0009); `updated_at` của tin do CSDL đặt
(`platform.row_version_attach`) để nút "Sửa tin" báo khi người khác đã sửa trước (ADR 0054).

| Bảng, view | Nội dung |
|---|---|
| `posts` | Tin: tiêu đề, nội dung, loại (thông báo, lịch công tác, sổ tay), ngày diễn ra, phải đọc, hết hạn, người đăng |
| `acknowledgements` | Lượt xác nhận đã đọc: tin, sub và tên đăng nhập của người xác nhận |
| `pending_posts` (view) | Tin phải đọc chưa hết hạn; quyền đọc chỉ trả tin người xem chưa xác nhận |
| `post_unread` (view) | Người chưa xác nhận một tin phải đọc: tài khoản đang mở trong danh bạ `core.users` của lõi trừ người đã xác nhận |
| `bulletin_summary`, `post_ack_counts` (view) | Số tin, số tin phải đọc, số lượt xác nhận của đơn vị và của từng tin |

CSDL chặn: mỗi người xác nhận một tin một lần (`UNIQUE (tenant_id, post_id, user_id)`), chỉ xác nhận tin phải đọc của
cùng tenant (khóa ngoại ghép kèm `must_ack`), ô xác nhận phải đánh dấu, hết hạn không trước ngày diễn ra. Tin đã có
người xác nhận thì không bỏ được dấu phải đọc.

| Vai trò | Được làm |
|---|---|
| `user` | Đọc tin và lượt xác nhận của tenant; xác nhận đã đọc cho chính mình (người và tên lấy từ token) |
| `manager` | Đăng, sửa, xóa tin; biểu mẫu "Đăng tin" và nút "Sửa tin" gửi bằng vai trò này |
| `tenant_admin` | Đăng, sửa, xóa tin qua API (bộ nạp dữ liệu demo); không thấy mục "Đăng tin" |

Không ai sửa hay xóa được lượt xác nhận; xóa tin thì lượt xác nhận của tin đi theo, nhật ký giữ dòng đã xóa.

Chi tiết một tin trên mục "Bảng tin" có bảng "Chưa xác nhận": tên người trong đơn vị chưa xác nhận, đọc từ danh bạ
người dùng của lõi ([ADR 0097](../../docs/adr/0097-unit-user-admin.md)). Danh bạ chỉ có tài khoản đã đồng bộ từ
Keycloak; tài khoản đã khóa không tính. Giới hạn: không có chuông báo khi có tin mới. Dữ liệu demo chỉ có tin, không
có lượt xác nhận, vì bộ nạp chỉ có token của tài khoản quản trị.

## Cài và kiểm

```bash
make app-install APP=bulletin                          # migrate, áp quyền, nạp menu
make app-smoke APP=bulletin                            # kiểm qua cổng, bằng tài khoản xã Thanh Đông và xã Thanh Tây
make app-uninstall APP=bulletin CONFIRM=yes            # XÓA dữ liệu của gói ở mọi tenant
```
