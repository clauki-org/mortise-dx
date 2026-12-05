<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0078. Ô chuyển app, thanh bên theo app đang mở và biểu mẫu tạo mới thành nút trên trang

- Trạng thái: Chấp nhận
- Ngày: 2026-11-29

## Bối cảnh

Thanh bên gom mọi mục của mọi gói đã cài thành một nhóm mỗi gói ([ADR 0044](0044-menu-groups-and-icons.md)). Mỗi gói
thêm vào làm menu dài thêm; gói kho có bốn biểu mẫu tạo mới đứng cạnh danh sách mà chúng ghi vào, nên người dùng
không đoán được mục nào mở một danh sách, mục nào mở một biểu mẫu. Ràng buộc:

- Khung giao diện không biết nghiệp vụ: tên app, mô tả và mục đọc từ bảng, không từ mã.
- Quyền đọc menu đã lọc theo vai trò và gói tắt ([ADR 0065](0065-package-on-off.md)); không làm lại việc đó ở chỗ
  khác.
- Phần chỉnh của org (ẩn, thứ tự, nhãn, [ADR 0060](0060-config-overrides.md)) và chế độ Chỉnh sửa
  ([ADR 0070](0070-in-page-edit-mode.md)) vẫn áp lên menu.
- Biểu mẫu vẫn mở được theo địa chỉ: tin nhắn, dấu trang, nút "Lập tiếp" và liên kết của bảng điều hành trỏ tới nó.

Các lựa chọn đã xét cho ô chuyển app: lớp nổi (popover) trên thanh bên, hay danh sách mở ngay trong thanh bên. Lớp nổi
nằm ngoài thanh bên trong cây tài liệu, nên trên điện thoại thứ tự Tab tách khỏi menu gập; danh sách trong thanh bên
giữ Tab theo đúng thứ tự trên màn hình. Chọn danh sách trong thanh bên.

## Quyết định

- Đầu thanh bên là ô chuyển app: một nút có `aria-expanded` mở danh sách các app đang bật (tên và biểu tượng của mục
  đầu). App đang hiện có `aria-current`. Mỗi app là liên kết tới mục đầu tiên của nó trên thanh bên; chọn xong thì
  danh sách đóng và tiêu điểm về nút, Escape cũng đóng. Danh sách app dựng từ menu đã lọc. Danh sách không có mô tả
  của gói: ở bề ngang thanh bên, mô tả cắt còn một dòng đứt giữa câu và không đọc ra ý; mô tả đủ có ở Trang chủ và
  trang "Ứng dụng".
- Từ cỡ `sm`, người dùng kéo mép phải thanh bên để đổi bề rộng, trong khoảng 200 tới 480 điểm ảnh (mặc định 260); tay
  kéo là `separator` nhận phím mũi tên, Home, End, bấm đúp về mặc định. Bề rộng lưu trong bộ nhớ của trình duyệt, theo
  máy chứ không theo tài khoản, vì bề rộng hợp lý tùy màn hình.
- App hiện tại suy từ đường dẫn `/apps/<gói>/...`. Trang dùng chung (trang chủ, việc của tôi, trang "Ứng dụng") hiện
  app mở gần nhất, nhớ trong bộ nhớ của trình duyệt; app đó không còn trên ô chuyển app thì không hiện app nào.
- Thanh bên: ngay dưới ô chuyển app là mục của app đang hiện, xếp theo loại thành phần theo thứ tự Trang, Danh mục,
  Theo dõi, Bảng điều hành, Báo cáo, Bản đồ, Trợ lý, Biểu mẫu; loại khác xếp cuối để không mục nào biến mất. Trong
  cùng loại giữ thứ tự của gói sau phần chỉnh. Nhóm dùng chung đứng cuối, sau một đường kẻ: đổi app thì phần đổi theo
  nằm sát ô vừa bấm. Nhóm mẫu của lõi là app cuối trên ô chuyển app.
- Mục của app là một danh sách liền, không in tên loại (bổ sung ngày 2026-12-04). Mỗi loại thường chỉ có một mục, nên
  in tên loại thì gần như mục nào cũng có tiêu đề riêng, thanh bên rối mắt; tên app đã ở ô chuyển app ngay trên. Nhóm
  vẫn mang tên app cho trình đọc màn hình.
- Mục menu khai được `on_menu: false` (contracts/app.schema.json): mục không lên thanh bên, trang chủ hay ô chuyển app
  nhưng vẫn mở theo địa chỉ. Danh sách của danh mục (`list.actions`), trang (`actions`) và trang theo dõi hồ sơ
  (`actions`) khai nút tạo mới `{ form, label }`; nút là liên kết tới biểu mẫu `form` của chính gói và chỉ hiện khi
  người xem thấy mục đó. `make check-fast` (scripts/check-create-actions.py) kiểm `form` là một mục `component: form`
  trong menu của cùng gói.
- Các gói trên nhánh chính đưa biểu mẫu tạo mới ra khỏi menu và đặt nút trên danh sách hay trang theo dõi liên quan.

## Hệ quả

- Thêm gói không làm thanh bên dài ra; nhãn nhóm cho biết mỗi mục mở loại trang nào.
- Mở mục của app khác cần thêm một lần bấm (mở ô chuyển app). Lối tắt từng app trên trang chủ vẫn còn.
- Đưa một mục lên, xuống ở chế độ Chỉnh sửa đổi thứ tự trong cả gói; khi mục kề bên thuộc loại khác, thanh bên không
  thấy đổi vì hai mục ở hai nhóm. Thứ tự trong nhóm vẫn đúng.
- Mục org ẩn khỏi menu cũng ẩn nút tạo mới trỏ tới nó.
- Bài e2e mở mục menu qua ô chuyển app (`openMenuItem` thử lần lượt từng app), biểu mẫu ngoài menu mở bằng nút.

## Cập nhật 2026-12-05

Ô chuyển app hiện biểu tượng của gói (`icon` trong app.yaml, cùng bộ hình với trang chào), không còn biểu tượng của
mục đầu: mục đầu của nhiều gói cùng là trang tổng quan hay danh sách, nên nhiều app trông như nhau. Giao diện đọc
view `platform.app_icons` (chỉ mã gói và biểu tượng của gói đang bật ở tenant); gói không khai biểu tượng dùng hình
chung.
