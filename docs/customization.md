<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Chỉnh ở đâu

Ba cột là ba danh sách độc lập, đọc theo cột: mỗi cột kể những gì chỉnh được ở chỗ đó, không phải ba cách làm cùng một
việc.

| Chỉnh trên giao diện (quản trị org) | Sửa tệp khai báo của gói | Lệnh trên máy chủ (người vận hành) |
|---|---|---|
| Bật, tắt gói cho cả org (trang "Ứng dụng") | `app.yaml`: menu, trang, khối, vai trò thấy từng mục | Cài, gỡ gói: `make app-install APP=<gói>`, `make app-uninstall` |
| Nhãn, ẩn hiện, thứ tự của mục menu, cột, trường, khối (chế độ "Chỉnh sửa") | Cấu hình thành phần: danh mục, biểu mẫu, bảng điều hành, bản đồ, trang, trợ lý, mẫu báo cáo | Dựng một org theo mẫu: `make install PRESET=<mẫu>` |
| Kiểu trình bày của mục và khối (Bảng, Thẻ, Kanban, Lịch, Gọn, Đầy đủ…) trong các kiểu gói đã khai | BPMN và khai báo bước (biểu mẫu, nút của từng bước) | Thương hiệu: `branding.json` trong thư mục `MORTISE_BRANDING_DIR`, không cần dựng lại image; cả tên gọi vai trò như "Cán bộ", "Nhân viên" (`role_labels`, [ADR 0117](adr/0117-role-labels-per-org.md)) |
| Thêm, gỡ khối mà gói đã khai; ngưỡng của thẻ số | Luật ngưỡng thiết bị, bảng phân cấp thẩm quyền mặc định, settings | Xóa OTP hay Passkey của một tài khoản khi mất thiết bị: trang quản trị Keycloak |
| Trường tùy chỉnh (chữ, số, ngày, lựa chọn) trên bảng gói đã mở cho trường tùy chỉnh | Quyền dữ liệu Hasura (lọc theo tenant) | Tài khoản thiết bị: `make device-add` |
| Biểu mẫu: phần, hai trường một dòng, thêm bắt buộc, gợi ý, kiểu ô, vị trí trường tùy chỉnh ("Thiết kế biểu mẫu") | Kiểu trường, quy trình hay bảng mà biểu mẫu gửi tới | |
| Bước của quy trình trong tập con: thêm, bớt, sắp lại, người làm, nút duyệt, nhánh rẽ, bước chờ ("Thiết kế quy trình", quản trị org) | Quy trình ngoài tập con (điều kiện tự viết, nhiều nhánh), biểu mẫu của bước | |
| "Về mặc định" xóa phần đã chỉnh | **Migration SQL**: bảng, view tính số, ràng buộc | Xóa tài khoản, vai trò ngoài `manager`, `tenant_admin`, `rollup_reader`: trang quản trị Keycloak, chỉ mở trong máy chủ |
| Cách đăng nhập của từng đơn vị: OTP cho mọi người hay chỉ người duyệt, Passkey (trang "Đăng nhập") | `protected_data` trong `app.yaml`: gói giữ dữ liệu cần bảo vệ | |
| Vai trò nhận từng bước ở đơn vị con, trong các vai trò gói cho chọn (trang "Phân cấp thẩm quyền", quản trị tenant cha) | `choices` của bảng phân cấp: vai trò được chọn ở từng dòng | |
| Tài khoản của đơn vị: tạo, vai trò, khóa, mật khẩu tạm (trang "Người dùng", mọi quản trị đơn vị) | | Đồng bộ lại danh bạ sau khi sửa trên Keycloak: `make users-sync` |
| Tên org, gói bật và quản trị đầu tiên của bản cài trắng (trang `/setup`, một lần, cần mã thiết lập) | | Mã thiết lập cho `/setup`: `make install PRESET=blank` in mã, `make setup-code` cấp lại |
| Tên, khẩu hiệu, logo, màu của bản cài (trang "Thương hiệu", quản trị org) | | |

Gói "chỉ gồm tệp khai báo" (`DECLARATIVE_APPS` trong Makefile, ví dụ `supplies-commune`, `field-ops`, `tasks`) không có mã chạy,
nhưng vẫn có migration SQL: bảng mới và số tính sẵn cần người viết SQL. `facilities-commune` còn một bộ nạp dữ liệu
demo bằng Python nên không nằm trong danh sách đó. Cách làm từng việc trên giao diện:
[guides/quan-tri-org.md](guides/quan-tri-org.md).
