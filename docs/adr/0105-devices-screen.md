<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0105. Số đo thiết bị trên web: màn hình "Thiết bị" của lõi và khối số đo trên chi tiết một dòng

- Trạng thái: Chấp nhận
- Ngày: 2026-11-29

## Bối cảnh

Thiết bị gửi số đo qua MQTT, lõi giữ theo NGSI-LD và mở đọc qua `/v1/context` theo tenant
([ADR 0012](0012-device-context-ngsi-ld.md)). Trên web, số đo chỉ hiện trong khối `context` của bảng điều hành
([ADR 0035](0035-case-counts-and-device-readings-on-dashboards.md)): mỗi khối một loại số đo do gói khai, ví dụ độ ẩm.
Cán bộ không có chỗ xem mọi thiết bị của đơn vị cùng mọi số đo, và đơn vị không cài gói nào khai khối đó thì không
thấy số đo nào. Cán bộ mở hồ sơ một phòng cũng không thấy số đo của cảm biến đặt trong phòng đó. Issue #90.

Đã xét:

- **Khối `context` của bảng điều hành hiện mọi số đo.** Khối vẫn do gói khai: đơn vị không cài gói đó thì không có màn
  hình, mà thiết bị gửi qua MQTT không thuộc gói nào.
- **Gói riêng cho thiết bị.** Lõi đã có đủ dữ liệu và API; một gói chỉ để đọc lại `/v1/context` không thêm gì.
- **Màn hình của lõi ở nhóm Chung**, như "Việc của tôi": có ở mọi đơn vị, không cần cấu hình.

Để gắn số đo với một dòng của gói (phòng), đã xét:

- **Khối `context` của bảng điều hành đặt trong chi tiết dòng qua `attach`** ([ADR 0068](0068-blocks-in-record-detail.md)).
  `attach` lọc theo khóa của dòng đang xem, còn thiết bị cần giá trị của một cột khác (mã thiết bị); và khối `context`
  đọc mọi thiết bị theo một loại số đo, không đọc một thiết bị.
- **Quan hệ NGSI-LD từ thiết bị tới phòng** (`locatedIn`). Thiết bị phải biết mã phòng trong CSDL của gói, mà
  thiết bị gửi qua MQTT không thuộc gói nào; gắn lại thiết bị thì phải cấu hình lại thiết bị.
- **Cột mã thiết bị trong bảng của gói và khóa `detail.device` của thành phần danh mục**, như `detail.text`
  ([ADR 0069](0069-public-notices-and-receive-requests.md)): gói nói trường nào mang mã, thành phần đọc đúng một thiết
  bị. Gắn lại cảm biến là sửa một ô của phòng.

## Quyết định

- **Màn hình `/devices`, mục "Thiết bị" ở nhóm Chung của menu.** Đọc `GET /v1/context/entities?type=Device` bằng token
  người xem; context-api lọc theo tenant trong token, trang không lọc gì thêm. Chỉ entity loại `Device`: iot-bridge
  ghi mỗi thiết bị thành entity loại đó.
- **Mỗi số đo một dòng**: mã thiết bị (bỏ tiền tố `urn:ngsi-ld:Device:`), nhãn tiếng Việt của đại lượng đo, giá trị
  (số theo kiểu Việt Nam kèm đơn vị, đúng sai thành Có, Không), lúc đo theo giờ trình duyệt, mốc UTC gốc ở `title`.
  Nhãn và đơn vị lấy từ bảng đại lượng vật lý chung (`platform/web/src/quantities.ts`: nhiệt độ, độ ẩm, điện năng,
  công suất, có người), không phải từ của nghiệp vụ nào; tên lạ hiện nguyên, tên gốc luôn ở `title`. Sửa ngày
  2026-12-04: bản đầu hiện nguyên tên tiếng Anh (`humidity`) không đơn vị, người dùng không hiểu trang.
- **Tối đa 200 thiết bị**, hỏi 201 để biết còn thiết bị bị bỏ; quá thì trang báo và chỉ tới `/v1/context`.
- **Tự tải lại mỗi 30 giây** và có nút "Tải lại": bộ giả lập gửi mỗi 5 giây, nửa phút đủ để số không cũ mà không gọi
  cổng liên tục khi trang để mở.
- **Đơn vị chưa có thiết bị nào** thì trang báo "Bạn chưa có thiết bị nào trong hệ thống." bằng lời của người dùng
  thường, chỉ dùng từ "thiết bị" của lõi: mục có ở mọi bản cài, kể cả org không có thiết bị nào.
- **Khối số đo trên chi tiết một dòng: `detail.device: {field, title, empty}`** trong cấu hình danh mục
  (contracts/catalog.schema.json). `field` là trường đã khai trong `fields`, chứa mã thiết bị theo luật tên của tài
  khoản thiết bị (chữ thường, số, gạch nối, tối đa 64 ký tự). Thành phần đọc
  `GET /v1/context/entities/urn:ngsi-ld:Device:<mã>` bằng token người xem và vẽ bằng cùng bảng của màn hình "Thiết bị",
  tự tải lại mỗi 30 giây. Trường trống thì không có khối. context-api trả 404 khi tenant của token không có thiết bị
  đó, kể cả khi mã thuộc đơn vị khác, nên khối báo "chưa gửi số đo" và không lộ số đo của đơn vị khác; lỗi khác báo
  lỗi kèm nút thử lại. Thành phần không chứa từ của gói: tiêu đề và câu khi chưa có số đo (`empty`, tùy chọn) đến từ
  cấu hình, chữ còn lại chỉ dùng từ "thiết bị" của lõi, vì gói có thể gọi thiết bị của mình là cảm biến, đồng hồ hay tên
  khác.
- **Gói cơ sở vật chất xã** thêm cột `device` cho bảng phòng (CSDL từ chối mã sai dạng), cho cán bộ phụ trách ghi mã
  trong biểu mẫu thêm, sửa, nạp phòng, và khai `detail.device` ở cấp phòng. Dữ liệu demo gắn kho lưu trữ K01 của xã
  Thanh Đông với `archive-01` và phòng P101 với `room-101`.

## Hệ quả

- Mọi đơn vị có màn hình số đo mà không phải cài gói. `make e2e` (`devices.spec.ts`) gửi số đo qua bộ giả lập cho một
  thiết bị xã A và một thiết bị cùng tên của xã B, kiểm mỗi xã thấy đúng các dòng context-api trả cho chính tài khoản
  đó và không thấy số của xã kia.
- `make e2e` (`room-device.spec.ts`) gửi hai số độ ẩm khác nhau cho `archive-01` của xã A và `archive-01` cùng tên
  của xã B, kiểm trang kho K01 của xã A hiện số của xã A, không hiện số của xã B; một phòng của xã B ghi mã
  `room-101`, thiết bị chỉ xã A có, thì trang báo chưa có số đo; phòng không ghi mã thì không có khối.
- Chưa có lịch sử số đo (`/v1/context/temporal`) ở cả hai chỗ, và chưa có màn hình gắn thiết bị: gắn bằng ô "Mã cảm
  biến" của phòng.
- Đại lượng ngoài bảng chung hiện nguyên chữ thiết bị gửi; nhãn riêng do gói khai chưa có. Tên thiết bị vẫn là mã
  (`archive-01`); tên dễ đọc cần thiết bị hay danh sách thiết bị mang tên, chưa có.
