<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0114. Chế độ 3D của bản đồ: khối dựng từ điểm của gói

- Trạng thái: Chấp nhận
- Ngày: 2026-12-03
- Bổ sung: [ADR 0024](0024-map-component.md), [ADR 0056](0056-self-hosted-osm-basemap.md)

## Bối cảnh

Thành phần bản đồ vẽ mỗi dòng có tọa độ thành một chấm màu. Người xem muốn thấy thêm một số liệu thứ hai ngay trên
bản đồ, ví dụ cơ sở nào có tòa nhiều tầng, mà không phải đọc danh sách điểm.

MapLibre dựng được khối 3D bằng lớp `fill-extrusion`. Có hai nguồn hình khối:

- Khối nhà của nền OpenStreetMap. Kiểu vẽ nền cố ý ẩn lớp này (ADR 0056): điểm của gói demo là hư cấu, đặt cạnh một
  khối nhà thật thì người xem hiểu nhầm là công trình có thật. Khối nhà OSM cũng không mang số liệu nào của gói.
- Hình vuông quanh điểm của gói, cao theo một cột số của chính dòng đó. Không cần dữ liệu nền mới, không chỉ vào công
  trình thật, và chiều cao đi qua quyền Hasura của người xem như mọi cột khác.

Ảnh chụp trên bản cài demo ngày 2026-12-03 (cỡ 1280): ở khung thấy trọn ba xã, khối cạnh 160 m cao 60 m mỗi tầng chỉ
còn vài điểm ảnh; dựng theo chiều cao thật của một tầng (vài mét) thì không thấy khối nào.

## Quyết định

- Lớp bản đồ có khóa tùy chọn `extrude: { by, meters, label }`: `by` là đường dẫn tới một cột số (đi được qua quan hệ
  và tổng hợp của Hasura), `meters` là số mét trên bản đồ cho mỗi đơn vị, `label` nói chiều cao nghĩa là gì.
- Bản đồ có nút "2D", "3D", mặc định 2D, chỉ hiện khi ít nhất một điểm có giá trị lớn hơn 0. Xem 3D thì bản đồ nghiêng
  55 độ và căn khung theo các điểm của lớp, không theo cả vùng (tối đa mức phóng 15); mỗi điểm có giá trị thành một
  khối vuông cạnh 80 m, cùng màu với chấm. Điểm chưa có giá trị giữ chấm phẳng.
- Không bật khối nhà của nền OSM. Chiều cao chỉ lấy từ dữ liệu của gói.
- Chiều cao là tỉ lệ do gói chọn, thường phóng đại; chú giải của lớp ghi rõ "mỗi đơn vị cao N m trên bản đồ".
- Cột của `extrude.by` chỉ được đọc, không đưa vào `order_by`: đường dẫn tổng hợp
  (`buildings_aggregate.aggregate.max.floors`) không có dạng tương ứng trong `order_by` của Hasura.
- Khối vẽ trên canvas nên trình đọc màn hình và bàn phím không với tới; nút HTML của điểm vẫn ở chân khối, trong suốt,
  bấm được như ở 2D.
- Gói cơ sở vật chất xã khai `extrude` cho hai lớp của xã theo số tầng của tòa cao nhất, mỗi tầng 60 m, và bật
  `allow_aggregations` cho quyền đọc bảng tòa của vai trò `user`. Lớp của tỉnh đọc view tổng hợp không có số tầng nên
  giữ chấm phẳng.

## Hệ quả

- Gói thêm một số liệu lên bản đồ bằng một khóa cấu hình, không viết giao diện riêng.
- Khối không phải hình công trình; cạnh cố định 80 m nên hai điểm cách nhau dưới khoảng đó thì khối chồng lên nhau.
- Đọc chiều cao qua tổng hợp cần `allow_aggregations` ở quyền của bảng con; tổng hợp chỉ gộp các dòng mà filter của
  quyền đó cho đọc.
- Người xem tỉnh chưa có khối: muốn có thì view tổng hợp của tỉnh phải thêm cột số tầng.
