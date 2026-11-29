<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0105. Màn hình "Thiết bị" của lõi: số đo mới nhất của mọi thiết bị đơn vị

- Trạng thái: Đề xuất
- Ngày: 2026-11-29

## Bối cảnh

Thiết bị gửi số đo qua MQTT, lõi giữ theo NGSI-LD và mở đọc qua `/v1/context` theo tenant
([ADR 0012](0012-device-context-ngsi-ld.md)). Trên web, số đo chỉ hiện trong khối `context` của bảng điều hành
([ADR 0035](0035-case-counts-and-device-readings-on-dashboards.md)): mỗi khối một loại số đo do gói khai, ví dụ độ ẩm.
Cán bộ không có chỗ xem mọi thiết bị của đơn vị cùng mọi số đo, và đơn vị không cài gói nào khai khối đó thì không
thấy số đo nào. Issue #90.

Đã xét:

- **Khối `context` của bảng điều hành hiện mọi số đo.** Khối vẫn do gói khai: đơn vị không cài gói đó thì không có màn
  hình, mà thiết bị gửi qua MQTT không thuộc gói nào.
- **Gói riêng cho thiết bị.** Lõi đã có đủ dữ liệu và API; một gói chỉ để đọc lại `/v1/context` không thêm gì.
- **Màn hình của lõi ở nhóm Chung**, như "Việc của tôi": có ở mọi đơn vị, không cần cấu hình.

## Quyết định

- **Màn hình `/devices`, mục "Thiết bị" ở nhóm Chung của menu.** Đọc `GET /v1/context/entities?type=Device` bằng token
  người xem; context-api lọc theo tenant trong token, trang không lọc gì thêm. Chỉ entity loại `Device`: iot-bridge
  ghi mỗi thiết bị thành entity loại đó.
- **Mỗi số đo một dòng**: mã thiết bị (bỏ tiền tố `urn:ngsi-ld:Device:`), tên số đo nguyên như thiết bị gửi, giá trị
  (số theo kiểu Việt Nam, đúng sai thành Có, Không), lúc đo theo giờ trình duyệt, mốc UTC gốc ở `title`. Lõi không có
  nghiệp vụ nên không đặt nhãn tiếng Việt cho tên số đo.
- **Tối đa 200 thiết bị**, hỏi 201 để biết còn thiết bị bị bỏ; quá thì trang báo và chỉ tới `/v1/context`.
- **Tự tải lại mỗi 30 giây** và có nút "Tải lại": bộ giả lập gửi mỗi 5 giây, nửa phút đủ để số không cũ mà không gọi
  cổng liên tục khi trang để mở.

## Hệ quả

- Mọi đơn vị có màn hình số đo mà không phải cài gói. `make e2e` (`devices.spec.ts`) gửi số đo qua bộ giả lập cho một
  thiết bị xã A và một thiết bị cùng tên của xã B, kiểm mỗi xã thấy đúng các dòng context-api trả cho chính tài khoản
  đó và không thấy số của xã kia.
- Màn hình chưa có lịch sử số đo (`/v1/context/temporal`) và chưa gắn với dòng của gói, ví dụ số đo cạnh hồ sơ phòng:
  bảng phòng của gói chưa có cột nào trỏ tới thiết bị. Đó là việc tiếp theo của #90, cần cả gói và component danh mục.
- Tên số đo hiện nguyên chữ thiết bị gửi (`humidity`, `energy`); nhãn cho người đọc cần một khai báo của gói, chưa có.
