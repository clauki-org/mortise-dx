<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Hướng dẫn cho người dùng

Hướng dẫn cho cán bộ, nhân viên và người duyệt của một đơn vị. Tên mục trên menu lấy từ gói mà org đã bật, nên mỗi
org có menu khác nhau; ví dụ dưới đây dùng bản cài demo chính quyền (tài khoản `user.a`, `manager.a` của xã Thanh Đông).

## Trang chào và đăng nhập

Chưa đăng nhập thì địa chỉ của bản cài mở trang chào: tên và khẩu hiệu của org, nút "Đăng nhập", ba điểm nổi bật,
mục "Ứng dụng đang mở" liệt kê ứng dụng của bản cài, và mục "Liên hệ" ở chân trang khi org khai. Trang chào chỉ đọc
thương hiệu và danh sách ứng dụng công khai, không có dữ liệu của đơn vị.

![Trang chào của bản cài demo: tên org, nút "Đăng nhập" và ba điểm nổi bật](../assets/screens/trang-chao.png)

1. Trên trang chào, bấm "Đăng nhập".
2. Trang đăng nhập mang tên và màu của org. Điền "Tên đăng nhập hoặc email", "Mật khẩu", bấm "Đăng nhập".
3. Người duyệt (vai trò `manager`) và mọi người ở đơn vị bắt buộc OTP được hỏi thêm mã OTP từ ứng dụng OTP trên
   điện thoại. Ở bản cài demo, `make otp` trên máy chủ in mã hiện tại.
4. Đơn vị cho phép Passkey thì thanh trên có nút "Thêm Passkey" (màn hình hẹp: cuối thanh menu). Lần sau, trên trang
   đăng nhập bấm "Đăng nhập bằng cách khác", chọn "Passkey". Ai phải nhập OTP vẫn nhập OTP sau Passkey.

![Trang đăng nhập: ô "Tên đăng nhập hoặc email", "Mật khẩu", nút "Đăng nhập" và "Đăng nhập bằng cách khác"](../assets/screens/trang-dang-nhap.png)

Thanh trên luôn ghi đơn vị và tên người đăng nhập, có chuông thông báo và nút "Đăng xuất". Trên điện thoại, bấm nút
menu ở góc trái để mở menu.

## Cài lên màn hình chính điện thoại

Giao diện cài được như một ứng dụng: biểu tượng và tên của org trên màn hình chính, mở toàn màn hình thẳng vào "Việc
của tôi". Chỉ cài được khi bản cài mở bằng địa chỉ `https://` (hay `localhost` trên chính máy chủ); địa chỉ `http://`
khác vẫn dùng được như trang web.

- Android: mở địa chỉ của bản cài bằng Chrome, mở menu của Chrome, chọn mục cài ứng dụng hay thêm vào màn hình chính.
- iOS: mở bằng Safari, bấm nút Chia sẻ, chọn mục thêm vào màn hình chính.

Ứng dụng vẫn cần mạng: mất mạng thì hiện trang "Không có kết nối mạng" với nút "Thử lại", dữ liệu không lưu trên máy.

![Trang chủ của `user.a` trên màn hình điện thoại](../assets/screens/dien-thoai-trang-chu.png)

![Menu mở bằng nút ở góc trái trên màn hình điện thoại](../assets/screens/dien-thoai-menu.png)

## Trang chủ

Sau khi đăng nhập là "Trang chủ": một ô cho mỗi gói với lối tắt tới các trang của gói, bên dưới là "Việc đang chờ
bạn".

![Trang chủ của `user.a`: một ô cho mỗi gói và "Việc đang chờ bạn"](../assets/screens/trang-chu.png)

## Menu và ô chuyển ứng dụng

Mỗi gói là một ứng dụng. Đầu menu bên là ô "Chọn ứng dụng" ghi tên ứng dụng đang mở; bấm vào để thấy danh sách
ứng dụng đang bật, bấm một ứng dụng để mở trang đầu của nó. Kéo mép phải của menu bên để làm menu rộng hay hẹp hơn;
bấm đúp vào mép đó để về bề rộng mặc định.

