<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0074. Ba gói văn phòng dùng chung: luật nằm trong CSDL và quyền

- Trạng thái: Chấp nhận
- Ngày: 2026-11-29
- Bổ sung bởi: [ADR 0097](0097-unit-user-admin.md) (danh bạ người dùng)

## Bối cảnh

Không gian [H] Con người số của đề kể Kanban và lịch, cổng giao tiếp, ổ đĩa, kho tri thức. Nền tảng đã có thành phần
Kanban và Lịch (ADR 0066) và kho tệp có quét mã độc (ADR 0010, ADR 0041), nhưng chưa gói nào dùng chúng cho việc chung
của mọi org; trang "Ứng dụng" (ADR 0065) của mỗi org vì thế chỉ có gói ngành.

Một gói chỉ gồm một bảng cộng kiểu Kanban sẽ lặp lại thành phần: gói như vậy không thêm gì so với thành phần. Đã xét ba bộ
gói (Công việc, Lịch công tác, Tài liệu; Công việc, Bảng tin, Ổ đĩa; thêm trò chuyện). Lịch công tác riêng là gói
nghèo nhất: biểu mẫu chưa nhập được giờ, Lịch chỉ đọc, nên chỉ còn là một kiểu xem. Trò chuyện cần thành phần Tầng 2
mới và danh bạ người dùng, cỡ lớn hơn mọi gói khai báo.

## Quyết định

Ba gói khai báo (SQL và YAML, không mã chạy, nằm trong `DECLARATIVE_APPS`), cài được ở mọi org, chữ không gắn ngành:

- `tasks` "Giao việc": kéo thẻ là nhận việc (quyền update của `user` đặt người nhận bằng `X-Hasura-User-Id`), người khác
  không sửa được việc đã có người nhận, chỉ `manager` đặt "Xong", CHECK trạng thái đã bắt đầu phải có người nhận, việc
  quá hạn tính trong view và bấm được từ bảng điều hành (ADR 0072).
- `bulletin` "Bảng tin nội bộ": tin phải đọc, mỗi người xác nhận đúng một lần (UNIQUE, khóa ngoại ghép với cột hằng
  `must_ack` để CSDL chặn xác nhận tin không cần đọc), "Tin cần đọc" của riêng mình qua view lọc theo người hỏi; lịch
  công tác là một loại tin, xem bằng kiểu Lịch.
- `drive` "Ổ đĩa đơn vị": thư mục dùng chung, mở, riêng; tài liệu lọc qua quan hệ tới thư mục nên đọc thẳng GraphQL
  không lộ thư mục riêng; chỉ mục duy nhất từng phần cho một bản hiệu lực mỗi số văn bản; bảng nối tệp không sửa, xóa.

Tên người làm lấy từ token: Hasura nhận `x-hasura-user-name` (= `preferred_username`), quyền của gói đặt bằng `set`.
Cả hai mẫu cài (`chinh-quyen`, `dien-mat-troi`) cài ba gói kèm dữ liệu demo riêng của mỗi org; CI cài, smoke, rồi gỡ ba
gói trước các gói khác.

## Hệ quả

- Trang "Ứng dụng" của mỗi org có gói ngành và ba gói dùng chung cho cả hai org.
- Chưa có danh bạ người dùng nên chỉ có thao tác tự phục vụ: tự nhận việc, tự xác nhận; chưa giao việc cho một người
  cụ thể, chưa biết "ai chưa đọc". Chuông thông báo (ADR 0073) chỉ sinh từ quy trình, chưa từ dòng của gói. Khối của gói
  này chưa hiện được trong bản ghi của gói khác (ADR 0068 chỉ trong cùng gói). Các việc đó cần mã nền tảng, để sau.
- Dữ liệu demo không mang tệp (bộ nạp không gọi API tệp) và không mang lượt xác nhận (cần token của người xác nhận).
- Job e2e của CI dài thêm vì ba lần cài, smoke, gỡ; trần nâng lên 60 phút.
