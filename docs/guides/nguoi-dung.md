<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Hướng dẫn cho người dùng

Hướng dẫn cho cán bộ, nhân viên và người duyệt của một đơn vị. Tên mục trên menu lấy từ gói mà org đã bật, nên mỗi
org có menu khác nhau; ví dụ dưới đây dùng bản cài demo chính quyền (tài khoản `user.a`, `manager.a` của xã Thanh Đông).

## Đăng nhập

1. Mở địa chỉ của bản cài, bấm "Đăng nhập".
2. Trang đăng nhập hỏi tên đăng nhập và mật khẩu.
3. Người duyệt (vai trò `manager`) và mọi người ở đơn vị bắt buộc OTP được hỏi thêm mã OTP từ ứng dụng OTP trên
   điện thoại. Ở bản cài demo, `make otp` trên máy chủ in mã hiện tại.
4. Đơn vị cho phép Passkey thì thanh trên có nút "Thêm Passkey" (màn hình hẹp: cuối thanh menu); lần sau chọn Passkey trên trang đăng nhập thay mật
   khẩu. Ai phải nhập OTP vẫn nhập OTP sau Passkey.

Thanh trên luôn ghi đơn vị và tên người đăng nhập, có chuông thông báo và nút "Đăng xuất". Trên điện thoại, bấm nút
menu ở góc trái để mở menu.

## Trang chủ

Sau khi đăng nhập là "Trang chủ": một ô cho mỗi gói với lối tắt tới các trang của gói, bên dưới là "Việc đang chờ
bạn". Menu bên có nhóm "Chung" ("Trang chủ", "Việc của tôi") và một nhóm cho mỗi gói.

## Việc của tôi

"Việc của tôi" liệt kê việc đang chờ bạn hay vai trò của bạn xử lý, việc gần hạn nhất đứng đầu. Lọc theo hạn bằng
"Tất cả", "Quá hạn", "Còn hạn", "Không đặt hạn".

Bấm một việc để mở màn hình xử lý: thông tin hồ sơ (người gửi, lúc nhận, hạn), biểu mẫu của bước và các nút do gói
khai, ví dụ "Duyệt", "Trả lại" kèm ô "Ý kiến". Người lập hồ sơ không tự duyệt được hồ sơ của mình (quy tắc bốn mắt);
người duyệt phải đăng nhập có OTP.

## Danh mục

Danh mục là danh sách của gói, ví dụ "Cơ sở nhà, đất" hay "Kho".

- Gõ vào ô "Tìm" rồi bấm "Tìm"; lọc theo các ô lọc của danh mục.
- Đổi kiểu xem bằng "Bảng", "Thẻ", và "Kanban", "Lịch" khi gói khai. Ở Kanban, chuyển thẻ bằng kéo thả hay nút
  "Chuyển sang"; hai người chuyển cùng lúc thì người sau được báo.
- Bấm chữ ở cột đầu của một dòng (thường là mã) để mở chi tiết: các ô của dòng, bảng con (ví dụ tòa nhà, phòng), giấy tờ đính kèm và các
  khối của dòng đó.
- Trên chi tiết có các nút do gói khai, ví dụ "Sửa", "Thêm tòa", "Đính kèm tệp", "Lập hồ sơ rà soát". Bảng con có
  nút "Nạp từ tệp" cho người được thêm dòng: tải tệp mẫu, chọn tệp Excel hay CSV, xem trước lỗi theo dòng, rồi nạp cả
  tệp.
- Nút "Xuất" tải danh sách đang lọc ra CSV, Excel hay PDF, chỉ gồm các dòng bạn được xem.

Bạn chỉ thấy dữ liệu của đơn vị mình; cán bộ chỉ thấy cơ sở được phân công.

## Biểu mẫu

Mục có biểu tượng biểu mẫu trên menu, ví dụ "Lập đề nghị cấp vật tư", mở một biểu mẫu do gói khai. Điền các ô,
bấm nút gửi ở cuối. Bấm hai lần hay mất mạng giữa chừng rồi gửi lại cùng nội dung vẫn chỉ tạo một hồ
sơ. Biểu mẫu khởi tạo quy trình thì hồ sơ tới bảng việc của người duyệt.

## Theo dõi hồ sơ đã lập

Mục "… đã lập", ví dụ "Hồ sơ rà soát đã lập" hay "Đề nghị đã lập", liệt kê hồ sơ bạn đã lập. Lọc bằng "Đang xử lý",
"Đã kết thúc", "Tất cả". Mở một hồ sơ để thấy bước đang chờ, vai trò hay đơn vị đang xử lý, các bước đã qua và kết
quả. Ý kiến, quyết định và danh tính người xử lý không hiện ở đây; chỉ người lập mở được trang này.

## Thông báo

Chuông trên thanh trên hiện số thông báo chưa đọc, không cần tải lại trang. Thông báo tới khi có việc mới cho vai trò
của bạn, việc sắp quá hạn, hay hồ sơ bạn lập sang bước mới hoặc kết thúc. Bấm chuông để xem danh sách; bấm một dòng
để mở đúng việc hay hồ sơ, dòng đó thành đã đọc. "Đánh dấu đã đọc hết" xóa số trên chuông. Email và thông báo đẩy lên
điện thoại chưa có.

## Trợ lý

- **Hỏi văn bản:** gõ câu vào ô "Câu hỏi", bấm "Hỏi", hay bấm một câu mẫu. Trợ lý trả lời bằng câu trích nguyên văn
  kèm căn cứ; không đủ căn cứ thì hiện "Trợ lý không trả lời" kèm lý do. Trả lời cần mô hình đang chạy trên máy chủ
  và có thể mất hàng chục giây.
- **Hỏi dữ liệu:** bấm một câu mẫu để xem bảng kết quả; "Xem câu truy vấn" hiện đúng câu đã chạy. Trợ lý chỉ đọc
  được dữ liệu bạn được xem.
