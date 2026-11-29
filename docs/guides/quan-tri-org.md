<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Hướng dẫn cho quản trị org

Quản trị org là người có vai trò `tenant_admin` ở tenant gốc của org (tenant không có cha). Ở bản cài demo chính
quyền đó là `admin.tinh`, ở bản cài demo điện mặt trời là `admin.dmt` (tài khoản, mật khẩu:
[README](../../README.md#chạy-từ-mã-nguồn)). Quản trị một đơn vị con, ví dụ `admin.a` của xã Thanh Đông, không thấy
trang "Ứng dụng" hay nút "Chỉnh sửa"; mở thẳng `/packages` thì trang báo "Chỉ quản trị org mở được trang này".

Mọi việc dưới đây áp cho mọi đơn vị trong org và không đổi dữ liệu. Cài, gỡ gói, thương hiệu, tài khoản là việc của
người vận hành trên máy chủ (bảng "Chỉnh ở đâu" trong README).

## Bật, tắt một gói

1. Trên menu bên, nhóm "Chung", bấm "Ứng dụng".
2. Mỗi gói đã cài là một thẻ: tên, mô tả, dòng "Cần: …" (gói phải bật trước) hay "Không cần gói nào khác", nhãn
   "Đang bật" hay "Đã tắt".
3. Gạt công tắc của thẻ. Tắt thì gói biến mất khỏi ô "Chọn ứng dụng", cùng ô trên trang chủ và các khối của gói, ở
   mọi đơn vị; dữ liệu của gói giữ nguyên. Gạt lại thì hiện như cũ, kể cả phần đã chỉnh.
4. Công tắc bị khóa khi gói đang được một gói đang bật khác cần, hay gói cần một gói đang tắt; lý do ghi ngay dưới
   thẻ ("Chưa tắt được: …", "Chưa bật được: …"). CSDL từ chối thì thẻ hiện "Không đổi được trạng thái" kèm lý do.

Gói cài trước khi có trang này có thể chưa hiện trong danh sách; người vận hành chạy lại `make app-install
APP=<gói>` cho gói đó.

Kiểm chứng: `make e2e` (`platform/web/e2e/apps-page.spec.ts`).

## Chỉnh một trang

1. Chọn ứng dụng ở ô "Chọn ứng dụng" rồi mở trang cần chỉnh trên menu, ví dụ "Tổng quan" hay "Cơ sở nhà, đất" của
   ứng dụng "Cơ sở vật chất xã". Biểu mẫu tạo mới không có trên menu: mở bằng nút trên
   danh sách liên quan.
2. Bấm "Chỉnh sửa" ở góc phải phía trên trang. Bảng "Chỉnh sửa trang" mở ra, gồm các nhóm theo thành phần của trang:
   - **Mục trên menu:** ô "Tên trên menu", ô "Ẩn khỏi menu và trang chủ", nút lên, xuống, và "Kiểu hiển thị mặc định"
     khi gói khai nhiều kiểu cho mục này. Nút lên, xuống đổi chỗ với mục cùng nhóm loại trên menu (ví dụ hai danh
     mục). Ẩn một biểu mẫu tạo mới thì nút mở nó trên danh sách cũng ẩn.
   - **Khối trên trang** (trang gồm khối): mỗi khối có "Kiểu của khối …", nút lên, xuống, "Ẩn khối …", "Gỡ khối …";
     cuối nhóm là "Khối thêm vào trang" để chọn một mục khác của cùng gói rồi bấm "Thêm khối". Trang luôn giữ ít
     nhất một khối đang hiện.
   - **Cột và trường của danh mục** hay **Trường của biểu mẫu:** ô "Nhãn của cột …", ô "Hiện cột … trong danh sách"
     (danh mục) hay "Ẩn trường …" (biểu mẫu), nút lên, xuống. Trường đọc qua quan hệ chỉ đổi được nhãn.
   - **Khối và thẻ số của bảng điều hành:** "Tiêu đề của khối …", "Ẩn khối …", thứ tự, rồi nhãn và ngưỡng của từng
     thẻ số.
3. Đổi nhãn: gõ chữ mới rồi nhấn Enter hay bấm ra ngoài ô. Mỗi thay đổi vào danh sách "… thay đổi chờ lưu" ở cuối
   bảng; "Hoàn tác" bỏ thay đổi sau cùng.
4. Bấm "Lưu". Vùng trạng thái báo "Đã lưu N thay đổi." hay "Đã lưu N thay đổi, M bị từ chối."; thay đổi bị từ chối ở
   lại danh sách kèm lý do. Trang chỉ đổi sau khi lưu: bản nháp không xem trước.
5. Thay đổi làm cấu hình hỏng thì bảng báo "Các thay đổi này chưa dùng được"; lưu vẫn được nhưng trang tiếp tục hiện
   theo cấu hình của gói cho tới khi sửa lại.
6. Bấm lại nút ở góc trên để thoát. Còn thay đổi chưa lưu thì nút ghi "Bỏ thay đổi và thoát chỉnh sửa" và bản nháp bị
   bỏ.

Danh mục của tỉnh trống vì tỉnh không đọc bảng cơ sở của xã. Để xem kết quả, đăng nhập một tài khoản xã (ví dụ
`user.a`) ở cửa sổ riêng tư khác.

Kiểm chứng: `make e2e` (`platform/web/e2e/edit-mode.spec.ts`: đổi khối "Cơ sở nhà, đất" trên "Tổng quan" sang
Kanban, đổi nhãn cột "Địa chỉ", cán bộ xã Thanh Đông thấy cả hai, "Về mặc định" trả lại như gói).

## Về mặc định

Trong bảng "Chỉnh sửa trang" của một mục, bấm "Về mặc định" rồi "Lưu". Mọi phần đã chỉnh của mục đó bị xóa, trang
hiện lại theo cấu hình của gói. Nút chỉ bấm được khi mục có phần chỉnh. Cài lại gói không xóa phần chỉnh; chỉ "Về
mặc định" xóa.

## Thêm trường tùy chỉnh

Trường tùy chỉnh thêm một cột cho bảng mà gói đã mở cho trường tùy chỉnh. Ở các gói hiện có, đó là bảng cơ sở và bảng
phòng của gói cơ sở vật chất xã, và bảng mặt hàng của gói Kho.

1. Mở danh mục, ví dụ "Cơ sở nhà, đất", bấm "Chỉnh sửa".
2. Kéo xuống nhóm "Trường tùy chỉnh". Thêm, sửa, xóa ở nhóm này được lưu ngay, không qua "Lưu" và "Hoàn tác" ở trên.
3. Danh mục có nhiều bảng thì chọn ở ô "Bảng".
4. Điền "Mã" (chữ thường không dấu, số, gạch dưới; không đổi được sau khi tạo), "Nhãn" (chữ hiện trên danh mục,
   biểu mẫu, tệp xuất), "Kiểu" (Chữ, Số, Ngày, Lựa chọn; không đổi được sau khi tạo). Kiểu Lựa chọn thì điền "Các
   lựa chọn", mỗi dòng một lựa chọn. Đánh dấu "Bắt buộc" nếu cần: xét khi thêm dòng và khi sửa trường tùy chỉnh của
   dòng, dòng cũ không bị khóa.
5. Bấm "Thêm trường". Thông báo "Đã thêm trường …" hiện ra và trường có trong bảng danh sách với nút "Sửa", "Xóa".
6. Người dùng của mọi đơn vị thấy cột mới trên danh mục, chi tiết, biểu mẫu "Sửa" và tệp xuất. CSDL từ chối giá trị
   sai kiểu kèm tên trường.

Giới hạn hiện tại: chưa tìm, lọc hay sắp xếp theo trường tùy chỉnh; Kanban, Lịch và nạp từ tệp chưa có chúng.

Kiểm chứng: `make e2e` (`platform/web/e2e/custom-fields.spec.ts`), smoke gói
(`apps/facilities-commune/tests/custom-fields.sh`).

## Việc chưa làm được trên giao diện

- Đổi tên, logo, màu của org: người vận hành sửa `branding.json` trong thư mục `MORTISE_BRANDING_DIR`.
- Tạo tài khoản, gán vai trò: trang quản trị Keycloak, chỉ mở trong máy chủ.
- Thêm bảng mới, quy trình mới, đổi quyền dữ liệu: sửa tệp của gói (gồm migration SQL), rồi cài lại gói.
- Sửa bảng phân cấp thẩm quyền: qua API GraphQL (`docs/api.md`), chưa có màn hình.