Dưới ô là các mục của ứng dụng đang mở, xếp liền một danh sách: trang tổng quan, danh mục, theo dõi hồ sơ, bảng điều
hành, báo cáo, bản đồ, trợ lý. Dưới cùng, sau một đường kẻ, là nhóm "Chung" ("Trang chủ", "Việc của tôi", "Số đo thiết
bị", "Kho dữ liệu"; quản trị có thêm các trang quản trị, xem [hướng dẫn quản trị org](quan-tri-org.md)). "Trang
chủ", "Việc của tôi" và "Số đo thiết bị" giữ menu của ứng dụng mở gần nhất; chưa mở ứng dụng nào thì menu ghi "Chọn một ứng dụng ở ô
trên để thấy menu của nó."

![Ô "Chọn ứng dụng" đang mở trên "Bảng điều hành"](../assets/screens/chon-ung-dung.png)

## Việc của tôi

"Việc của tôi" liệt kê việc đang chờ bạn hay vai trò của bạn xử lý, việc gần hạn nhất đứng đầu. Lọc theo hạn bằng
"Tất cả", "Quá hạn", "Còn hạn", "Không đặt hạn".

Bấm một việc để mở màn hình xử lý: thông tin hồ sơ (người gửi, lúc nhận, hạn), biểu mẫu của bước và các nút do gói
khai, ví dụ "Duyệt", "Trả lại" kèm ô "Ý kiến". Người lập hồ sơ không tự duyệt được hồ sơ của mình;
người duyệt phải đăng nhập có OTP.

Bước gắn với một bản ghi của ứng dụng có liên kết mở bản ghi đó. Ở một số bước, chi tiết bản ghi hiện ngay dưới
thông tin hồ sơ, ví dụ phiếu công tác cùng số đo mới nhất của thiết bị tại nơi làm việc ở bước cho phép, hay văn bản
đến cùng bản quét ở bước bút phê; "Mở trang đầy đủ" mở trang của bản ghi.

Phần "Người làm" cho biết ai đang giữ việc. Người có vai trò của bước bấm "Nhận việc" để giữ việc cho mình, hay chọn
một người trong đơn vị ở ô "Chuyển việc này cho" rồi bấm "Chuyển"; việc khi đó chỉ hiện ở "Việc của tôi" của người
được chọn. "Trả về nhóm" đưa việc lại cho mọi người có vai trò của bước. Người gửi hồ sơ không chọn được người duyệt
hồ sơ của mình.

![Việc của tôi của `manager.a`: việc đang chờ, bộ lọc theo hạn](../assets/screens/viec-cua-toi.png)

![Màn hình xử lý một việc: thông tin hồ sơ, ô "Ý kiến" và các nút của bước](../assets/screens/xu-ly-viec.png)

## Thiết bị

"Số đo thiết bị" liệt kê số đo mới nhất mà từng thiết bị của đơn vị gửi về, mỗi số đo một dòng kèm lúc đo. Trang tự tải lại
mỗi 30 giây; bấm "Tải lại" để xem ngay. Chỉ có thiết bị của đơn vị bạn. Đơn vị chưa có thiết bị nào thì trang báo
chưa có thiết bị nào trong hệ thống.

Phòng có cảm biến thì trang chi tiết của phòng có khối "Số đo cảm biến" với số đo mới nhất của cảm biến đó. Gắn cảm
biến cho phòng: cán bộ phụ trách cơ sở bấm "Sửa" trên trang phòng và điền "Mã cảm biến" (ví dụ `room-101`, do bộ phận
kỹ thuật cấp khi lắp); để trống ô đó thì khối mất.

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

Bạn chỉ thấy dữ liệu của đơn vị mình; cán bộ chỉ thấy cơ sở được phân công, lãnh đạo và quản trị xã thấy mọi cơ sở
của xã. Quản trị xã thêm cơ sở bằng nút "Thêm cơ sở" trên đầu danh sách và sửa mọi cơ sở của xã; cán bộ phụ trách
sửa cơ sở của mình. Cơ sở không còn dùng thì quản trị xã chọn tình trạng "Đã thanh lý" ở nút "Sửa", không xóa: cơ sở
rời bản đồ trụ sở và các số của xã, vẫn tìm được trong danh mục (lọc theo "Tình trạng") cùng tòa, phòng, giấy tờ. Cơ
sở đang có tin công khai còn hạn nhận đăng ký thì chưa thanh lý được. Cột chứa dữ liệu cá nhân, ví dụ điện thoại liên hệ của cơ sở, hiện dạng đã che như `09** *** 678` với vai trò
không được đọc bản gốc; bản che có cả trên chi tiết và tệp xuất.

![Danh mục "Cơ sở nhà, đất" của `user.a`](../assets/screens/danh-muc.png)

![Chi tiết cơ sở `TS-A1`: các ô, tòa nhà, phòng, giấy tờ và các nút của gói](../assets/screens/chi-tiet-co-so.png)

![Danh mục trên màn hình điện thoại](../assets/screens/dien-thoai-danh-muc.png)

## Tìm kiếm chung

Ô "Tìm trong mọi ứng dụng" trên thanh trên cùng tìm trong mọi danh mục mà gói mở cho tìm chung, ví dụ "Cơ sở nhà, đất"
và "Bảng tin". Trên điện thoại, bấm nút kính lúp để mở trang tìm.

- Gõ vài từ rồi nhấn Enter. Không cần gõ dấu: "truong mam non" tìm được "Trường mầm non". Mỗi từ khớp phần đầu một từ,
  nên "mam" cũng khớp "mầm". Vì không xét dấu, "dong" khớp cả "đồng" lẫn "dòng".
- Kết quả nhóm theo danh mục, mỗi nhóm tối đa 10 dòng; bấm một dòng để mở chi tiết. Nhiều dòng quá thì gõ thêm từ.
- Bạn chỉ thấy dòng mình được xem ở danh mục đó: dữ liệu của đơn vị mình, và với cán bộ, cơ sở được phân công.
- Nhóm "Hồ sơ" gồm hồ sơ bạn đã lập, khớp theo tên hồ sơ và các dòng thông tin hiện trên trang theo dõi; bấm để mở hồ
  sơ. Hồ sơ của người khác, kể cả hồ sơ bạn đang xử lý trên bảng việc, không có ở đây.
- Nhóm "Văn bản" gồm tệp khớp theo tên hay theo chữ nhận dạng (OCR) của ảnh, PDF scan, khi đơn vị bật nhận dạng chữ.
  Tệp chỉ hiện khi bạn mở được dòng có tệp đó (ví dụ tài liệu trong thư mục bạn thấy); bấm để mở dòng đó, rồi tải tệp
  hay bấm "Xem chữ". Đoạn trích lấy từ chữ máy nhận dạng nên có thể sai so với bản gốc; đối chiếu với tệp.

![Kết quả tìm "tru so": các dòng khớp, nhóm theo danh mục](../assets/screens/tim-kiem.png)

## Bảng điều hành

Bấm một số trên khối (ví dụ trong "Phân công cơ sở" hay "Dữ liệu cơ sở còn thiếu") để mở danh mục với đúng các dòng tạo
nên số đó.

![Bảng điều hành của xã Thanh Đông: diện tích được phép, đang dùng, phần vượt](../assets/screens/bang-dieu-hanh.png)

Khối chỉ hiện số liệu. Biểu đồ có "Xem bảng số liệu" để đọc từng số bằng bảng. Muốn biết một số được tính thế nào,
hỏi "Trợ lý" của ứng dụng: câu trả lời có mục "Chi tiết" ghi nguồn đã dùng.

## Báo cáo theo mẫu

Mục "Báo cáo rà soát diện tích" của gói cơ sở vật chất xã lập văn bản báo cáo diện tích nhà làm việc của xã bạn. Số
lấy theo quyền của bạn ngay lúc mở trang: diện tích được phép, đang dùng, phần vượt và phần dôi dư của cả xã, cùng
bảng các cơ sở đang dùng mà bạn được xem.

1. Gõ số văn bản (in thành "Số: 12/BC-UBND"), sửa nơi và ngày ban hành nếu cần. Để trống số hay nơi ban hành thì văn
   bản in chỗ trống để điền tay.
2. Đọc lại bản xem trước ngay dưới các ô.
3. Bấm "Tải PDF". Tệp PDF khổ A4 có đúng chữ và số như bản xem trước.

Nếu tài khoản không đọc được một số liệu (chưa có quyền, chưa có dữ liệu), trang báo nguồn nào bị thiếu, không có bản
xem trước và không có nút tải: văn bản không bao giờ in ra với số trống. Chưa xuất được tệp Word.

## Bản đồ

Trang bản đồ của một ứng dụng vẽ mỗi bản ghi có tọa độ thành một chấm màu; chú giải dưới bản đồ nói màu nghĩa là gì,
danh sách điểm của từng lớp nằm ngay dưới. Bấm một chấm để chọn nó: dòng của nó được tô trong danh sách. Kéo để di
chuyển, dùng nút "Phóng to", "Thu nhỏ" để đổi mức phóng.

Lớp có số liệu chiều cao, ví dụ số tầng của tòa cao nhất ở "Bản đồ trụ sở", có thêm nút "2D", "3D" ở đầu trang. Chọn
"3D" thì bản đồ nghiêng và mỗi điểm có số liệu thành một khối cùng màu, càng cao số càng lớn; điểm chưa có số liệu vẫn
là chấm phẳng. Khối không phải hình công trình thật: chú giải ghi mỗi đơn vị cao bao nhiêu mét trên bản đồ. Kéo chuột
phải, hay giữ Ctrl rồi kéo, để xoay và nghiêng; chọn "2D" để về bản đồ phẳng hướng bắc.

## Kho dữ liệu

Trang "Kho dữ liệu" (nhóm "Chung" trên menu) hiện số tổng hợp theo ngày, theo tháng của đơn vị, kể cả tháng đã chuyển
sang kho lạnh: số đo thiết bị (số lần đo, nhỏ nhất, trung bình, lớn nhất mỗi ngày) và số bản ghi đã đóng mỗi tháng.
Chọn bảng và khoảng ngày; trang vẽ biểu đồ cột và bảng số. Tài khoản đọc tổng hợp của đơn vị con (ví dụ `leader.tinh`)
chọn thêm "Phạm vi: Các đơn vị con" để thấy số của từng xã cạnh nhau. Số được dựng mỗi đêm, nên số của hôm nay có từ
ngày mai ([ADR 0095](../adr/0095-lakehouse-aggregates-and-cold-reader.md)).

![Trang "Kho dữ liệu" của `admin.a`: số đo theo ngày; phần dòng đã lưu trữ kèm băm chỉ quản trị đơn vị thấy](../assets/screens/kho-du-lieu.png)

## Biểu mẫu

Biểu mẫu tạo mới không nằm trên menu: mở bằng nút ở đầu danh sách hay trang theo dõi liên quan. Ví dụ ở ứng dụng
"Kho", nút "Lập đề nghị" trên "Đề nghị đã lập" mở biểu mẫu "Lập đề nghị cấp vật tư"; nút "Lập phiếu nhập" nằm trên
"Phiếu nhập". Nút chỉ hiện với người được dùng biểu mẫu đó. Điền các ô, bấm nút gửi ở cuối. Bấm hai lần hay mất mạng
giữa chừng rồi gửi lại cùng nội dung vẫn chỉ tạo một hồ sơ. Biểu mẫu khởi tạo quy trình thì hồ sơ tới bảng việc của
người duyệt.

## Theo dõi hồ sơ đã lập

Mục "… đã lập" trong nhóm "Theo dõi", ví dụ "Hồ sơ rà soát đã lập" hay "Đề nghị đã lập", liệt kê hồ sơ bạn đã lập. Lọc
bằng "Đang xử lý", "Đã kết thúc", "Tất cả". Mở một hồ sơ để thấy bước đang chờ, vai trò hay đơn vị đang xử lý, các
bước đã qua và kết quả. Ý kiến, quyết định và danh tính người xử lý không hiện ở đây; chỉ người lập mở được trang này.

![Danh sách "Hồ sơ rà soát đã lập" của `user.a`](../assets/screens/theo-doi-ho-so.png)

## Khi màn hình báo lỗi

Câu đầu của thông báo nói chuyện gì xảy ra và nên làm gì: tải lại trang, sửa ô đã nhập, hay báo một trong hai nơi:

- "Quản trị đơn vị": việc làm được trên giao diện, ví dụ cấp quyền hay vai trò, thêm email cho tài khoản, thêm mục
  vào danh sách để chọn.
- "Bộ phận kỹ thuật": việc trên máy chủ hay trong cấu hình của ứng dụng, ví dụ máy chủ gặp sự cố, màn hình chưa
  dùng được vì cấu hình có lỗi.

Khi báo, gửi kèm nội dung ở "Chi tiết kỹ thuật" (bấm để mở) hay phần "Chi tiết" cuối thông báo.

## Thông báo

Chuông trên thanh trên hiện số thông báo chưa đọc, không cần tải lại trang. Thông báo tới khi có việc mới cho vai trò
của bạn, việc sắp quá hạn, hay hồ sơ bạn lập sang bước mới hoặc kết thúc. Bấm chuông để xem danh sách; bấm một dòng
để mở đúng việc hay hồ sơ, dòng đó thành đã đọc. "Đánh dấu đã đọc hết" xóa số trên chuông.

![Danh sách thông báo mở từ chuông của `manager.a`](../assets/screens/thong-bao.png)

Để nhận thông báo cả khi không mở ứng dụng, bấm "Cài đặt thông báo" ở cuối danh sách của chuông hay trên thanh trên:

- "Nhận email": bật sẵn khi tài khoản có email đã xác minh. Thư chỉ có tên việc và liên kết mở ứng dụng; nội dung hồ
  sơ chỉ xem trong ứng dụng. Công tắc khóa khi bản cài chưa cấu hình máy chủ thư hay tài khoản chưa có email.
- "Thông báo đẩy trên trình duyệt này": tắt sẵn. Bật thì trình duyệt hỏi quyền hiện thông báo; cho phép thì thông báo
  hiện trên máy cả khi đã đóng trang. Mỗi trình duyệt, mỗi máy bật riêng. Trình duyệt chỉ cho bật khi trang mở qua
  HTTPS (hay `localhost` trên máy cài thử). Bấm thông báo mở đúng việc hay hồ sơ.

![Trang "Cài đặt thông báo": "Nhận email" và "Thông báo đẩy trên trình duyệt này"](../assets/screens/cai-dat-thong-bao.png)

## Trợ lý

- **Một ô hỏi cho cả văn bản và số liệu:** mục "Trợ lý" (nếu gói của đơn vị có) nhận mọi câu hỏi. Câu trả lời
  nằm trong khung "Trợ lý" bên trái; mục "Chi tiết" (đóng sẵn) trong khung đó ghi trợ lý đã hỏi trong văn bản, dữ liệu
  hay cả hai, và vì sao (máy chủ chưa bật chọn đường theo ý định thì trợ lý hỏi văn bản trước). Bấm "Hỏi trong văn
  bản" hay "Hỏi trong dữ liệu" để hỏi lại đúng câu đó ở đường kia. Không đường nào tìm thấy căn cứ thì trợ lý chỉ nói
  "Trợ lý không tìm thấy căn cứ để trả lời câu này."; lý do của từng đường ở "Chi tiết".
- **Đọc câu trả lời chung:** "Chi tiết" còn ghi mô hình đã chạy và ở đâu, các luật đã quyết định, nguồn, tập dòng và
  câu truy vấn đã chạy. Phần "Văn bản" đứng cạnh số liệu có dòng "Đây là quy định chung, không phải số liệu của đơn vị bạn." Dòng
  phạm vi của phần "Số liệu" như ở mục câu gõ tự do bên dưới.
- **Hỏi văn bản:** gõ câu vào ô hỏi ở đáy màn hình rồi bấm "Hỏi" hay nhấn Enter (Shift+Enter để xuống dòng), hay bấm
  một câu mẫu (câu mẫu chỉ hiện khi chưa hỏi câu nào). Các câu đã hỏi và câu trả lời nối tiếp nhau như một cuộc trò
  chuyện, câu mới ở dưới cùng. Trợ lý trả lời bằng câu trích nguyên văn kèm căn cứ; không đủ căn cứ thì nói không
  tìm thấy căn cứ (mục "Hỏi văn bản" hiện "Trợ lý không trả lời" kèm lý do). Trả lời cần mô hình đang chạy trên máy chủ
  và có thể mất hàng chục giây.
- **Hỏi tiếp:** câu sau được hiểu theo các câu bạn đã hỏi trước đó trong cùng cuộc hội thoại, ví dụ hỏi "Đặt phòng
  họp trước tối đa bao lâu?" rồi "còn hủy thì sao?". Trợ lý hiện "Hiểu là: ..." để bạn thấy câu nó đã hỏi thay; câu
  đó vẫn chỉ được trả lời trong phạm vi bạn được xem. "Cuộc hội thoại mới" bắt đầu lại từ đầu với màn hình trống. Rời trang rồi quay lại thì
  cuộc đang hỏi vẫn còn. "Xem lịch sử" liệt kê các cuộc bạn đã hỏi trong vài ngày gần đây; "Mở lại" quay về cuộc đó và
  hỏi tiếp được. Câu trả lời chỉ giữ trên thẻ trình duyệt đang mở tới khi đóng thẻ hay đăng xuất; mở lại cuộc từ thẻ
  khác thì chỉ còn các câu đã hỏi. "Xóa lịch sử" xóa phần trợ lý nhớ và câu trả lời đã giữ, còn nhật ký câu hỏi mà đơn
  vị giữ thì không đổi.
- **Hỏi dữ liệu:** bấm một câu mẫu để xem bảng kết quả; "Xem câu truy vấn" (ở mục "Trợ lý" là "Chi tiết") hiện
  đúng câu đã chạy. Trợ lý chỉ đọc
  được dữ liệu bạn được xem. Câu mẫu không cần mô hình.
- **Hỏi dữ liệu bằng câu gõ tự do:** cần mô hình. Khi bản cài bật hỏi theo ý định (`ASSISTANT_DATA_MODE=intents`,
  [ADR 0084](../adr/0084-data-assistant-intents.md)), câu trả lời mở đầu bằng dòng "Phạm vi: …" nói số đó tính trên
  phần nào, ví dụ chỉ các cơ sở giao cho bạn hay cả xã. Hỏi dữ liệu ngoài quyền của tài khoản, ví dụ cán bộ xã Thanh
  Đông hỏi "Xã Thanh Tây có bao nhiêu cơ sở?", thì trợ lý hiện "Trợ lý không trả lời phần dữ liệu" với lời "Câu hỏi
  cần dữ liệu ngoài phạm vi tài khoản của bạn được xem. Không có dữ liệu nào được trả.", dù dữ liệu đó có hay không.
  Trợ lý chưa chắc bạn hỏi phạm vi nào thì hiện các nút lựa chọn, bấm một nút là hỏi lại, kèm câu ví dụ nêu rõ phạm vi để
  gõ lại; câu chưa hỗ trợ thì báo "Trợ lý chưa trả lời được loại câu hỏi
  này."
- **Hỏi về bản scan:** khi máy chủ bật nhận dạng chữ, ảnh chụp và PDF scan đính kèm có nhãn "Đã nhận dạng chữ" sau ít
  giây (đang làm thì "Đang nhận dạng chữ", không đọc được thì "Chưa nhận dạng được chữ" kèm lý do). Bấm "Xem chữ" để
  đọc chữ từng trang và hỏi trợ lý về riêng tệp đó; câu trích có ghi "chữ nhận dạng từ ảnh, có thể sai so với bản
  gốc", nên đối chiếu với tệp trước khi dùng.

![Trang của mục "Trợ lý" sau khi bấm câu mẫu "Xã mình vượt bao nhiêu m²?"](../assets/screens/hoi-du-lieu.png)

## Giao việc

Ứng dụng "Giao việc" là bảng việc giao trong đơn vị, ngoài quy trình; khác "Việc của tôi" (bước của hồ sơ chờ bạn
duyệt hay xử lý).

1. Lãnh đạo (vai trò `manager`) mở "Giao việc", bấm "Thêm việc", điền "Việc cần làm", "Ưu tiên", "Hạn", "Mô tả",
   "Liên quan tới", bấm "Thêm việc". Việc mới nằm ở cột "Cần làm".
2. Cán bộ nhận việc bằng cách chuyển thẻ sang "Đang làm" (kéo thả hay nút "Chuyển sang"); người nhận thành chính
   mình. Làm xong thì chuyển sang "Chờ xác nhận". Việc người khác đã nhận thì không chuyển được.
3. Lãnh đạo mở việc, bấm "Sửa", đặt "Trạng thái" là "Xong" rồi bấm "Lưu". Chỉ lãnh đạo đặt được "Xong" hay "Đã hủy".

"Việc tôi đã nhận" liệt kê việc bạn đã nhận. "Bảng điều hành giao việc" có số "Chưa ai nhận", "Chờ xác nhận", "Quá
hạn"; bấm số để mở đúng các việc đó. Gói chưa giao được cho một người cụ thể và chưa báo khi có việc mới.

![Bảng "Giao việc" dạng Kanban](../assets/screens/giao-viec.png)

## Bảng tin nội bộ

Ứng dụng "Bảng tin nội bộ" chứa thông báo, lịch công tác và sổ tay của đơn vị.

1. Lãnh đạo mở "Bảng tin", bấm "Đăng tin", điền "Tiêu đề", "Loại tin" ("Thông báo", "Lịch công tác", "Sổ tay"),
   "Nội dung", và tùy chọn "Ngày diễn ra", "Hết hạn". Đánh dấu "Mỗi người phải xác nhận đã đọc" nếu ai cũng phải
   đọc. Bấm "Đăng tin".
2. Mọi người mở "Tin cần đọc": danh sách tin phải đọc mà mình chưa xác nhận. Mở tin, đọc nội dung, bấm "Xác nhận đã
   đọc", đánh dấu "Tôi đã đọc và nắm nội dung tin này" rồi bấm "Xác nhận". Tin rời danh sách của bạn; mỗi người xác
   nhận một tin một lần.
3. Ở "Bảng tin", chọn kiểu "Lịch" để xem tin theo ngày diễn ra. Lãnh đạo sửa tin bằng nút "Sửa tin".

Chi tiết tin có bảng "Đã xác nhận" (ai, lúc nào) và bảng "Chưa xác nhận": tên người trong đơn vị chưa xác nhận, đọc từ
danh bạ người dùng do quản trị đơn vị giữ trên trang "Người dùng".

![Danh mục "Bảng tin"](../assets/screens/bang-tin.png)

## Ổ đĩa đơn vị

Ứng dụng "Ổ đĩa đơn vị" giữ tài liệu của đơn vị theo thư mục, mỗi tài liệu giữ mọi bản tệp đã tải lên. Thư mục có
ba loại: "Dùng chung, lãnh đạo nộp", "Mở, mọi người nộp" và "Của tôi" (chỉ người tạo thấy, kể cả lãnh đạo cũng không
thấy).

1. Tạo thư mục riêng: mở "Ổ đĩa đơn vị", bấm "Tạo thư mục của tôi", điền "Mã thư mục", "Tên thư mục", bấm "Tạo".
   Quản trị đơn vị có thêm nút "Tạo thư mục dùng chung".
2. Thêm tài liệu: mở một thư mục mở hay thư mục của mình, bấm "Thêm tài liệu", điền "Tên tài liệu", "Số văn bản",
   "Ngày ban hành", bấm "Thêm". Tài liệu cán bộ nộp là bản nháp.
3. Tải tệp: mở tài liệu, ở "Các bản của tài liệu" chọn tệp, ghi "Ghi chú" nếu cần, bấm "Tải lên bản mới". Bản cũ vẫn
   còn; bấm tên tệp để tải về.
4. Lãnh đạo nộp tài liệu vào mọi thư mục bằng nút "Nộp tài liệu" (biểu mẫu "Nộp tài liệu vào thư mục"), và mở "Sổ
   tài liệu" để xem mọi tài liệu, bấm "Sửa, đổi trạng thái" để đặt "Bản nháp", "Đang hiệu lực" hay "Đã thay thế".
   Mỗi số văn bản chỉ một bản đang hiệu lực: chuyển bản cũ sang "Đã thay thế" trước.

Chưa có: thư mục nhiều cấp, đổi tên, xem trước, liên kết chia sẻ.

![Danh mục "Ổ đĩa đơn vị": các thư mục `user.a` thấy](../assets/screens/o-dia.png)
