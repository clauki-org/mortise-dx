<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0118. Vòng đời cơ sở: quản trị xã thêm, sửa và thanh lý thay cho xóa

- Trạng thái: Chấp nhận
- Ngày: 2026-12-05
- Bổ sung: [ADR 0015](0015-assignment-as-data.md) (phân công là dữ liệu),
  [ADR 0078](0078-app-switcher-and-per-app-sidebar.md) (nút tạo mới trên danh sách)

## Bối cảnh

Gói cơ sở vật chất xã cho quản trị xã (`tenant_admin`) thêm và xóa cơ sở qua Hasura, nhưng giao diện không có nút
thêm, biểu mẫu "Sửa" chạy bằng vai trò `user` nên quản trị xã chỉ sửa được cơ sở mình được phân công phụ trách, và cơ
sở hết dùng không có cách nào ra khỏi bản đồ, số của xã ngoài việc xóa. Xóa làm mất tòa, phòng, giấy tờ và nhật ký đi
kèm, và bị khóa ngoại chặn ngay khi cơ sở đã có tòa hay tin công khai.

## Quyết định

- Danh mục "Cơ sở nhà, đất" có nút "Thêm cơ sở" (`list.actions`), mở biểu mẫu `forms/facility.yaml` chạy bằng
  `tenant_admin`; mục biểu mẫu khai `roles: [tenant_admin]` nên chỉ quản trị xã thấy nút. Cơ sở mới chưa có người phụ
  trách: cán bộ chỉ thấy nó sau khi được phân công.
- Biểu mẫu "Sửa" cơ sở khai `role: [tenant_admin, user]`: quản trị xã sửa mọi cơ sở của xã, cán bộ phụ trách vẫn chỉ
  sửa cơ sở của mình.
- Tình trạng thứ ba `disposed` ("Đã thanh lý") thay cho xóa. Chỉ quản trị xã đặt được: quyền update của `user` có
  điều kiện `status <> disposed` ở cả filter lẫn check, nên cán bộ phụ trách không thanh lý được và cũng không sửa cơ
  sở đã thanh lý. Không vai trò nào còn quyền xóa cơ sở qua Hasura; bài kiểm thử dọn cơ sở thử bằng psql.
- Cơ sở đã thanh lý không vào số nào: các view vốn lọc theo `in_use`, `surplus` (diện tích, số theo tình trạng, tổng
  hợp cho tỉnh) và hai lớp của bản đồ trụ sở tự bỏ nó; `facility_coverage`, `data_quality` và các điều kiện có tên của
  danh mục được viết lại để bỏ nó. Nó vẫn tìm, lọc và mở được trong danh mục cùng tòa, phòng, giấy tờ, nhật ký.
- CSDL chặn hai trường hợp: thanh lý cơ sở đang có tin công khai còn hạn nhận đăng ký, và đăng tin cho cơ sở đã thanh
  lý. Hồ sơ rà soát nằm trong Flowable nên CSDL không thấy; ô "Tình trạng" của biểu mẫu nhắc kết thúc hồ sơ trước.

## Hệ quả

- Quản trị xã tự quản lý danh mục cơ sở trên giao diện; số của xã và bản đồ không còn tính cơ sở đã bỏ.
- Mở rộng CHECK của cột `status` phải thay ràng buộc trong migration của gói viết tay; `scripts/check-model-package.py`
  ghi đây là lỗi đã biết.
- Còn thiếu trên giao diện: phân công cán bộ phụ trách, người duyệt (bảng `facility_assignments`, chỉ ghi qua API);
  nút "Thêm tòa", "Thêm phòng" chạy bằng vai trò `user`, nên tòa của cơ sở mới chỉ thêm được trên giao diện sau khi có
  người phụ trách; nút "Lập hồ sơ rà soát" vẫn hiện trên cơ sở đã thanh lý; trợ lý đếm cơ sở trên bảng gốc vẫn tính cơ
  sở đã thanh lý khi câu hỏi không lọc theo tình trạng.
- Lớp "Vị trí trên bản đồ" trong chi tiết cơ sở vẫn hiện điểm của cơ sở đã thanh lý, để biết nó từng ở đâu.
