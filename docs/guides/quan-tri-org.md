<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Hướng dẫn cho quản trị org

Quản trị org là người có vai trò `tenant_admin` ở đơn vị gốc của org (đơn vị không có đơn vị cha). Ở bản cài demo
chính quyền đó là `admin.tinh`, ở bản cài demo điện mặt trời là `admin.dmt` (tài khoản, mật khẩu:
[docs/operations.md](../operations.md#tài-khoản-demo)). Quản trị một đơn vị con, ví dụ `admin.a` của xã Thanh Đông, không thấy
trang "Ứng dụng", "Đăng nhập", "Thương hiệu", "Thiết kế quy trình" hay nút "Chỉnh sửa"; mở thẳng `/packages` thì trang báo "Chỉ
quản trị đơn vị gốc mở được trang này".

Phần chỉnh giao diện, gói và quy trình áp cho mọi đơn vị trong org và không đổi dữ liệu. Cách đăng nhập và phân cấp
thẩm quyền chọn theo từng đơn vị. Tài khoản, nhật ký và giám sát trợ lý chỉ của đơn vị mình. Thương hiệu áp cho cả
bản cài. Cài, gỡ gói, xóa tài khoản là việc của người vận hành trên máy chủ (bảng "Chỉnh ở đâu" trong README).

Trên giao diện, quản trị org được gọi là "quản trị đơn vị gốc" và mỗi gói hiện là một "ứng dụng". Thông báo lỗi chỉ
nhắc hai nơi cần báo: "quản trị đơn vị" cho việc làm được trên giao diện (quyền, vai trò, tài khoản, mục trong danh
sách), "bộ phận kỹ thuật" cho việc trên máy chủ hay trong tệp của gói, tức người vận hành trong hướng dẫn này.

Ai thấy mục nào trong nhóm "Chung" của menu bên:

| Mục | Ai thấy |
|---|---|
| "Ứng dụng", "Đăng nhập", "Thiết kế quy trình", nút "Chỉnh sửa" và "Thiết kế biểu mẫu" | Quản trị org (`tenant_admin` của đơn vị gốc) |
| "Thương hiệu" | Quản trị org; chỉ quản trị của đơn vị gốc chạy bản cài (`MORTISE_ORG_TENANT`) lưu được |
| "Phân cấp thẩm quyền" | Quản trị của đơn vị có đơn vị con |
| "Người dùng", "Nhật ký thay đổi", "Giám sát trợ lý", "Văn bản của trợ lý", "Tạo ứng dụng bằng trợ lý" | Mọi quản trị đơn vị, kể cả quản trị xã |
| "Kho dữ liệu" | Mọi người; quản trị đơn vị thấy thêm phần dữ liệu gốc đã lưu trữ |
| "Giả lập thiết bị" | Mọi quản trị đơn vị, chỉ trên bản cài bật `SIMULATOR_CONTROL=on` (bản demo) |

## Thiết lập bản cài trắng

Bản cài dựng bằng `make install PRESET=blank` chưa có tài khoản nào. Người vận hành nhận từ lệnh cài địa chỉ `/setup`
và một mã thiết lập dùng một lần ([ADR 0109](../adr/0109-first-run-setup.md)):

1. Mở `/setup`, nhập mã (gõ có gạch hay không, chữ thường hay hoa đều được), bấm "Tiếp tục". Mã sai thì trang báo còn
   mấy lần thử; sai nhiều lần thì trang tạm khóa vài phút rồi nhận lại chính mã đó. Mã hết hạn hay bị mất thì nhờ người
   vận hành chạy `make setup-code` để lấy mã mới.
2. Đặt tên org (tên hiển thị của đơn vị gốc; mã đơn vị `org` không đổi) và chọn gói để bật. Chọn một gói thì gói nó
   cần được chọn theo. Gói không chọn vẫn được cài, bật sau trên trang "Ứng dụng".
3. Tạo tài khoản quản trị org đầu tiên: tên đăng nhập, tên hiển thị, email nếu có. Bấm "Hoàn tất".

Trang hiện mật khẩu tạm một lần; chép rồi bấm "Đăng nhập". Lần đăng nhập đầu phải đặt mật khẩu mới. Từ đó `/setup` khóa
hẳn, kể cả với mã vừa dùng; quản trị đầu tiên tạo tài khoản cho người khác trên trang "Người dùng". Mất mật khẩu tạm
trước khi đăng nhập: người vận hành đặt lại trên trang quản trị Keycloak. Trang báo "Tài khoản chưa bật được" thì thiết
lập đã lưu nhưng Keycloak chưa bật tài khoản: người vận hành bật nó trên trang quản trị Keycloak.

## Bật, tắt một gói

1. Trên menu bên, nhóm "Chung", bấm "Ứng dụng".
2. Mỗi gói đã cài là một thẻ: tên, mô tả, dòng "Cần: …" (gói phải bật trước) hay "Không cần ứng dụng nào khác", nhãn
   "Đang bật" hay "Đã tắt".
3. Gạt công tắc của thẻ. Tắt thì gói biến mất khỏi ô "Chọn ứng dụng", cùng ô trên trang chủ và các khối của gói, ở
   mọi đơn vị; dữ liệu của gói giữ nguyên. Gạt lại thì hiện như cũ, kể cả phần đã chỉnh.
4. Công tắc bị khóa khi gói đang được một gói đang bật khác cần, hay gói cần một gói đang tắt; lý do ghi ngay dưới
   thẻ ("Chưa tắt được: …", "Chưa bật được: …"). Hệ thống từ chối thì thẻ hiện "Không đổi được trạng thái" kèm lý do.

Gói đã cài mà không có thẻ thì người vận hành chạy lại `make app-install APP=<gói>` cho gói đó.

![Trang "Ứng dụng" của `admin.tinh`: nút "Nhập cấu hình", "Xuất cấu hình" và thẻ của từng gói](../assets/screens/trang-ung-dung.png)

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
phòng của gói cơ sở vật chất xã, bảng mặt hàng của gói Kho, và bảng thư mục của gói Ổ đĩa đơn vị.

1. Mở danh mục, ví dụ "Cơ sở nhà, đất", bấm "Chỉnh sửa".
2. Kéo xuống nhóm "Trường tùy chỉnh". Thêm, sửa, xóa ở nhóm này được lưu ngay, không qua "Lưu" và "Hoàn tác" ở trên.
3. Danh mục có nhiều bảng thì chọn ở ô "Bảng".
4. Điền "Mã" (chữ thường không dấu, số, gạch dưới; không đổi được sau khi tạo), "Nhãn" (chữ hiện trên danh mục,
   biểu mẫu, tệp xuất), "Kiểu" (Chữ, Số, Ngày, Lựa chọn; không đổi được sau khi tạo). Kiểu Lựa chọn thì điền "Các
   lựa chọn", mỗi dòng một lựa chọn. Đánh dấu "Bắt buộc" nếu cần: xét khi thêm dòng và khi sửa trường tùy chỉnh của
   dòng, dòng cũ không bị khóa.
5. Bấm "Thêm trường". Thông báo "Đã thêm trường …" hiện ra và trường có trong bảng danh sách với nút "Sửa", "Xóa".
6. Người dùng của mọi đơn vị thấy cột mới trên danh mục, chi tiết, biểu mẫu "Sửa" và tệp xuất. Hệ thống từ chối giá
   trị sai kiểu kèm tên trường.

Giới hạn hiện tại: chưa tìm, lọc hay sắp xếp theo trường tùy chỉnh; Kanban, Lịch và nạp từ tệp chưa có chúng.

![Bảng "Chỉnh sửa trang" mở trên "Cơ sở nhà, đất" của `admin.tinh`](../assets/screens/che-do-chinh-sua.png)

Kiểm chứng: `make e2e` (`platform/web/e2e/custom-fields.spec.ts`), smoke gói
(`apps/facilities-commune/tests/custom-fields.sh`).

## Thiết kế biểu mẫu

Trình thiết kế sắp lại biểu mẫu của gói cho mọi đơn vị trong org: chia phần, đặt hai trường chung một dòng, thêm bắt
buộc, gợi ý, đổi kiểu ô, đưa trường tùy chỉnh vào biểu mẫu. Không sửa tệp của gói; phần thiết kế lưu ở lớp ghi đè như
chế độ "Chỉnh sửa" ([ADR 0096](../adr/0096-form-designer.md)).

1. Mở biểu mẫu, ví dụ "Tạo thư mục của tôi" của ứng dụng "Ổ đĩa đơn vị", bấm "Thiết kế biểu mẫu" ở góc phải phía trên.
2. Màn hình có ba ô: "Trường có thể thêm" (trường đang ẩn), khung biểu mẫu chia theo phần, và "Thuộc tính" của trường
   đang chọn. Bên dưới là "Xem trước", vẽ đúng như biểu mẫu sau khi lưu; bấm nút gửi ở đó chỉ kiểm, không gửi đi.
3. Kéo trường bằng tay nắm bên trái thẻ: vào khung để thêm, sang phần khác, lên xuống, hay về "Trường có thể thêm" để
   ẩn. Không dùng chuột: Tab tới tay nắm, phím cách để nhấc, phím mũi tên để di chuyển, phím cách để thả; hoặc dùng nút
   "Thêm", nút lên, xuống trên thẻ và ô "Phần", nút "Bỏ khỏi biểu mẫu" ở ô "Thuộc tính".
4. Thêm phần: gõ "Tên phần mới", bấm "Thêm phần", rồi kéo trường vào hay chọn phần đó ở ô "Phần" của trường. Đổi tên
   phần ở ô "Đổi tên phần".
5. Bấm tên một trường để chọn, rồi đổi ở ô "Thuộc tính": "Nhãn", "Gợi ý", "Bắt buộc", "Kiểu ô" (một dòng hay nhiều dòng
   với trường chữ; danh sách thả xuống hay nút chọn với trường lựa chọn), "Nửa dòng" (hai trường nửa dòng liền nhau
   đứng chung một dòng). Bắt buộc mà gói đặt không bỏ được; trường bắt buộc không ẩn được.
6. Biểu mẫu thêm dòng vào bảng đã mở cho trường tùy chỉnh có nút "+ Trường tùy chỉnh": thêm trường như ở mục trên,
   trường mới đứng cuối biểu mẫu. Định nghĩa trường lưu ngay khi bấm "Thêm trường". "Bắt buộc" ở ô "Thuộc tính" chỉ
   áp trên biểu mẫu này; muốn hệ thống đòi giá trị ở mọi nơi, đánh dấu "Bắt buộc" trong định nghĩa trường.
7. Bấm "Lưu". Danh sách "… thay đổi chờ lưu" kể từng điều sẽ ghi; vùng trạng thái báo "Đã lưu N thay đổi.", dòng bị
   hệ thống từ chối hiện kèm lý do.
8. "Về mặc định" đưa bản thiết kế về như gói khai; bấm "Lưu" để xóa phần đã thiết kế. Nhãn, ẩn, thứ tự của mục trên
   menu và định nghĩa trường tùy chỉnh giữ nguyên.

Biểu mẫu khởi tạo quy trình không có trường tùy chỉnh. Biểu mẫu mở từ danh mục ("Sửa", thêm dòng con) chưa thiết kế
được.

![Trình thiết kế của biểu mẫu "Tạo thư mục của tôi": "Trường có thể thêm", khung biểu mẫu, "Thuộc tính", "Xem trước"](../assets/screens/thiet-ke-bieu-mau.png)

Kiểm chứng: `make e2e` (`platform/web/e2e/form-designer.spec.ts`: quản trị tỉnh thêm trường ngày vào phần "Kiểm tra",
đặt bắt buộc, lưu; cán bộ xã Thanh Đông thấy trường trong phần đó và không gửi được khi bỏ trống).

## Thiết kế quy trình

Trang "Thiết kế quy trình" sửa các bước của một quy trình cho mọi đơn vị trong org mà không sửa tệp BPMN của gói
([ADR 0102](../adr/0102-process-designer.md)). Lưu là triển khai phiên bản mới: hồ sơ lập sau đó đi theo phiên bản mới,
hồ sơ đang chạy giữ phiên bản cũ tới khi kết thúc.

1. Trên menu bên, nhóm "Chung", bấm "Thiết kế quy trình", rồi chọn quy trình ở ô "Quy trình". Quy trình ghi "(chỉ xem)"
   là quy trình viết tay ngoài phần trang sửa được, ví dụ "Rà soát diện tích trụ sở" (rẽ nhánh theo điều kiện tự viết,
   có bước công khai); trang nêu lý do và liệt kê các bước. Muốn đổi nó thì sửa tệp của gói.
2. Bên trái là danh sách bước, bên phải là sơ đồ vẽ từ danh sách. Sơ đồ chỉ để xem; mọi thay đổi làm ở danh sách.
3. "Thêm bước người làm", "Thêm bước chờ" thêm vào cuối danh sách; nút "Lên", "Xuống" đổi chỗ, "Xóa" bỏ bước. Ví dụ
   thêm "Phòng Tài chính xem xét" trước bước duyệt: thêm bước người làm, gõ tên, bấm "Lên".
4. Mỗi bước người làm chọn:
   - Người làm "Theo vai trò" (ví dụ `manager`) hay "Theo bảng phân cấp". Theo bảng phân cấp thì vai trò lấy từ trang
     "Phân cấp thẩm quyền" của từng đơn vị; ô vai trò là vai trò mặc định cho đơn vị chưa có dòng nào.
   - "Hạn xử lý" dạng `P3D` (3 ngày), `PT4H` (4 giờ); bỏ trống là không có hạn.
   - "Nút Duyệt và Trả lại": trả lại thì hồ sơ kết thúc. Bước có nút này luôn bật "Người lập không tự
     duyệt". Bước đã có giữ nguyên nút của nó.
   - "Người lập không tự duyệt": người lập hồ sơ không tự làm bước này.
5. Bước chờ: hết "Thời gian chờ" thì hồ sơ tự sang bước sau.
6. "Thêm nhánh rẽ" đặt một nhánh ở đầu danh sách: so một biến người lập gửi khi lập hồ sơ (ví dụ `amount` lớn hơn
   `100`), đúng thì làm các bước trong nhánh, sai hay thiếu biến thì bỏ qua. Mỗi quy trình một nhánh, đứng trước mọi
   bước người làm.
7. Bấm "Lưu và triển khai". Trang báo phiên bản mới và các đơn vị đã nhận; lỗi thì báo lý do, ví dụ người khác vừa lưu
   (tải lại trang). Bước mới có biểu mẫu mặc định: ô "Ý kiến" và nút "Hoàn thành" hay "Duyệt", "Trả lại".
8. "Về bản gốc" triển khai lại đúng bản gói đã cài. "Lịch sử triển khai" ghi ai lưu, lúc nào, đơn vị nào đã nhận.

Cài lại gói (`make app-install`) giữ bản của org khi tệp của gói không đổi. Gói lên bản mới với quy trình khác thì bản
của gói thay bản của org; thiết kế lại trên bản mới.

Kiểm chứng: `make test` (`test_design_bpmn.py`, `test_design_routes.py`), `make e2e`
(`platform/web/e2e/process-designer.spec.ts`: quản trị tỉnh thêm bước vào "Đề nghị cấp vật tư", hồ sơ mới của xã Thanh
Đông đi qua bước mới rồi tới bước duyệt, sau đó trả về bản của gói).

## Chọn cách đăng nhập của một đơn vị

1. Trên menu bên, nhóm "Chung", bấm "Đăng nhập". Mỗi đơn vị của org là một thẻ: cách đăng nhập hiện tại ("OTP: mọi
   người" hay "OTP: chỉ người duyệt", "Passkey: cho phép" hay "Passkey: không"), số người duyệt, số đơn vị con. Đơn vị
   của chính mình có nhãn "Đơn vị của bạn". Đơn vị của org khác không có trên trang và không đổi được.
2. Bấm nút "Chọn <tên đơn vị>" trên thẻ, ví dụ "Chọn Xã Thanh Đông (Tỉnh Thanh Lam)"; nút đổi thành "Đang chọn".
   Chọn "OTP cho mọi người của đơn vị" hay "OTP chỉ cho người duyệt (mặc định)", và "Cho phép Passkey" hay "Không cho
   Passkey". Người duyệt luôn phải nhập OTP dù chọn gì.
3. Phần "Tư vấn" ghi "Nên chọn: …" và từng lý do, mỗi lý do kèm điều phải đổi lại. Ví dụ đơn vị có người duyệt, có đơn
   vị con, hay org đang bật gói giữ dữ liệu cần bảo vệ thì nên bắt OTP cho mọi người, đổi lại mỗi lần đăng nhập thêm
   một bước. Tư vấn tính theo luật cố định, không dùng mô hình ngôn ngữ; "Chọn theo tư vấn" điền sẵn lựa chọn đó.

   ![Trang "Đăng nhập" của `admin.tinh`: thẻ của từng đơn vị, lựa chọn OTP và Passkey của Xã Thanh Đông, phần "Tư vấn"](../assets/screens/trang-cach-dang-nhap.png)

4. Bấm "Áp dụng" (bị khóa khi lựa chọn trùng cách hiện tại; "Bỏ thay đổi" trả về cách hiện tại). Hộp "Đổi cách đăng
   nhập" ghi cách cũ, cách mới và điều sẽ xảy ra, ví dụ ai chưa cài OTP sẽ gặp trang cài OTP ở lần đăng nhập sau. Bấm
   "Áp dụng" trong hộp, hay "Hủy" để thôi. Cách mới có hiệu lực từ lần đăng nhập sau; phiên đang mở không bị cắt.
5. "Nhật ký đổi" dưới trang ghi mỗi lần đổi trên trang này: lúc nào, đơn vị nào, ai đổi, trước và sau.

Đổi đơn vị của chính mình có thể đổi cách chính mình đăng nhập. Chưa cài OTP mà bắt OTP, hay đang đăng nhập bằng
Passkey mà tắt Passkey, thì phải đánh dấu "Tôi đã đọc và hiểu cách đăng nhập của chính tôi sẽ đổi" mới áp dụng
được. Tài khoản không có mật khẩu thì không tắt được Passkey cho đơn vị của mình, vì lần sau sẽ không đăng nhập được;
nhờ người vận hành đặt mật khẩu trước.

Trang báo chưa cấu hình thì người vận hành chạy `make env` rồi `make seed` (tạo client Keycloak cho trang này).
Người vận hành vẫn đổi được bằng `make tenant-login`; lần đổi đó không có dòng trong nhật ký của trang.

Kiểm chứng: `make e2e` (`platform/web/e2e/login-policy.spec.ts`), `make smoke`.

## Đổi tên, logo, màu của bản cài

Thương hiệu áp cho cả bản cài, nên chỉ quản trị của đơn vị gốc chạy bản cài (`MORTISE_ORG_TENANT` trong `.env`, ví
dụ `tinh-mau` hay `dmt`) đổi được. Biến trống thì trang báo bản cài chưa khai org; người vận hành đặt biến rồi `make
up`. Quản trị đơn vị gốc khác trên cùng bản cài mở trang thì thấy lời báo "Thương hiệu do
đơn vị gốc khác quản lý" ([ADR 0108](../adr/0108-org-branding-page.md)).

1. Trên menu bên, nhóm "Chung", bấm "Thương hiệu". Dòng đầu trang cho biết đang dùng tệp `branding.json` của bản cài
   hay thương hiệu đã chỉnh trên trang, và ai sửa lần cuối.
2. Sửa "Tên đầy đủ" (tối đa 80 ký tự), "Tên ngắn" (24 ký tự, hiện trên màn hình hẹp), "Khẩu hiệu" (bỏ trống được).
3. "Chọn logo": ảnh PNG hay WebP, tối đa 512 KB, chọn từ máy của mình. Tệp được quét mã độc khi tải lên; SVG không
   nhận.
4. "Màu chính": một trong sáu bảng màu, hay "Màu tự chọn" rồi chọn một màu; nút dùng sắc đậm hơn màu đó. "Nền trang":
   xám nhạt, trắng hay nhạt theo màu chính.
5. Khung bên phải xem trước bìa trang chào và một thẻ. Ô dưới báo "Đạt độ tương phản AA" hay liệt kê lý do chưa đạt; khi
   chưa đạt, nút "Lưu" bị khóa.
6. Bấm "Lưu". Trang chào, giao diện và màu, logo, khẩu hiệu của trang đăng nhập đổi ở lần tải trang sau. Tên trên
   trang đăng nhập đổi khi người vận hành chạy `make seed` (máy chủ tự kéo bản mới chạy lệnh này mỗi lần dựng).

Giới thiệu, liên hệ, màu phụ, phông chữ của `branding.json` không sửa trên trang và giữ giá trị đang dùng. "Dùng lại tệp
branding.json" bỏ thương hiệu đã chỉnh; mỗi lần lưu hay bỏ có dòng trong nhật ký thay đổi. Biểu tượng tab của trang
đăng nhập và biểu tượng khi cài lên màn hình chính vẫn lấy tệp trong thư mục thương hiệu. `make preset-export` ghi
thương hiệu đã chỉnh vào thư mục thương hiệu của mẫu cài.

Kiểm chứng: `make e2e` (`platform/web/e2e/branding.spec.ts`), `make smoke`, `make web-check`
(`src/brandingAdmin.test.ts`, `src/BrandingParts.test.tsx`).

## Đổi phân cấp thẩm quyền của đơn vị con

Bảng phân cấp thẩm quyền nói bước nào của hồ sơ tới vai trò nào, riêng cho từng đơn vị
([ADR 0028](../adr/0028-step-authority-table.md)). Trang này dành cho quản trị (`tenant_admin`) của một đơn vị có đơn
vị con, đúng luật quyền của Hasura; ở bản cài demo là `admin.tinh`. Quản trị xã không thấy mục này.

1. Trên menu bên, nhóm "Chung", bấm "Phân cấp thẩm quyền". Ở ô "Đơn vị", chọn một đơn vị con, ví dụ "Xã Thanh Tây
   (Tỉnh Thanh Lam)".
2. Mỗi bước đọc bảng phân cấp là một khung, ví dụ "Quyết định của người có thẩm quyền". Mỗi dòng ghi áp cho hồ sơ nào
   ("Hồ sơ không vượt ngưỡng nào", hay hồ sơ vượt một ngưỡng), vai trò hiện tại và mặc định của gói; dòng khác mặc định
   có nhãn "Đã đổi".
3. Chọn vai trò mới ở ô "Vai trò hiện tại". Ô chỉ có các vai trò gói cho chọn ở dòng đó (`choices` trong tệp bảng phân
   cấp của gói); gói chưa khai thì ô bị khóa. Bấm "Lưu".
4. Hộp "Đổi phân cấp thẩm quyền" ghi vai trò cũ, vai trò mới và điều sẽ xảy ra: hồ sơ lập từ lúc lưu theo dòng mới;
   hồ sơ đã lập trước đó, kể cả hồ sơ chưa tới bước này, giữ vai trò đã chọn lúc lập hồ sơ. Hộp cũng nhắc bước này cần
   đăng nhập có OTP. Bấm "Lưu" trong hộp, hay "Hủy".
5. "Về mặc định" trả vai trò và ngưỡng của dòng về đúng giá trị gói khai, cũng qua hộp xác nhận.

Hệ thống từ chối vai trò ngoài danh sách gói cho chọn, kể cả khi gọi thẳng GraphQL. Mỗi lần lưu có một dòng trong nhật ký
thay đổi của CSDL (`core.audit_log`): ai sửa, dòng nào, trước và sau. Người nhận bước có vai trò khác `manager` vẫn phải
đăng nhập có OTP mới hoàn thành được bước, nên quản trị đơn vị của người đó bật ô "Bắt tài khoản này nhập OTP khi
đăng nhập" ở trang "Người dùng" (mục dưới).

Dòng có cột mặc định ghi "Chưa ghi (báo bộ phận kỹ thuật cài lại ứng dụng)" thì chưa có "Về mặc định": người vận hành chạy lại `make app-install
APP=<gói>`; vai trò, ngưỡng đã đổi giữ nguyên.

![Trang "Phân cấp thẩm quyền" của `admin.tinh` với Xã Thanh Tây đang chọn](../assets/screens/phan-cap-tham-quyen.png)

Kiểm chứng: `make e2e` (`platform/web/e2e/authorities.spec.ts`), `make smoke`, `make web-check`
(`src/authorities.test.ts`).

## Quản lý tài khoản của đơn vị

Mọi quản trị đơn vị (kể cả quản trị xã như `admin.a`) mở được trang này; mỗi người chỉ thấy và sửa tài khoản của đơn
vị mình, không sửa được tài khoản của chính mình ([ADR 0097](../adr/0097-unit-user-admin.md)).

1. Trên menu bên, nhóm "Chung", bấm "Người dùng". Bảng ghi tên đăng nhập, tên hiển thị, vai trò ("Cán bộ" ở bản cài
   chính quyền, "Nhân viên" ở bản cài công ty, "Người duyệt", "Quản trị đơn vị", "Xem số tổng hợp", "Bắt OTP riêng";
   tên theo `role_labels` của thương hiệu) và trạng thái ("Đang mở", "Đã khóa"). Ô "Tìm" tìm theo tên; "Vai trò",
   "Trạng thái" lọc bảng.
2. Tạo tài khoản: bấm "Tạo tài khoản", điền "Tên đăng nhập" (chữ thường không dấu, ví dụ `nguyen.an`), "Tên hiển
   thị", email nếu có, chọn vai trò, bấm "Tạo". Hộp "Mật khẩu tạm" hiện mật khẩu một lần: bấm "Chép", đưa cho người
   dùng bằng kênh an toàn, rồi "Đã chép, đóng". Lần đăng nhập đầu họ phải đặt mật khẩu mới.
3. Đổi vai trò: bấm "Vai trò" trên dòng, chọn vai trò, bấm "Lưu vai trò". Người duyệt luôn nhập OTP; với vai trò khác, bật ô "Bắt
   tài khoản này nhập OTP khi đăng nhập" để bắt riêng người đó. "Xem số tổng hợp"
   chỉ có ở đơn vị có đơn vị con. Vai trò mới có trong token từ lần đăng nhập sau của người đó.
4. Người nghỉ việc: bấm "Khóa" rồi xác nhận; họ không đăng nhập được nữa, phiên đang mở bị đóng, dữ liệu giữ nguyên.
   "Mở khóa" trả lại như cũ.
5. Người quên mật khẩu: bấm "Đặt mật khẩu tạm" rồi xác nhận; mật khẩu mới hiện một lần như lúc tạo.
6. "Nhật ký" dưới trang ghi 20 lần sửa gần nhất: lúc nào, ai sửa, việc gì, tài khoản nào.

Trang báo chưa cấu hình thì người vận hành chạy `make env`, `make up` rồi `make seed`. Tài khoản sửa trên trang quản
trị Keycloak chỉ vào danh sách sau khi người vận hành chạy `make users-sync`.

![Trang "Người dùng" của `admin.a`](../assets/screens/nguoi-dung.png)

Kiểm chứng: `make e2e` (`platform/web/e2e/users.spec.ts`), `make smoke`.

## Xem nhật ký thay đổi của đơn vị

Mọi quản trị đơn vị (kể cả quản trị xã) mở được trang này; mỗi người chỉ thấy dòng của đơn vị mình, quản trị tỉnh
không thấy dòng của xã ([ADR 0089](../adr/0089-audit-log-screen-and-verification.md)).

1. Trên menu bên, nhóm "Chung", bấm "Nhật ký thay đổi". Mỗi dòng là một lần thêm, sửa hay xóa: lúc nào, bảng nào, dòng
   nào, ai sửa (mã người dùng trong token, hay tên tài khoản CSDL với việc của máy chủ như `make seed`).
2. Lọc theo "Bảng", "Người sửa", "Từ ngày", "Đến ngày". Mã của chính mình có chữ "(bạn)".
3. Bấm "Xem trước, sau" để thấy các trường đã đổi: giá trị trước và giá trị sau. Thông báo, tệp, Ổ đĩa đơn vị và bảng phân cấp
   chỉ hiện ai sửa, lúc nào: các bảng này có dòng mà quản trị đơn vị không được đọc.
4. Bấm "Kiểm chuỗi băm". Trang báo "Nguyên vẹn, N dòng" (N là số dòng của đơn vị còn trong CSDL), hay dòng đầu tiên bị
   sửa lén. Chỗ hỏng ở dòng của đơn vị khác thì trang chỉ báo là có. Khi đó báo người vận hành chạy `make audit-verify`
   và đối chiếu với bản sao lưu.

Hồ sơ đã kết thúc của quy trình có niêm phong hiện khung "Niêm phong" trên màn hình hồ sơ (người lập mở): "Đã niêm
phong", lúc niêm phong, mã băm và nút "Kiểm lại". Nút dựng lại hồ sơ từ lịch sử quy trình và so với mã băm, như `make
seal-verify` cho riêng hồ sơ đó.

![Trang "Nhật ký thay đổi" của `admin.a` sau khi bấm "Kiểm chuỗi băm"](../assets/screens/nhat-ky-thay-doi.png)

Kiểm chứng: `make e2e` (`platform/web/e2e/audit.spec.ts`), `make smoke` (`core/postgres/tests/audit_reader.sql`, kiểm
lại niêm phong của hồ sơ `core-sealed`).

## Xem dữ liệu gốc đã lưu trữ của đơn vị

Quản trị đơn vị thấy thêm phần "Dữ liệu gốc đã lưu trữ" trên trang "Kho dữ liệu" (nhóm "Chung"): dòng đã chuyển sang
kho lạnh của đơn vị mình, chỉ đọc ([ADR 0095](../adr/0095-lakehouse-aggregates-and-cold-reader.md)). Quản trị tỉnh
không thấy dòng gốc của xã, chỉ thấy số tổng hợp của xã khi tài khoản có vai trò `rollup_reader`.

1. Chọn "Nguồn": "Số đo thiết bị", hay "Bản ghi đã đóng: <gói>/<bảng>" của gói khai `archive` trong `app.yaml`.
2. Mỗi trang 50 dòng, mới nhất trước: khóa, lúc đóng hay lúc đo, nội dung dòng như trong tệp, băm dòng và cột "Tính lại
   băm" ("Khớp" hay "Không khớp"). Bảng có dòng riêng của từng người chỉ hiện băm, không hiện nội dung.
3. Dưới bảng là các tệp của nguồn với SHA-256 ghi lúc lưu trữ. Bấm "Kiểm tệp" để đọc lại tệp như `make cold-verify`:
   "Khớp", hay lý do (tệp bị thay, có dòng bị sửa, thêm hay xóa). "Không khớp" thì báo người vận hành.

Bảng tổng hợp được dựng mỗi đêm sau lần chạy kho lạnh; người vận hành dựng lại ngay bằng `make lake-build`. Kho lạnh
chưa có gì (bản cài mới) thì trang báo chưa có dòng.

![Trang "Kho dữ liệu" của `admin.a`: số tổng hợp và phần "Dữ liệu gốc đã lưu trữ"](../assets/screens/du-lieu-luu-tru.png)

Kiểm chứng: `make test` (`tests/test_api.py` của cold-archive), `make e2e` (`platform/web/e2e/lake.spec.ts`).

## Giám sát trợ lý của đơn vị

Mọi quản trị đơn vị (kể cả quản trị xã) mở được trang này; mỗi người chỉ thấy lượt của đơn vị mình, quản trị tỉnh không
thấy lượt của xã ([ADR 0091](../adr/0091-assistant-monitoring-screen.md)). Trang không có câu hỏi hay câu trả lời:
bảng nguồn không lưu chúng.

1. Trên menu bên, nhóm "Chung", bấm "Giám sát trợ lý". Mặc định là bảy ngày gần nhất.
2. Bốn ô trên đầu là tổng số lượt, số lượt trả lời, từ chối và lỗi của khoảng đã chọn; bảng "Theo ngày" chia số đó
   theo từng ngày. Khoảng dài hơn 31 ngày thì ô số và bảng chỉ tính 31 ngày cuối, trang có ghi chú.
3. Lọc theo "Loại trợ lý" (hỏi văn bản, hỏi dữ liệu, soạn ứng dụng), "Kết quả", "Từ ngày", "Đến ngày". Bộ lọc kết quả
   chỉ áp cho danh sách; bảng theo ngày luôn chia đủ ba kết quả.
4. Mỗi dòng của "Các lượt" là một lượt: lúc nào, loại, kết quả, lý do (ví dụ "Không đủ căn cứ trong văn bản", "Câu
   truy vấn bị chặn", "Mô hình chưa sẵn sàng hay đang bận"), mô hình theo cấu hình, thời gian xử lý và mã người hỏi.
   Mã của chính mình có chữ "(bạn)".

Lỗi đầu vào (câu hỏi trống, quá dài, mục menu không có) không thành lượt. Nhiều lượt "Mô hình chưa sẵn sàng hay đang
bận" thì báo người vận hành kiểm tra `make ai-up` hay khóa API.

Khi bản cài bật hỏi dữ liệu theo ý định (`ASSISTANT_DATA_MODE=intents`), lời từ chối của bộ luật có lý do "Hỏi lại vì
chưa rõ phạm vi", "Ngoài phạm vi tài khoản" hay "Câu hỏi chưa hỗ trợ". Mã luật cụ thể (ví dụ `U1`: hỏi tên một đơn vị
mà tài khoản không đọc được) nằm trong phản hồi API và nhật ký câu hỏi của dịch vụ, không hiện trên trang này
([ADR 0084](../adr/0084-data-assistant-intents.md)).

![Trang "Giám sát trợ lý" của `admin.a`](../assets/screens/giam-sat-tro-ly.png)

Kiểm chứng: `make e2e` (`platform/web/e2e/assistant-runs.spec.ts`), `make test` (`tests/test_runs.py` của
assistant), `make web-check` (`src/assistantRuns.test.ts`).

## Văn bản của trợ lý

Mọi quản trị đơn vị (kể cả quản trị xã) mở được trang này; mỗi người chỉ thấy và chỉ sửa văn bản của đơn vị mình
([ADR 0118](../adr/0118-unit-assistant-documents.md)). Trang liệt kê mọi văn bản trợ lý dùng làm căn cứ cho đơn vị:
văn bản cài sẵn theo gói, văn bản mẫu và văn bản đơn vị tự tải lên.

1. Trên menu bên, nhóm "Chung", bấm "Văn bản của trợ lý".
2. Tải văn bản lên: ở ô "Tải văn bản lên", chọn tệp Word .docx (tối đa 10 MB), sửa "Tên văn bản" nếu cần (tên này hiện
   trong câu trích của trợ lý), bấm "Tải lên". Tệp .doc cũ hay PDF thì mở bằng Word, lưu thành .docx trước. Tệp có
   macro, đối tượng nhúng hay mật khẩu bị từ chối kèm lý do. Văn bản chia theo "Điều", "khoản" thì mỗi khoản là một
   đoạn; văn bản khác chia theo tiêu đề của Word.
3. Bấm tên một văn bản để xem. Văn bản đơn vị tải lên hiện nguyên bản Word ngay trên trang, nút "Tải bản gốc" tải tệp
   về máy. Văn bản của gói không có tệp Word, hộp xem có liên kết tới nguồn công bố.
4. Cột "Trạng thái": "Sẵn sàng" là mọi đoạn đã có véc-tơ, trợ lý tìm được theo nghĩa; "Chưa tính véc-tơ" là trợ lý mới
   tìm được theo từ khóa. Véc-tơ tự tính sau khi tải lên khi bản cài bật mô hình nhúng (`make ai-up`). Còn đoạn thiếu
   véc-tơ thì trang có nút "Tính lại chỉ mục tìm kiếm", chỉ tính phần còn thiếu.
5. Nút "Xóa" chỉ có ở văn bản đơn vị tải lên; bấm rồi xác nhận. Văn bản của gói gỡ cùng gói.

Bản cài trả lời bằng mô hình qua API bên ngoài (ví dụ Gemini) thì trang có lời nhắc: khi trả lời, các đoạn trích từ văn
bản được gửi tới nhà cung cấp đó, nên không tải lên văn bản mật hay có thông tin cá nhân cần bảo vệ. Mỗi lần tải lên và
xóa có dòng trong "Nhật ký thay đổi". Xóa văn bản không xóa bản gốc trong kho tệp của đơn vị.

Kiểm chứng: `make e2e` (`platform/web/e2e/unit-documents.spec.ts`), `make test` (`tests/test_unit_documents.py`,
`tests/test_unit_text.py` của assistant), `make smoke` (mục "Văn bản đơn vị"), `make web-check`
(`src/unitDocuments.test.tsx`).

## Tạo ứng dụng bằng trợ lý

Mọi quản trị đơn vị mở được mục "Tạo ứng dụng bằng trợ lý" (nhóm "Chung"). Gõ nhu cầu vào ô "Bạn muốn ứng dụng làm
gì?" rồi gửi; trợ lý soạn bản nháp `model.yaml`, mô hình dữ liệu của ứng dụng: các loại thông tin cần quản lý, ai được
xem và sửa, số liệu cần đếm ([ADR 0115](../adr/0115-package-drafts-write-data-model.md)). Trợ lý kiểm bản nháp như
`make model-gen` kiểm; còn lỗi thì trang nói bản nháp chưa cài được. Tệp hiện thành một thẻ; bấm thẻ để đọc ở khung bên
phải, bấm "Tải tệp mô hình dữ liệu" để tải về. Phần nhu cầu mà mô hình dữ liệu chưa diễn đạt được (bản đồ, quy trình
duyệt nhiều bước, cảnh báo thiết bị, mẫu báo cáo) hiện thành danh sách để bộ phận kỹ thuật bổ sung sau khi cài.

Tải lại trang không mất cuộc trò chuyện: "Xem lịch sử" mở khung bên phải với các cuộc trò chuyện bạn đã soạn trong vài
ngày gần đây (chỉ bạn xem được); bấm một cuộc để xem lại các tin và bản nháp, rồi gửi tiếp để sửa bản nháp. "Cuộc trò
chuyện mới" bắt đầu lại với màn hình trống.

Bản nháp không tự cài. Khi bản nháp qua bước kiểm, trang ghi mã gói và cách cài: bộ phận kỹ thuật lưu tệp vào
`apps/<mã gói>/model.yaml`, chạy `make model-gen APP=<mã gói>` rồi `make app-install APP=<mã gói>`. Cần mô hình đang
chạy hay khai API; chưa có thì trang báo cách bật.

![Trang "Tạo ứng dụng bằng trợ lý" của `admin.a`](../assets/screens/tao-ung-dung-bang-tro-ly.png)

Kiểm chứng: `make e2e` (`platform/web/e2e/package-draft.spec.ts`), `make test`.

## Giả lập thiết bị (bản demo)

Trên bản cài demo bật bộ giả lập, quản trị đơn vị thấy mục "Giả lập thiết bị" (nhóm "Chung"). Mỗi thiết bị giả lập của
đơn vị là một thẻ: số đo hiện tại, tình trạng ("Đang gửi bình thường", "Đang gửi giá trị ép", "Mất tín hiệu") và lần
gửi cuối. Trang tự đọc lại mỗi 5 giây.

1. Bấm một nút bấm nhanh, ví dụ "Độ ẩm 78%" trên thẻ `archive-01`: thiết bị gửi giá trị đó mỗi 5 giây qua MQTT như thiết
   bị thật. Giá trị khác thì gõ vào ô "... khác" rồi bấm "Gửi".
2. Luật ngưỡng của gói mở hồ sơ sau thời gian giữ của bản cài, ví dụ hồ sơ "Kiểm tra kho lưu trữ" trên bảng việc của
   người duyệt xã.
3. "Mất tín hiệu" làm thiết bị ngừng gửi; "Bình thường" bỏ giá trị ép và gửi lại số đo theo nhịp ngày đêm.

Chỉ thấy và điều khiển được thiết bị của đơn vị mình. Đây là công cụ demo: thiết bị trên trang là thiết bị giả, trạng
thái mất khi bộ giả lập khởi động lại ([ADR 0104](../adr/0104-simulator-demo-controls.md)).

Kiểm chứng: `make test` (`devices/simulator/tests/`), `make web-check` (`src/simulator.test.ts`,
`src/SimulatorPage.test.tsx`).

## Xuất, nhập cấu hình giao diện

Phần đã chỉnh của org (nhãn, cột, khối, ngưỡng; định nghĩa trường tùy chỉnh; gói bật, tắt) nằm trong một tệp YAML,
cùng dạng với ba khóa `overrides`, `custom_fields`, `apps` của mẫu cài
([ADR 0075](../adr/0075-preset-carries-org-ui-config.md)). Tệp không mang dữ liệu, giá trị của trường tùy chỉnh hay tài
khoản.

**Xuất:** trên trang "Ứng dụng", bấm "Xuất cấu hình". Trình duyệt tải về `cau-hinh-<mã đơn vị gốc>.yaml`, ví dụ
`cau-hinh-tinh-mau.yaml`. Phần chỉnh của gói không còn cài trên bản cài này không có trong tệp, và trang báo tên các gói
đó. Tệp mở đầu bằng dòng chú thích mà `make preset-export` viết, nên dán nguyên tệp vào cuối một `preset.yaml` là thành
phần cấu hình của mẫu cài.

**Nhập:**

1. Bấm "Nhập cấu hình", chọn tệp. Tệp xuất từ org khác (ví dụ khóa `dmt:` trong khi đang đăng nhập `tinh-mau`) vẫn
   nhận: hộp xem trước ghi "Tệp của dmt" và mọi dòng áp cho org đang đăng nhập. Tệp có phần của nhiều org thì chỉ lấy
   phần của org đang đăng nhập; không có phần đó thì phải giữ lại một org.
2. Tệp có dòng sai (giá trị sai loại, khóa lạ, trùng phần chỉnh hay mã trường) thì hộp liệt kê từng dòng: số dòng, vị
   trí như `overrides.dmt[2]`, lý do, nội dung. Không dòng nào được ghi cho tới khi sửa tệp và chọn lại.
3. Tệp đúng thì hộp liệt kê:
   - "Sẽ ghi": dòng chưa có trên bản cài này, theo thứ tự sẽ ghi;
   - "Đã có, giữ nguyên giá trị đang dùng": dòng đã có mà tệp ghi giá trị khác, kèm giá trị đang dùng;
   - "Bỏ qua vì ứng dụng chưa cài ở đây".
   Không có dòng nào để ghi thì hộp báo "Không có thay đổi" và nút "Áp dụng" bị khóa.
4. Bấm "Áp dụng". Mỗi dòng được ghi riêng, hệ thống kiểm như khi chỉnh trên trang. Hệ thống từ chối một dòng thì việc
   ghi dừng ở đó: hộp báo dòng đó, lý do từ chối và số dòng đã ghi trước nó; các dòng sau không được ghi. Dòng đã ghi giữ nguyên;
   sửa dòng sai rồi nhập lại, dòng đã ghi khi đó nằm trong "Đã có".

Nhập chỉ thêm, giống `make install` áp mẫu cài: không sửa dòng đã có, không xóa dòng có trên bản cài mà không có trong
tệp. Muốn lấy lại giá trị trong tệp cho một mục đã chỉnh khác đi, bấm "Về mặc định" trên mục đó rồi nhập lại. Trạng
thái gói đã bật hay tắt một lần trên bản cài cũng không đổi qua nhập; gạt công tắc trên thẻ của gói.

Tệp dán vào `presets/<mẫu>/preset.yaml` của repo phải đúng từng byte dạng `make preset-export` ghi, `make check-fast`
so. Nhãn dài hơn khoảng 100 ký tự thì bộ xuất của máy chủ xuống dòng, tệp của trang thì không; chuẩn hóa tệp mà không
cần lõi chạy:

```bash
uv run --no-project --with pyyaml==6.0.3 python scripts/preset-config.py rows presets/<mẫu>/preset.yaml <tenant> > /tmp/rows.json
uv run --no-project --with pyyaml==6.0.3 python scripts/preset-config.py export <tenant> presets/<mẫu> --rows /tmp/rows.json
```

Kiểm chứng: `make e2e` (`platform/web/e2e/config-transfer.spec.ts`: xuất rồi nhập lại cùng tệp thì "Không có thay đổi",
tệp có dòng sai thì dừng đúng dòng đó), `make web-check` (`src/configTransfer.test.ts`, `src/configTransferCheck.test.ts`).

## Việc chưa làm được trên giao diện

- Đổi giới thiệu, liên hệ, phông chữ, tên gọi vai trò (ví dụ "Nhân viên" thay cho "Thành viên", trường `role_labels`)
  của org: người vận hành sửa `branding.json` trong thư mục `MORTISE_BRANDING_DIR`
  (tên, logo, màu: trang "Thương hiệu" ở trên). Biểu tượng khi cài lên màn hình chính là `icon-192.png` và `icon-512.png` (PNG vuông) trong cùng thư mục; thiếu thì Chrome có thể
  không đề nghị cài ([ADR 0090](../adr/0090-installable-web-app.md)).
- Xóa tài khoản, xóa OTP hay Passkey của một người, gán vai trò ngoài người duyệt, quản trị đơn vị, đọc số tổng hợp:
  trang quản trị Keycloak, chỉ mở trong máy chủ.
- Thêm bảng mới, quy trình mới, đổi quyền dữ liệu, sửa quy trình ngoài phần "Thiết kế quy trình" sửa được: sửa tệp của
  gói (gồm migration SQL), rồi cài lại gói.
- Đổi cột nào là dữ liệu cá nhân hay vai trò nào thấy đủ số: sửa `personal_data` và quyền trong tệp của gói, rồi cài lại
  gói ([ADR 0094](../adr/0094-personal-data-masking.md)). Ở gói cơ sở vật chất xã, lãnh đạo và quản trị xã thấy đủ điện
  thoại liên hệ, cán bộ chỉ thấy dạng `09** *** 678`.
- Phân công cán bộ phụ trách hay người duyệt một cơ sở ở gói cơ sở vật chất xã: ghi bảng `facility_assignments` qua
  API (GraphQL, vai trò `tenant_admin`). Cơ sở mới thêm trên giao diện chưa có ai phụ trách, nên cán bộ chưa thấy nó
  ([ADR 0118](../adr/0118-facility-lifecycle.md)).
- Thêm, cập nhật văn bản cho trợ lý: người vận hành chạy lệnh trên máy chủ, mục dưới.

## Máy chủ (người vận hành)

- Chạy sau HTTPS bằng Caddy: [deploy/README.md, mục Chạy sau HTTPS](../../deploy/README.md#chạy-sau-https). Khóa mã
  hóa bản sao lưu: [vận hành bản cài, mục Sao lưu](../operations.md#sao-lưu-và-khôi-phục). Lý do:
  [ADR 0083](../adr/0083-https-proxy-and-encryption-at-rest.md).
- Trợ lý hỏi dữ liệu theo ý định: đặt `ASSISTANT_DATA_MODE=intents` trong `.env` rồi `make up`. Câu gõ tự do khi đó
  qua bộ luật trong mã: trả lời kèm dòng phạm vi, hỏi lại hay từ chối; cần mô hình. Mặc định vẫn là `graphql`
  ([ADR 0084](../adr/0084-data-assistant-intents.md), [docs/api.md](../api.md)).
- Trợ lý tìm đoạn theo nghĩa cùng từ khóa: đặt `ASSISTANT_RETRIEVAL=hybrid` trong `.env` rồi `make up`; mặc định vẫn tìm
  theo từ khóa ([vận hành bản cài](../operations.md#thành-phần-tùy-chọn), [ADR 0080](../adr/0080-semantic-retrieval-pgvector.md)).
- Bản cài thật không cần tài khoản demo của lõi (Tỉnh Thanh Lam, `make smoke` dùng). `make install PRESET=blank` tự
  đặt `MORTISE_DEMO_ACCOUNTS=off` (thêm `DEMO_ACCOUNTS=on` để giữ chúng khi kiểm thử); bản cài khác thì đặt
  `MORTISE_DEMO_ACCOUNTS=off` trong `.env` rồi `make seed`. Seed khóa các tài khoản đó và bỏ client kiểm thử `mortise-test`; `make smoke`, `make
  e2e` không chạy được nữa. Đặt lại `on` rồi `make seed` để mở lại ([ADR 0109](../adr/0109-first-run-setup.md)).
- Mã thiết lập mới cho `/setup` của bản cài trắng: `make setup-code` (mã cũ hết dùng được). Bản cài đã thiết lập xong
  thì lệnh chỉ báo trang đã khóa.
- Trang "Giả lập thiết bị" cho bản demo: đặt `SIMULATOR_CONTROL=on` và `IOT_HOLD_SECONDS_MAX=30` trong `.env`, chạy
  `make up` rồi `make seed` (cấp tài khoản MQTT cho thiết bị mới). Tắt bằng `SIMULATOR_CONTROL=off` rồi `make up`.
  `IOT_HOLD_SECONDS_MAX` rút thời gian giữ của mọi luật thiết bị về tối đa 30 giây; để trống trên bản cài thật
  ([ADR 0104](../adr/0104-simulator-demo-controls.md)).

## Văn bản cho trợ lý (người vận hành)

Trợ lý chỉ trả lời từ văn bản đã nạp, không tra internet. Văn bản mới lấy từ máy chủ chính thức
(`datafiles.chinhphu.vn`, `congbao.chinhphu.vn`, `vanban.chinhphu.vn`, `vbpl.vn`):

- `make knowledge-find QUERY="<tên hay số hiệu>"` in các địa chỉ chính thức tìm được và lệnh tải cho từng địa chỉ
  (cần `GEMINI_API_KEY` trong `.env`; chỉ câu tìm rời máy chủ). `knowledge-find` và `knowledge-check` chưa chạy
  được với API thật lần nào (ADR 0082).
- `make knowledge-fetch APP=<gói> URL=<địa chỉ> ID=<mã>` ghi bản nháp `apps/<gói>/knowledge/<mã>.draft.yaml`. Bản
  nháp không được nạp; soát từng đoạn với bản gốc (bản quét là chữ OCR, hay sai dấu), rồi đổi tên thành `<mã>.yaml` và
  thêm vào mục `knowledge` của `app.yaml`.

Khi văn bản bị sửa đổi:

1. `make knowledge-check APP=<gói>` liệt kê văn bản sửa đổi, thay thế, bãi bỏ mà kho chưa có.
2. Tải văn bản đó bằng `make knowledge-fetch`, soát, đổi tên.
3. Ở văn bản cũ, khai `superseded_by` cho các đoạn đã bị sửa hay bãi bỏ.
4. `make app-install APP=<gói>` nạp lại; đoạn đã bị thay không còn được trích.

Lý do và giới hạn: [ADR 0082](../adr/0082-legal-documents-from-official-sources.md).
