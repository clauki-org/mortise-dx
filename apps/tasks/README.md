<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Gói giao việc (`tasks`)

Gói Tầng 3 dùng chung, không gắn ngành: lãnh đạo đưa việc lên bảng, cán bộ tự nhận bằng cách chuyển thẻ, báo xong,
lãnh đạo xác nhận. Cùng gói cài cho chính quyền và cho doanh nghiệp. Gói chỉ gồm tệp khai báo, không có mã chạy
([ADR 0022](../../docs/adr/0022-declarative-packages.md)); `make check-fast` kiểm vì gói nằm trong `DECLARATIVE_APPS`.
Đây là việc giao ngoài quy trình, khác bảng việc của các bước BPMN ("Việc của tôi") trong khung giao diện.

## Bố cục

```
app.yaml             khai báo gói: lược đồ, Hasura, menu
schema/migrations/   bảng tasks và view task_summary, overdue_tasks, my_tasks; bảng theo dõi public.tasks_schema_migrations
hasura/tables.yaml   bảng đăng ký và quyền theo tenant
catalog/             "Giao việc" (Kanban theo trạng thái, lịch theo hạn) và "Việc tôi đã nhận"
forms/task.yaml      biểu mẫu thêm việc, chỉ lãnh đạo
dashboards/          bảng điều hành; số "Chưa ai nhận", "Chờ xác nhận", "Quá hạn" mở đúng các việc đó (ADR 0072)
seed/                dữ liệu demo hư cấu: demo.yaml (xã Thanh Đông, xã Thanh Tây), dien-mat-troi.yaml (tenant dmt)
tests/smoke.sh       kiểm qua cổng; bộ cài gói không đọc tests/
```

## Luật

| Ai | Được làm | Chặn ở |
|---|---|---|
| `manager` | Thêm việc; sửa tiêu đề, mô tả, ưu tiên, hạn, trạng thái; là vai trò duy nhất đặt "Xong" | Quyền Hasura |
| `user` | Chỉ đổi trạng thái (Cần làm, Đang làm, Chờ xác nhận) của việc chưa ai nhận hay việc mình nhận, chưa đóng; mỗi lần đổi, người nhận thành chính mình | Quyền Hasura (`filter`, `check`, `set`) |
| `tenant_admin` | Đọc, thêm (bộ nạp dữ liệu demo), xóa | Quyền Hasura |
| Mọi vai trò | Trạng thái khác "Cần làm", "Đã hủy" phải có người nhận | CSDL (`tasks_assignee_when_started`) |

Người nhận, người giao và tên của họ lấy từ token (`X-Hasura-User-Id`, `X-Hasura-User-Name`): gói chưa đọc danh bạ
`core_users` của lõi, nên chưa giao được cho một người cụ thể. Chưa có ở bản này: trả lại việc đã nhận (thẻ về "Cần làm" vẫn
mang tên người nhận), thông báo khi có việc mới hay sắp hạn, gắn việc vào bản ghi của gói khác (tạm dùng ô chữ "Liên
quan tới"). Quá hạn là việc chưa xong, chưa hủy có hạn trước ngày hôm nay theo giờ của CSDL. Dữ liệu demo chỉ có việc
chưa ai nhận; việc có hạn đã qua hiện ở thẻ "Quá hạn" ngay sau khi nạp.
