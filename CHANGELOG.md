<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Changelog

Định dạng theo [Keep a Changelog](https://keepachangelog.com/vi/1.1.0/), đánh số
phiên bản theo [Semantic Versioning](https://semver.org/lang/vi/).

## [Unreleased]

### Added

- Tài khoản demo: `MORTISE_DEMO_OPEN=on` mở sẵn danh sách tài khoản demo trên trang đăng nhập của bản cài công khai,
  không cần mã PIN; mặc định tắt (ADR 0113).

## [1.3.0] - 2026-12-06

### Added

- Cơ sở vật chất xã: quản trị xã thêm cơ sở bằng nút "Thêm cơ sở" và sửa mọi cơ sở của xã. Cơ sở hết dùng chuyển sang
  "Đã thanh lý" thay cho xóa: rời bản đồ và số của xã, vẫn còn trong danh mục cùng lịch sử; chỉ quản trị xã thanh lý
  được ([ADR 0118](docs/adr/0118-facility-lifecycle.md)).
- Trang "Văn bản của trợ lý" cho quản trị đơn vị: xem mọi văn bản trợ lý dùng làm căn cứ, tải tệp Word .docx của đơn
  vị lên, xem bản gốc ngay trên trang, xóa văn bản đã tải, tính lại véc-tơ còn thiếu
  ([ADR 0119](docs/adr/0119-unit-assistant-documents.md)).

### Changed

- `make install` chạy Ollama và tải mô hình của trợ lý (khoảng 4,6 GB lần đầu) trước khi cài gói, nên văn bản có
  véc-tơ ngay khi nạp; `AI=off` bỏ qua bước này cho máy ít RAM hay bản cài dùng API mô hình bên ngoài
  ([ADR 0021](docs/adr/0021-document-assistant.md)).
- Trợ lý của gói sinh từ `model.yaml` mang tên "Trợ lý" như mục menu, nhớ câu trước (kể cả câu mẫu đã bấm) nên hỏi
  tiếp "xe đó" được, bảng kết quả hiện nhãn ("Sẵn sàng") thay cho mã, và lời hỏi lại phạm vi kèm câu ví dụ để hỏi lại
  ([ADR 0084](docs/adr/0084-data-assistant-intents.md), [ADR 0101](docs/adr/0101-assistant-conversation-memory.md)).
- Mục trợ lý khai `documents: unit` hỏi mọi văn bản đã nạp cho đơn vị của người hỏi, không chỉ văn bản của gói;
  "Trợ lý" của gói cơ sở vật chất xã dùng cách này ([ADR 0021](docs/adr/0021-document-assistant.md)).

### Fixed

- Bản build giao diện kèm `/licenses/third-party.txt`: tên, phiên bản, giấy phép và lời ghi bản quyền của mọi thư viện
  nằm trong bản build, vì bộ nén xóa các lời ghi đó khỏi mã.
- Trợ lý: câu hỏi về cả xã ("Xã mình có những cơ sở nào?") trả mọi cơ sở của xã cho lãnh đạo, kể cả khi chưa được
  giao cơ sở nào; đường mô hình chọn không có căn cứ thì trợ lý hỏi thêm đường kia một lần
  ([ADR 0084](docs/adr/0084-data-assistant-intents.md), [ADR 0099](docs/adr/0099-routed-assistant-screen.md)).
- Thẻ số của bảng điều hành cao theo nội dung, không còn cao tới 320px ([ADR 0049](docs/adr/0049-bento-dashboard.md)).
- Trang nhập OTP chỉ điền sẵn mã OTP demo cho tài khoản demo dùng khóa OTP chung; tài khoản có khóa riêng (như người
  duyệt tạo trên trang "Người dùng") thấy ô trống thay vì một mã sai, và trang cài OTP lần đầu không bao giờ điền sẵn
  ([ADR 0113](docs/adr/0113-demo-account-list-behind-pin.md)).
- Gói sinh từ `model.yaml`: người duyệt và quản trị đơn vị thấy và sửa được mọi dòng của đơn vị, không chỉ dòng mình
  tạo; danh mục và biểu mẫu sửa khai `role: [manager, tenant_admin, user]`. Trường khai `write: [manager]` (ví dụ
  trạng thái duyệt) thì cán bộ không tự đặt được, cả trên biểu mẫu lẫn qua API; "Sổ thiết bị" dùng cho trạng thái
  phiếu báo hỏng ([ADR 0088](docs/adr/0088-declarative-data-model.md)).
- Mỗi gói một biểu tượng: `make model-gen` và `make app-install` từ chối biểu tượng gói khác đã dùng, trợ lý soạn gói
  chọn biểu tượng còn trống; thêm tám biểu tượng gói (xe, lịch, nhóm người, phiếu, bản đồ, sổ sách, tiền, sức khỏe)
  ([ADR 0077](docs/adr/0077-public-welcome-page.md)).
- Trên trang trợ lý của gói, nút "Chỉnh sửa" của quản trị tổ chức nằm trên thanh của khung chat, không còn một thanh
  riêng để lại khoảng trống phía trên ([ADR 0070](docs/adr/0070-in-page-edit-mode.md)).

## [1.2.2] - 2026-12-05

Bản 1.2 đầu tiên có trang GitHub Release và image trên GHCR: tag `v1.2.0` và `v1.2.1` dừng trước khi đẩy image.
Bản 1.2.2 gồm toàn bộ nội dung của mục 1.2.1 (tổ chức mới tự dựng hệ thống, quản trị tự cấu hình trên giao diện, gói
Công văn, trợ lý, bản đồ 3D) cùng các thay đổi dưới đây: trợ lý soạn `model.yaml` cài được, bản demo chính quyền còn
một tỉnh hai xã, image của các dịch vụ tự viết vá những lỗ hổng mà bước quét phát hành đã chặn.

Nâng cấp từ 1.1.0: chạy `make env` (thêm khóa mới vào `.env`), `make up`, `make app-install APP=<gói>` cho từng gói
đã cài, rồi `make seed`. Thiếu bước cài lại gói thì `make seed` dừng vì chưa có hàm, bảng mới của gói.

### Changed

- Trang "Tạo ứng dụng bằng trợ lý" có thêm thẻ gợi ý "Quản lý xe công": bấm vào là điền sẵn một mô tả đầy đủ, gửi
  được ngay để xem một bản nháp trọn vẹn.
- Bản demo có mã PIN (`MORTISE_DEMO_PIN`): nhập đúng mã ở khung "Tài khoản demo" thì trang nhập OTP điền sẵn mã OTP
  demo, người xem chỉ bấm "Đăng nhập"; chưa nhập mã thì vẫn nhập từ ứng dụng OTP
  ([ADR 0113](docs/adr/0113-demo-account-list-behind-pin.md)).
- Mục menu của trợ lý hỏi đáp (văn bản và số liệu) đổi tên thành "Trợ lý" ở mọi gói, thay cho "Hỏi chung" và "Hỏi
  dữ liệu".
- Bảng điều hành bỏ mục "Xem cách tính", bảng điều hành và danh mục bỏ mục "Nguồn dữ liệu": hai mục này cho mọi người
  xem thấy tên bảng, cột và câu truy vấn. Khối chỉ hiện số liệu; lời giải thích kèm nguồn nằm ở "Chi tiết" của trợ lý
  ([ADR 0045](docs/adr/0045-readable-dashboard.md), [ADR 0081](docs/adr/0081-data-lineage-from-catalog.md)).
- Lãnh đạo và quản trị xã thấy mọi cơ sở của xã trên "Cơ sở nhà, đất" và "Bản đồ trụ sở", cán bộ vẫn chỉ thấy cơ sở
  được phân công: danh mục và lớp bản đồ khai được `role` là danh sách vai trò theo thứ tự ưu tiên
  ([ADR 0023](docs/adr/0023-package-pages-in-the-web-shell.md), [ADR 0024](docs/adr/0024-map-component.md)).
- Trang "Tạo ứng dụng bằng trợ lý" soạn một tệp `model.yaml` cài được bằng `make model-gen` rồi `make app-install`,
  thay cho `app.yaml` và cấu hình thành phần chưa cài được; trang ghi mã gói, cách cài và phần nhu cầu còn phải bổ
  sung ([ADR 0115](docs/adr/0115-package-drafts-write-data-model.md)).
- Màn hình "Số đo thiết bị" và khối thiết bị của phòng hiện nhãn tiếng Việt kèm đơn vị ("Độ ẩm", 52,8%) thay cho
  tên tiếng Anh thiết bị gửi, đầu trang nói rõ mỗi dòng là gì ([ADR 0105](docs/adr/0105-devices-screen.md)).
- Bản demo chính quyền chỉ còn Tỉnh Thanh Lam với hai xã Thanh Đông, Thanh Tây: bỏ xã thứ ba và tỉnh thứ hai cùng tài
  khoản `.c`, `.k`; xã Thanh Tây cho đăng nhập bằng Passkey. Bản cài đã dựng giữ dữ liệu cũ cho tới khi `make reset`
  ([ADR 0116](docs/adr/0116-demo-one-province-two-communes.md)).
- Hai trợ lý ("Trợ lý" và "Tạo ứng dụng bằng trợ lý") có cùng khung chat chiếm cả màn hình, lịch sử ở khung bên phải;
  "Tạo ứng dụng bằng trợ lý" mở lại được cuộc trò chuyện cũ kèm bản nháp
  ([ADR 0115](docs/adr/0115-package-drafts-write-data-model.md)). Mỗi mục trên thanh bên có biểu tượng riêng
  ([ADR 0044](docs/adr/0044-menu-groups-and-icons.md)).

### Fixed

- Ô "Chọn ứng dụng" hiện biểu tượng riêng của từng gói thay cho biểu tượng của mục đầu, nên "Bảng tin nội bộ" và
  "Công văn", "Kho" và "Giao việc" không còn trùng hình ([ADR 0078](docs/adr/0078-app-switcher-and-per-app-sidebar.md)).
- Mục của gói không còn trùng biểu tượng với mục của nhóm "Chung" trên cùng thanh bên: "Tổng quan" của cơ sở vật chất
  xã, "Tin cần đọc", "Văn bản đến" và "Khách hàng" đổi hình ([ADR 0044](docs/adr/0044-menu-groups-and-icons.md)).
- "Sổ thiết bị" dùng biểu tượng biểu đồ, không còn trùng hình hộp của "Kho" trên ô chuyển app và trang chào (mô hình
  4 của gói, chỉ đổi biểu tượng).
- `make smoke` không còn báo trượt câu hỏi dữ liệu gõ tự do khi bật chế độ hiểu ý câu hỏi
  (`ASSISTANT_DATA_MODE=intents`): mục mẫu của lõi không có lớp ngữ nghĩa nên được kiểm là 404, không ghi nhật ký.
- Gói sinh từ `model.yaml` hiện "Thêm ...", nút "Sửa" và khối số của bảng điều hành cho quản trị đơn vị; biểu mẫu và
  khối nhận `role` là danh sách vai trò ([ADR 0030](docs/adr/0030-form-component.md)).
- Trang nhập OTP của bản demo chạy trên máy này lại điền sẵn mã OTP demo; bản 1.2.1 bỏ sót vì ô OTP tự có con
  trỏ khi trang mở ([ADR 0113](docs/adr/0113-demo-account-list-behind-pin.md)).
- Tên vai trò thống nhất giữa trang đăng nhập và giao diện, theo `role_labels` của thương hiệu: "Cán bộ" ở mẫu chính
  quyền, "Nhân viên" ở mẫu công ty, "Thành viên" khi không ghi. Danh sách tài khoản demo chỉ có tài khoản của org chạy
  bản cài ([ADR 0117](docs/adr/0117-role-labels-per-org.md)).

### Removed

- Kịch bản trình diễn `docs/demo.md` không còn nằm trong kho mã.

### Security

- Image của các dịch vụ Python tự viết (workflow-api, files-api, context-api, iot-bridge, cold-archive, lake-api,
  assistant, ocr, bộ giả lập) nâng openssl lên 3.5.10 và libzstd1 lên bản vá Debian, gỡ pip của image gốc vì dịch vụ
  không dùng (pip kèm msgpack, urllib3, setuptools cũ). Image giao diện dùng nginx 1.30.8, nâng busybox, openssl,
  libxml2 của image gốc. Bước quét của bản phát hành không còn thấy lỗ hổng HIGH, CRITICAL đã có bản sửa
  ([ADR 0098](docs/adr/0098-secret-and-vulnerability-scanning.md)).

## [1.2.1] - 2026-12-04

Bản 1.2: tổ chức mới tự dựng hệ thống của mình, quản trị tự làm phần lớn việc trên giao diện, dữ liệu và trợ lý
minh bạch hơn. Cài trắng có trang thiết lập lần đầu; quản trị tự đổi thương hiệu, tạo tài khoản, thiết kế biểu mẫu và
quy trình; thêm gói Công văn và phiếu công tác an toàn điện; tìm toàn văn, che dữ liệu cá nhân, nhận dạng chữ; kho lạnh
chạy theo lịch và kho dữ liệu; trợ lý hỏi chung, nhớ câu hỏi, mở lại cuộc hội thoại cũ; bản đồ 3D.

Tag `v1.2.0` không thành bản phát hành: bài e2e trên máy trắng trượt trước khi dựng image. Bản 1.2.1 gồm toàn bộ
nội dung của nó cùng bản sửa đó.

Tag `v1.2.1` cũng không thành bản phát hành: bước quét lỗ hổng dừng ở image iot-bridge, không có trang Release
và image nào được đẩy. Nội dung của mục này phát hành ở bản 1.2.2.

- **Tổ chức mới:** `make install PRESET=blank` và trang `/setup` (mã dùng một lần, tên org, gói, quản trị đầu tiên);
  trang "Thương hiệu"; trang "Người dùng" cho quản trị đơn vị.
- **Tự cấu hình:** trình thiết kế biểu mẫu kéo thả, trình thiết kế quy trình dạng danh sách bước, trang "Phân cấp thẩm
  quyền" cho tenant cha.
- **Gói:** Công văn (sổ văn bản đến, đi, bút phê, người lập không tự phát hành); phiếu công tác an toàn điện trong gói
  vận hành hiện trường; mô hình dữ liệu khai báo `model.yaml` sinh migration, quyền và màn hình.
- **Dữ liệu:** ô tìm trong mọi ứng dụng, che dữ liệu cá nhân theo vai trò, nhận dạng chữ ảnh và PDF scan, kho lạnh mỗi
  đêm, trang "Kho dữ liệu", "Nhật ký thay đổi" có nút kiểm chuỗi băm, báo cáo theo mẫu ra PDF, bản đồ 3D có phòng.
- **Trợ lý:** "Hỏi chung" cho cả văn bản và số liệu, giao diện trò chuyện, nhớ câu hỏi trước, mở lại cuộc cũ, hỏi dữ
  liệu theo ý định (bật bằng `.env`), trang "Giám sát trợ lý".
- **Vận hành:** thông báo qua email và Web Push, màn hình "Số đo thiết bị", giả lập thiết bị cho bản demo, quét bí mật
  và lỗ hổng (gitleaks, Trivy), container giao diện không chạy bằng root, cài lên màn hình chính điện thoại.

Nâng cấp từ 1.1.0: chạy `make env` (thêm khóa mới vào `.env`), `make up`, `make app-install APP=<gói>` cho từng gói
đã cài, rồi `make seed`. Thiếu bước cài lại gói thì `make seed` dừng vì chưa có hàm, bảng mới của gói.

### Added

- Trợ lý: rời trang rồi quay lại vẫn thấy cuộc hội thoại đang hỏi; "Xem lịch sử" liệt kê từng cuộc với nút "Mở lại"
  để quay về và hỏi tiếp. Câu trả lời chỉ giữ trên thẻ trình duyệt tới khi đóng thẻ hay đăng xuất
  ([ADR 0101](docs/adr/0101-assistant-conversation-memory.md)).
- Bản đồ 3D của cơ sở: mỗi cơ sở là một cụm tòa nhà, mỗi tầng một lớp; bấm vào thì phóng tới và hiện phòng của từng
  tòa theo tầng dưới bản đồ. Có la bàn, nút xoay trái, phải và về toàn cảnh
  ([ADR 0114](docs/adr/0114-map-3d-blocks-from-package-points.md)).
- Mẫu chính quyền có dữ liệu demo cho Tỉnh Thanh Lam (việc, tin, tài liệu, công văn) và xã Thanh Nam (việc, tin):
  đăng nhập `admin.tinh`, `manager.tinh` không còn thấy các trang văn phòng trống.
- Bản cài chạy trên máy mình điền sẵn mã OTP của tài khoản demo ở trang nhập OTP, không cần điện thoại hay `make otp`
  ([ADR 0113](docs/adr/0113-demo-account-list-behind-pin.md)).
- Trang đăng nhập của bản cài chạy trên máy mình (URL công khai localhost, cổng chỉ mở trên 127.0.0.1, không đặt
  `MORTISE_DEMO_PIN`) hiện sẵn danh sách tài khoản demo và điền sẵn mật khẩu demo, không hỏi mã PIN; bấm một tài
  khoản là đăng nhập ([ADR 0113](docs/adr/0113-demo-account-list-behind-pin.md)).
- Bản đồ có chế độ 3D: lớp khai `extrude` có nút "2D", "3D"; xem 3D thì bản đồ nghiêng, mỗi điểm có số liệu thành
  một khối cùng màu, cao theo số liệu. "Bản đồ trụ sở" của gói cơ sở vật chất xã cao theo số tầng của tòa cao nhất
  ([ADR 0114](docs/adr/0114-map-3d-blocks-from-package-points.md)).
- Bản demo đặt `MORTISE_DEMO_PIN` (4 số) trong `.env` thì trang đăng nhập có khung "Tài khoản demo": nhập đúng mã mới
  hiện tài khoản theo đơn vị, bấm một tài khoản là đăng nhập qua Keycloak như thường; sai nhiều lần thì tạm khóa. Trang
  "Người dùng" không nhận email đuôi `.invalid` nữa ([ADR 0113](docs/adr/0113-demo-account-list-behind-pin.md)).
- Bản cài trắng cho org mới: `make install PRESET=blank` in địa chỉ `/setup` và mã thiết lập dùng một lần; trang đó đặt
  tên org, bật gói đã chọn, tạo quản trị org đầu tiên rồi khóa vĩnh viễn. Bản cài trắng khóa tài khoản demo của lõi
  (`MORTISE_DEMO_ACCOUNTS=off`, đặt được cho bản cài thật khác) ([ADR 0109](docs/adr/0109-first-run-setup.md)).
- Trang **Thương hiệu** cho quản trị org: đổi tên, khẩu hiệu, logo PNG hay WebP và màu của bản cài, xem trước, kiểm
  tương phản; trang chào, giao diện, màu và logo của trang đăng nhập đổi ở lần tải sau, tên trên trang đăng nhập đổi ở
  lần `make seed` sau. Bản cài chưa chỉnh vẫn dùng `branding.json` ([ADR 0108](docs/adr/0108-org-branding-page.md)).
- Màn hình một việc hiện ngay chi tiết bản ghi gắn với việc khi gói khai `record.show`: người cho phép thấy phiếu công
  tác và số đo tại nơi làm việc, lãnh đạo bút phê thấy văn bản đến và bản quét ([ADR 0111](docs/adr/0111-task-record-and-person-assignment.md)).
- Việc của quy trình giao được cho một người cụ thể trong đơn vị có vai trò của bước: phần "Người làm" trên màn hình
  việc có "Chuyển việc này cho", "Nhận việc", "Trả về nhóm"; người gửi không chọn được người duyệt hồ sơ của mình (ADR 0111).
- Danh mục phiếu công tác và văn bản đến có cột "Tiến độ": nhãn có màu cho biết dòng chưa giao, đang ở bước nào hay
  đã xong, đọc từ hồ sơ ([ADR 0110](docs/adr/0110-datetime-field-and-case-status-column.md)).
- Biểu mẫu có ô ngày giờ: chọn ngày trên lịch rồi giờ, phút, theo giờ Việt Nam; phiếu công tác ghi giờ bắt đầu, giờ
  kết thúc thay vì chỉ ngày ([ADR 0110](docs/adr/0110-datetime-field-and-case-status-column.md)).
- Gói dùng chung **Công văn** (`correspondence`): sổ văn bản đến (vào sổ, lãnh đạo bút phê giao xử lý kèm hạn hiện ở
  "Việc của tôi", hồ sơ niêm phong) và sổ văn bản đi (phát hành cần lãnh đạo khác người lập, ký hiệu theo chữ viết
  tắt của đơn vị); cài ở cả hai mẫu cài ([ADR 0106](docs/adr/0106-correspondence-package.md)).
- Gói vận hành hiện trường có phiếu công tác an toàn điện theo QCVN 25:2025/BCT: người cấp phiếu lập phiếu không sửa
  được, người cho phép (không phải người cấp) cho vào làm và khóa phiếu, hồ sơ được niêm phong; chi tiết phiếu hiện số đo
  tại nơi làm việc để đối chiếu ([ADR 0107](docs/adr/0107-electrical-work-permits.md)).
- Mô hình dữ liệu khai báo: `model.yaml` của gói sinh migration, quyền Hasura, danh mục, biểu mẫu, bảng điều hành và
  mục "Hỏi dữ liệu"; đổi mô hình khi đã có dữ liệu thì sinh migration nối tiếp, bỏ cột hay đổi kiểu bị từ chối; gói mẫu
  `equipment-register` ([ADR 0088](docs/adr/0088-declarative-data-model.md)).
- Báo cáo theo mẫu của gói: mục "Báo cáo rà soát diện tích" của gói cơ sở vật chất xã điền số của xã bằng quyền người
  xuất, cho gõ số văn bản, nơi và ngày, xem trước rồi tải PDF khổ A4 để trình ký; thiếu số thì báo lỗi, không ra PDF
  ([ADR 0103](docs/adr/0103-report-templates.md)).
- Bản demo (`SIMULATOR_CONTROL=on`): trang "Giả lập thiết bị" cho quản trị đơn vị ép số đo, ngắt hay trả thiết bị giả
  về bình thường; bộ giả lập theo nhịp ngày đêm, thỉnh thoảng mất tín hiệu, thêm thiết bị. Luật sản lượng thấp không
  mở hồ sơ ban đêm; bản cài đang chạy cần `make seed` lại ([ADR 0104](docs/adr/0104-simulator-demo-controls.md)).
- Tài liệu: kịch bản demo 15 phút theo bốn không gian và bốn nguyên lý của đề, hướng dẫn người dùng và quản trị org
  khớp giao diện hiện tại, có ảnh màn hình; `make docs-screens` chụp lại ảnh vào `docs/assets/screens/`.
- Trang "Thiết kế quy trình" cho quản trị org: thêm, bớt, sắp lại bước của quy trình trên danh sách kèm sơ đồ chỉ xem;
  lưu là triển khai phiên bản mới cho các đơn vị, hồ sơ đang chạy giữ bản cũ; quy trình viết tay ngoài tập con chỉ xem
  ([ADR 0102](docs/adr/0102-process-designer.md)).
- Trợ lý hỏi tiếp được: câu hỏi tiếp được viết lại thành câu đầy đủ từ các câu hỏi trước, hiện "Hiểu là: ..." và xét
  quyền như câu mới; chỉ nhớ câu hỏi của chính người hỏi, 7 ngày, có nút xem và xóa lịch sử
  ([ADR 0101](docs/adr/0101-assistant-conversation-memory.md)).
- Trợ lý hỏi chung: một ô hỏi cho cả văn bản và dữ liệu ở mục khai cả hai (gói cơ sở vật chất xã: "Hỏi chung"); ghi
  đã hỏi ở đâu, đổi đường hay hỏi lại bằng một lần bấm. Mặc định hỏi văn bản trước; chọn đường theo ý định khi bật
  `ASSISTANT_DATA_MODE=intents` ([ADR 0099](docs/adr/0099-routed-assistant-screen.md)).
- Vận hành: CI quét bí mật lọt vào commit bằng gitleaks trên mọi pull request (`make secrets-scan`); bản phát hành dừng
  khi image có lỗ hổng HIGH, CRITICAL đã có bản sửa hay Dockerfile cấu hình sai, quét bằng Trivy (`make vuln-scan`)
  ([ADR 0098](docs/adr/0098-secret-and-vulnerability-scanning.md)).
- Trang "Người dùng" cho quản trị đơn vị: tạo tài khoản với mật khẩu tạm hiện một lần, gán vai trò, khóa, đặt mật
  khẩu tạm, chỉ cho tài khoản của đơn vị mình; danh bạ người dùng theo đơn vị, bảng tin hiện tên người chưa xác nhận
  ([ADR 0097](docs/adr/0097-unit-user-admin.md)).
- Trợ lý hỏi dữ liệu theo ý định có thêm một đoạn giải thích của mô hình dưới câu theo mẫu, chỉ hiện khi mọi số và tên
  trong đoạn có trong câu trả lời; tắt bằng `ASSISTANT_EXPLAIN=off`. Gói giữ dữ liệu cần bảo vệ không gửi dòng ra API
  mô hình ngoài ([ADR 0100](docs/adr/0100-verified-data-explanation.md)).
- Trợ lý hỏi dữ liệu theo ý định, bật bằng `ASSISTANT_DATA_MODE=intents`: mô hình chỉ dịch câu hỏi, bộ luật trong mã
  trả lời kèm dòng phạm vi đứng đầu, hỏi lại hay từ chối; nhật ký ghi ý định và mã luật. Mặc định chưa đổi
  ([ADR 0084](docs/adr/0084-data-assistant-intents.md)).
- Che dữ liệu cá nhân theo vai trò: danh mục cơ sở có điện thoại liên hệ, người duyệt và quản trị xã thấy đủ số, cán bộ
  thấy `09** *** 678` trên danh sách, chi tiết và tệp xuất; trợ lý và API không trả bản gốc cho cán bộ. Gói đã cài chạy lại `make app-install`
  ([ADR 0094](docs/adr/0094-personal-data-masking.md)).
- Trang "Kho dữ liệu": số tổng hợp theo ngày, tháng (số đo thiết bị, bản ghi đã đóng, thay đổi dữ liệu) dựng mỗi đêm từ
  kho lạnh và CSDL; tỉnh xem số của các xã, quản trị đơn vị đọc dòng gốc đã lưu trữ kèm kiểm băm. API mới `/v1/lake`
  ([ADR 0095](docs/adr/0095-lakehouse-aggregates-and-cold-reader.md)).
- Trình thiết kế biểu mẫu cho quản trị org (nút "Thiết kế biểu mẫu" trên trang biểu mẫu): kéo thả trường, chia phần,
  hai trường chung một dòng, thêm bắt buộc, gợi ý, kiểu ô, đặt trường tùy chỉnh vào biểu mẫu, xem trước rồi lưu vào lớp
  ghi đè ([ADR 0096](docs/adr/0096-form-designer.md)).
- Trang "Giám sát trợ lý" cho quản trị đơn vị: số lượt hỏi văn bản, hỏi dữ liệu, soạn ứng dụng theo ngày và theo kết quả,
  danh sách lượt lọc theo loại, kết quả, ngày, kèm lý do, mô hình, thời gian; không lưu, không hiện câu hỏi hay câu
  trả lời ([ADR 0091](docs/adr/0091-assistant-monitoring-screen.md)).
- Ô "Tìm trong mọi ứng dụng" trên thanh trên cùng: gõ không dấu vẫn tìm được cơ sở nhà, đất và tin của bảng tin, kết
  quả nhóm theo danh mục, bấm là mở chi tiết; nhóm "Hồ sơ" (hồ sơ bạn đã lập) và "Văn bản" (tên tệp và chữ nhận dạng,
  kèm đoạn trích); chỉ hiện dòng, hồ sơ, tệp bạn được xem ([ADR 0093](docs/adr/0093-full-text-search.md)).
- Nhận dạng chữ ảnh và PDF scan tải lên (Tesseract tiếng Việt, chạy tại chỗ, bật bằng `make ocr-up`): tệp đính kèm có
  nhãn "Đã nhận dạng chữ", nút "Xem chữ" và ô hỏi trợ lý về tệp đó; câu trích ghi rõ lấy từ chữ nhận dạng. Chữ nhận
  dạng chỉ đọc và tìm được qua dòng chứa tệp mà bạn thấy ([ADR 0092](docs/adr/0092-ocr-for-scanned-uploads.md)).
- Cài giao diện lên màn hình chính điện thoại: tên, màu, biểu tượng theo `branding.json`, mở thẳng "Việc của tôi",
  mất mạng thì hiện trang báo mất kết nối. Cần HTTPS hay `localhost` ([ADR 0090](docs/adr/0090-installable-web-app.md)).
- Trang "Phân cấp thẩm quyền" cho quản trị tenant cha: chọn đơn vị con, đổi vai trò nhận từng bước trong các vai trò
  gói cho chọn, "Về mặc định"; hồ sơ lập sau khi lưu theo vai trò mới, hồ sơ đã lập giữ vai trò cũ. Sau khi nâng cấp,
  chạy lại `make app-install` để dòng đã nạp có mặc định và danh sách vai trò ([ADR 0086](docs/adr/0086-authority-table-page.md)).
- Trang "Nhật ký thay đổi" cho quản trị đơn vị: dòng của đơn vị mình, lọc theo bảng, ngày, người sửa, trước và sau, nút
  "Kiểm chuỗi băm"; màn hình hồ sơ đã niêm phong hiện mã băm và nút "Kiểm lại"
  ([ADR 0089](docs/adr/0089-audit-log-screen-and-verification.md)).
- Thông báo qua email và thông báo đẩy của trình duyệt (Web Push): mỗi người bật, tắt ở trang "Cài đặt thông báo"
  (mở từ chuông); thư và tin đẩy chỉ có tên việc và liên kết. SMTP và khóa VAPID trong `.env` (`make env`), hộp thư
  demo Mailpit bằng `make mail-up` ([ADR 0085](docs/adr/0085-email-and-web-push-notifications.md)).
- Kho lạnh chạy theo lịch mỗi đêm (dịch vụ `cold-scheduler`, giờ đặt bằng `COLD_SCHEDULE_AT`): nhật ký cũ, bản ghi đã
  đóng mà gói khai trong mục `archive` của `app.yaml`, và số đo thiết bị sang Parquet có kiểm băm; mỗi lần ghi
  `core.cold_runs`. `make cold-run` chạy tay, `make cold-query` có `closed_all` và `readings_all` (ADR 0087).
- Màn hình "Thiết bị" ở nhóm Chung của menu: số đo mới nhất của mọi thiết bị đơn vị và lúc đo, tự tải lại mỗi 30
  giây, chỉ thấy thiết bị của đơn vị mình. Trang chi tiết phòng của gói cơ sở vật chất xã hiện số đo của cảm biến đặt
  trong phòng (ô "Mã cảm biến") ([ADR 0105](docs/adr/0105-devices-screen.md)).

### Changed

- Thanh bên: mục của ứng dụng đang mở xếp thành một danh sách liền, bỏ tiêu đề theo loại ("Trang", "Danh mục"...); nhóm
  "Chung" ngăn bằng một đường kẻ (ADR 0078).
- Thanh bên: mục của ứng dụng đang chọn nằm ngay dưới ô "Chọn ứng dụng", nhóm "Chung" xuống cuối; danh sách ứng dụng
  mở ra nằm trong khung có nền riêng, không lẫn với menu. Mẫu chính quyền không còn nhóm "Mẫu thử" trên menu
  ([ADR 0078](docs/adr/0078-app-switcher-and-per-app-sidebar.md)).
- Thanh bên dễ đọc hơn: ô "Chọn ứng dụng" chỉ còn tên ứng dụng, không còn dòng mô tả bị cắt; kéo mép phải để đổi bề
  rộng thanh bên (bấm đúp về mặc định); thanh cuộn mảnh hơn trên toàn giao diện
  ([ADR 0078](docs/adr/0078-app-switcher-and-per-app-sidebar.md)).
- Trang trợ lý giống một cuộc trò chuyện: câu trả lời là bong bóng "Trợ lý" bên trái, ô hỏi dính đáy màn hình có nút
  "Hỏi" bên phải, câu mẫu chỉ hiện khi chưa hỏi câu nào. Đường đã hỏi, mô hình và câu truy vấn nằm trong mục "Chi
  tiết" đóng sẵn; câu không đường nào tìm thấy căn cứ chỉ còn một câu ngắn thay cho nhiều hộp từ chối.
- Nút "Sửa" trên màn hình chi tiết của danh mục chỉ hiện khi người xem sửa được dòng đó, nếu gói khai `edit.when`
  (điều kiện dòng của quyền sửa); Văn bản đến dùng nó, người không vào sổ dòng đó không còn thấy nút.
- Chuông thông báo tự đánh dấu đã đọc thông báo "Việc mới" và "Sắp đến hạn" khi việc đó đã xong hay đã có người khác
  nhận, nên chuông không còn báo việc mới cho việc không còn chờ người xem.
- Bảng hiện tên thay cho mã: mặt hàng và kho trong dòng phiếu, khách hàng và điểm lắp đặt, thư mục, loại văn bản; cột
  người đăng, người lập hiện họ tên. Nhật ký thay đổi, Phân cấp thẩm quyền, Thương hiệu và mô tả các gói bỏ lời kỹ
  thuật; danh sách trống nói "Chưa có ... nào để hiện." thay cho câu dễ hiểu nhầm là thiếu quyền.
- Giao diện trên điện thoại: danh mục và bảng con hiện mỗi dòng thành một thẻ đủ cột kèm ô "Sắp theo"; bảng khác
  báo rõ khi còn cột phải kéo ngang, nhãn trạng thái không bị cắt. Thanh trên gom đơn vị, tên đăng nhập, cài đặt thông
  báo và đăng xuất vào nút tài khoản cạnh chuông; Nhật ký thay đổi thành thẻ gọn, có phân trang ở trên. Ô "Chọn ứng
  dụng" chỉ hiện một dòng mô tả cho mỗi gói ở mọi cỡ màn hình.
- Màn hình "Hỏi chung" và "Hỏi văn bản" của trợ lý hiện các lượt hỏi, đáp nối tiếp như một cuộc trò chuyện: câu
  trả lời trước còn trên màn hình khi hỏi tiếp, ô hỏi ở dưới cùng, Enter để gửi. "Cuộc hội thoại mới" xóa trắng màn
  hình.
- Quy tắc chặn người lập tự duyệt hồ sơ của mình nói thẳng nghĩa trên giao diện: báo lỗi là "Người gửi yêu cầu không
  được tự duyệt hồ sơ của mình.", công tắc trong "Thiết kế quy trình" là "Người lập không tự duyệt".
- Biểu mẫu "Lập phiếu công tác" chia bốn phần (Công việc, Điều kiện an toàn, Người tham gia, Thời gian), ô ngắn đứng
  hai ô một dòng; biểu mẫu văn bản đến, văn bản đi đặt số, ngày, loại văn bản hai ô một dòng.
- Chữ trên giao diện: gói hiện là "ứng dụng" ở mọi màn hình, quản trị org là "quản trị đơn vị gốc", không còn chữ
  "org"; thông báo lỗi chỉ nhắc hai nơi cần báo ("quản trị đơn vị" cho việc trên giao diện, "bộ phận kỹ thuật" cho
  việc trên máy chủ); lệnh `make`, tên dịch vụ bỏ khỏi câu, mã quy trình dồn về phần "Chi tiết".
- Thông báo lỗi trên giao diện nói đúng người cần nhờ (quản trị đơn vị bật OTP riêng, người vận hành cài lại gói, bộ
  phận kỹ thuật sửa cấu hình gói), hiện nhãn vai trò thay cho mã và dồn chữ kỹ thuật về phần "Chi tiết" ở cuối.
- Gói cơ sở vật chất xã chỉ còn một mục trợ lý "Hỏi chung" cho cả số liệu và văn bản; bỏ "Hỏi dữ liệu cơ sở", "Hỏi
  văn bản" và hai mục mẫu "Hỏi văn bản mẫu", "Hỏi dữ liệu mẫu" của lõi. Nâng cấp: bấm "Về mặc định" trên các mục đó
  nếu đã chỉnh, rồi chạy `make app-install APP=facilities-commune` và `make seed`
  ([ADR 0099](docs/adr/0099-routed-assistant-screen.md)).
- Vận hành: container giao diện (web) chạy nginx bằng người dùng thường thay vì root
  ([ADR 0098](docs/adr/0098-secret-and-vulnerability-scanning.md)).

### Fixed

- Trang đăng nhập của bản cài chạy trên máy mình không còn điền mật khẩu demo vào ô người dùng đang gõ: trước đây danh
  sách tài khoản demo tải xong đúng lúc đó thì mật khẩu bị ghép hai lần và Keycloak báo sai mật khẩu
  ([ADR 0113](docs/adr/0113-demo-account-list-behind-pin.md)).
- Sửa lặt vặt: "Đánh dấu đã đọc hết" báo khi chưa đánh dấu được; trang "Giả lập thiết bị" nói "Nhập có hay không" cho
  số đo có/không; ô tìm trên trang "Người dùng" chỉ gửi khi ngừng gõ; giờ trong "Xem lịch sử" của trợ lý theo giờ Việt
  Nam; bản đồ 3D không tự căn khung lại khi số đo đổi; thư bị máy chủ thư từ chối không còn ghi địa chỉ vào log.
- Chữ không còn bị cắt: ô nhập và nút giữ đủ dấu chồng ("Ổ", "Đề"), nhãn trạng thái trong bảng hiện đủ chữ, Kanban
  có năm cột vừa màn hình rộng (hẹp hơn thì có lời nhắc cuộn ngang), số của thẻ số không gãy giữa số và đơn vị. Biểu
  đồ toàn số 0 ghi "Chưa có số liệu."; ngày giờ viết ngày trước giờ ("03/12/2026 01:11"), ô ngày trong biểu mẫu hiện
  ngày/tháng/năm.
- Tài khoản tạo trên trang "Người dùng" hay trang thiết lập đăng nhập lần đầu không còn bị đòi điền email và họ;
  hồ sơ tài khoản chỉ bắt buộc tên.
- Tên nhóm trên thanh bên không còn bị cắt chữ đầu (thanh bên chỉ cuộn dọc). Biểu mẫu có phần hay hai trường một
  dòng rộng theo khung nội dung tới 1040px, cả trong hộp thoại của danh mục; biểu mẫu của bước quy trình nhận
  `"ui:width": "half"`. Hai trường chia đôi theo bề rộng của biểu mẫu, một cột trên điện thoại
  ([ADR 0112](docs/adr/0112-form-width-by-layout.md)).
- Trợ lý hỏi dữ liệu theo ý định không còn hỏi lại câu đã tự thu hẹp như "Liệt kê tất cả cơ sở tôi phụ trách"; câu nêu
  "toàn tỉnh", "cả nước", tên tỉnh hay xã khác, thời gian ("quý trước") hay xếp hạng ("lớn nhất") mà trợ lý hiểu thiếu
  thì bị từ chối hay hỏi lại, không còn trả số của chính đơn vị người hỏi; lãnh đạo tỉnh hỏi một xã con được trả lời
  thẳng ([ADR 0084](docs/adr/0084-data-assistant-intents.md), bổ sung 2026-12-02). `make assistant-eval-intents` đo
  trợ lý theo vai trò (docs/assistant-eval.md).
- Nâng `yaml` lên 2.8.4: tệp YAML lồng sâu bất thường khi nhập cấu hình org không còn làm treo trang (GHSA-48c2-rrv3-qjmp).

## [1.1.0] - 2026-11-30

Bản 1.1: mỗi org một bộ mặt và một bộ app, cấu hình mang đi được, an toàn hơn khi chạy thật. Trang chào và trang
đăng nhập theo thương hiệu, ô chuyển ứng dụng, ba gói văn phòng; quản trị org chọn cách đăng nhập từng đơn vị trên giao
diện; cấu hình giao diện xuất, nhập được và đi theo mẫu cài; số liệu có nguồn tới bảng gốc; trợ lý tìm được theo nghĩa
trong quyền người hỏi; chạy sau HTTPS, tệp và bản sao lưu được mã hóa.

- **Thương hiệu và điều hướng:** trang chào cho khách, trang đăng nhập tiếng Việt theo thương hiệu, biểu tượng tab là
  logo của bản cài; ô chuyển ứng dụng, thanh bên chỉ hiện menu của app đang mở.
- **Gói:** Giao việc, Bảng tin nội bộ, Ổ đĩa đơn vị cho mọi org; thông báo trong ứng dụng.
- **Tự cấu hình:** trang "Đăng nhập" (OTP, Passkey theo đơn vị, có tư vấn và nhật ký); xuất, nhập cấu hình trên trang
  "Ứng dụng"; mẫu cài mang cấu hình giao diện.
- **Dữ liệu và trợ lý:** bấm số mở dòng nguồn, "Nguồn dữ liệu" từ view tới bảng gốc; tìm theo nghĩa (pgvector,
  bge-m3, bật bằng `.env`); kho văn bản thêm NĐ 155, NĐ 369 và Phụ lục; lệnh tìm, tải, kiểm văn bản từ cổng chính thức.
- **Vận hành:** chạy sau proxy HTTPS, SeaweedFS mã hóa tệp mới, `make backup` mã hóa bằng khóa ngoài thư mục sao lưu.

Nâng cấp từ 1.0.0: chạy `make env` (thêm `LOGIN_POLICY_CLIENT_SECRET`, `MORTISE_TRUSTED_PROXIES`), rồi
`make install PRESET=<mẫu>` hay `make app-install` cho từng gói rồi `make seed`; sau proxy HTTPS thì đặt
`MORTISE_TRUSTED_PROXIES` và `MORTISE_PUBLIC_URL=https://…`. `make backup` đầu tiên tạo `~/.config/mortise-dx/backup.key`:
giữ một bản ở nơi khác, thiếu khóa thì không khôi phục được bản sao lưu mới.

### Added

- Chạy sau HTTPS: `MORTISE_TRUSTED_PROXIES` trong `.env` cho cổng tin header của proxy TLS (mặc định không tin ai),
  kèm mẫu `deploy/Caddyfile.example`. Tệp mới trong SeaweedFS (khóa nằm cùng volume) và bản sao lưu được mã hóa lúc
  lưu; khóa sao lưu ở `~/.config/mortise-dx/backup.key`, cần giữ một bản ở nơi khác ([ADR 0083](docs/adr/0083-https-proxy-and-encryption-at-rest.md)).
- **Trang "Đăng nhập"** cho quản trị org: chọn OTP (mọi người hay chỉ người duyệt) và Passkey cho từng đơn vị của org,
  kèm tư vấn theo luật có lý do và điều đổi lại, hộp xác nhận, nhật ký đổi; người duyệt luôn nhập OTP. Người vận hành
  chạy `make env` và `make seed` để có client Keycloak của trang ([ADR 0079](docs/adr/0079-login-policy-page.md)).
- Mục "Nguồn dữ liệu" cạnh "Xem cách tính" trên bảng điều hành và cuối mỗi danh mục: sơ đồ từ view tính số xuống tới
  bảng gốc, đọc từ catalog của PostgreSQL nên đổi theo migration, chỉ gồm gói đã cài và đang bật của org
  ([ADR 0081](docs/adr/0081-data-lineage-from-catalog.md)).

- Trợ lý hỏi văn bản tìm được đoạn theo nghĩa cùng từ khóa, vẫn chỉ trong đoạn người hỏi được xem: véc-tơ bge-m3 lưu trong
  pgvector, CSDL lọc tenant ngay trong câu tìm. Bật bằng `ASSISTANT_RETRIEVAL=hybrid`; mặc định vẫn là từ khóa tới khi
  có lượt đo; `make assistant-embed` tính véc-tơ ([ADR 0080](docs/adr/0080-semantic-retrieval-pgvector.md)).

- Kho văn bản của trợ lý hỏi văn bản ở gói cơ sở vật chất xã có thêm diện tích làm việc, sử dụng chung, chuyên dùng
  (Điều 4 tới 7 NĐ 155/2025, phần sửa của NĐ 369/2026) và Phụ lục diện tích theo chức danh; dòng phụ lục cũ có tên
  chức danh cấp xã được nạp, đánh dấu đã bị Phụ lục của NĐ 369 thay. Bộ câu đo thêm 20 câu có đáp án.

- `make knowledge-fetch` tải văn bản pháp luật từ cổng chính thức thành bản nháp chia theo điều, khoản (OCR tiếng Việt
  cho bản quét) để người soát trước khi nạp; `make knowledge-find` và `make knowledge-check` hỏi Gemini địa chỉ chính
  thức và văn bản sửa đổi. Trợ lý vẫn không tra internet ([ADR 0082](docs/adr/0082-legal-documents-from-official-sources.md)).
- Hai mẫu cài `chinh-quyen` và `dien-mat-troi` cài thêm ba gói văn phòng Giao việc, Bảng tin nội bộ, Ổ đĩa đơn vị kèm
  dữ liệu demo của mỗi org; CI cài, kiểm rồi gỡ ba gói ([ADR 0074](docs/adr/0074-general-office-packages.md)).
- **Gói bảng tin nội bộ** (`bulletin`): đăng thông báo, lịch công tác, sổ tay; tin phải đọc nằm ở "Tin cần đọc" của
  từng người tới khi họ xác nhận, mỗi người một lần, CSDL từ chối lần hai; Lịch theo ngày diễn ra, bảng điều hành đếm
  lượt xác nhận.
- Ô chuyển app ở đầu thanh bên; thanh bên chỉ hiện menu của app đang mở, chia nhóm theo loại (Danh mục, Theo dõi,
  Bảng điều hành, ...). Biểu mẫu tạo mới của các gói rời menu, thành nút trên danh sách hay trang theo dõi liên quan
  ([ADR 0078](docs/adr/0078-app-switcher-and-per-app-sidebar.md)).
- **Trang chào cho khách:** bìa nền đậm mang tên, khẩu hiệu, hình minh họa của org và nút Đăng nhập, ba điểm nổi bật,
  ứng dụng đang mở, liên hệ ở chân trang (`welcome.tagline`, `highlights`, `illustration`); trang đăng nhập chia đôi
  cùng kiểu. `/v1` vẫn đòi token ([ADR 0077](docs/adr/0077-public-welcome-page.md),
  [ADR 0076](docs/adr/0076-branded-vietnamese-login-page.md)).
- Mẫu cài mang cấu hình giao diện của org: nhãn, cột, khối đã chỉnh, trường tùy chỉnh và gói bật tắt nằm trong
  `preset.yaml`, `make install` áp qua kiểm tra của CSDL; `make preset-export` ghi lại cấu hình từ bản cài đang chạy, để
  org khác cài cùng mẫu có cùng giao diện ([ADR 0075](docs/adr/0075-preset-carries-org-ui-config.md)).
- Trang "Ứng dụng" có "Xuất cấu hình" (tải về ba khóa của `preset.yaml`) và "Nhập cấu hình": xem trước dòng sẽ ghi, dòng
  đã có giữ nguyên, mục bỏ qua, dòng sai kèm số dòng; "Áp dụng" chỉ thêm dòng chưa có và dừng ở dòng đầu tiên CSDL từ
  chối ([ADR 0075](docs/adr/0075-preset-carries-org-ui-config.md)).
- Bấm một con số trên bảng điều hành thì mở danh mục với đúng các dòng tạo nên số đó (điều kiện có tên của danh mục,
  đọc bằng cùng vai trò với khối); gói cơ sở vật chất xã có khối "Dữ liệu cơ sở còn thiếu" (địa chỉ, tọa độ, tòa nhà)
  và số phân công dẫn về cơ sở chưa có người phụ trách, người duyệt ([ADR 0072](docs/adr/0072-drill-down-and-data-quality.md)).
- **Thông báo trong ứng dụng:** chuông trên thanh trên báo việc mới cho người giữ vai trò của bước, việc sắp quá hạn,
  hồ sơ của người lập sang bước mới hay kết thúc, không phải tải lại trang; bấm mở đúng việc hay hồ sơ. Gói khai câu
  bằng `mortise:notify` trong BPMN. Bản cài có `.env` cũ chạy `make env` rồi `make seed` ([ADR 0073](docs/adr/0073-in-app-notifications.md)).
- Gói `tasks` ("Giao việc") cho mọi org: lãnh đạo thêm việc, cán bộ chuyển thẻ trên Kanban là nhận việc, chỉ lãnh
  đạo đặt "Xong"; lịch theo hạn, mục "Việc tôi đã nhận", thẻ "Quá hạn" trên bảng điều hành mở đúng các việc đó.
- **Gói ổ đĩa đơn vị (`drive`):** thư mục dùng chung (lãnh đạo nộp), mở và riêng (chỉ người tạo thấy); mỗi tài liệu
  giữ mọi bản tệp đã tải lên, tệp nhiễm mã độc bị từ chối, mỗi số văn bản chỉ một bản đang hiệu lực; ai cùng đơn vị
  biết mã tệp vẫn tải được tệp ([apps/drive/README.md](apps/drive/README.md)).
- README viết lại cho người đọc lần đầu: tóm tắt một phút, thuật ngữ, bảng đề yêu cầu và bằng chứng, bảng chỉnh ở
  đâu; bảng trạng thái chuyển sang `docs/status.md`; thêm hướng dẫn quản trị org, người dùng và kịch bản demo 15 phút.
- **Thương hiệu theo bản cài:** hai mẫu cài có logo riêng trên thanh trên và biểu tượng tab; trang đăng nhập mang
  tên org; mẫu `dien-mat-troi` ẩn nhóm "Mẫu thử" của lõi (`sample_menu: false`) ([ADR 0058](docs/adr/0058-two-installs-and-install-presets.md)).
- Trang đăng nhập bằng tiếng Việt, mang logo, màu và tên org của bản cài thay cho giao diện tiếng Anh của Keycloak;
  bản cài đã có chạy lại `make seed` ([ADR 0076](docs/adr/0076-branded-vietnamese-login-page.md)).
- Trợ lý soạn bản nháp cấu hình gói cho quản trị đơn vị (`POST /v1/assistant/package-drafts`): gõ nhu cầu, nhận
  `app.yaml` và cấu hình component đã kiểm theo luật của bộ kiểm gói, kèm lập luận và tệp còn phải viết; còn lỗi sau
  lượt sửa thì nhận phần qua bước kiểm, mục lỗi tách riêng kèm lý do; có nhật ký; không tự cài (ADR 0071).
- Màn hình "Tạo ứng dụng bằng trợ lý" cho quản trị đơn vị, dạng khung chat: trợ lý (tên theo bản cài,
  `assistant_name`, mặc định ClauKi) trả lời bằng lời thường, liệt kê tệp đã tạo kèm lý do chọn; bấm một tệp thì đọc
  trong khung bên phải, tải tệp về; mỗi tin tối đa 2.000 ký tự, các tin trước gửi kèm làm ngữ cảnh; không hiện lỗi kỹ
  thuật (ADR 0071).

### Changed

- Màu mặc định của giao diện Mortise là dải mười sắc từ xanh trời `#62A7EA` tới xanh than `#0C1848`, qua bộ kiểm tương
  phản trên cả ba kiểu nền; bản cài vẫn đổi màu riêng trong `branding.json` (ADR 0063).
- Tên hiển thị của org và đơn vị hư cấu trong demo đổi: "Tỉnh Mẫu" thành "Tỉnh Thanh Lam", ba xã thành
  "Xã Thanh Đông", "Xã Thanh Tây", "Xã Thanh Nam", "Tỉnh Khác" thành "Tỉnh Bạch Vân", công ty thành
  "Công ty Điện mặt trời Lục Nguyên"; khách hàng, điểm lắp và nhà cung cấp trong dữ liệu demo cũng mang tên địa danh
  hư cấu của tỉnh. Mã tenant và tài khoản giữ nguyên. Bản cài đã có chạy lại `make seed` để đổi tên
  tenant; dữ liệu demo đã nạp giữ tên cũ vì `make seed-demo` không ghi đè dòng đã có.

### Fixed

- `make install` chạy lại được trên bản cài cũ để nâng cấp: migration của các gói đã cài chạy trước seed, nên seed
  không còn dừng vì quyền Hasura của bảng gói mới thêm mà chưa có trong CSDL.

## [1.0.0] - 2026-11-28

Bản 1.0: nền tảng ghép thành phần. Org tự bật tắt gói và chỉnh trang trên giao diện trong phạm vi gói đã khai; một
máy chạy được hai org với hai bộ gói khác nhau.

- **Tự cấu hình trên giao diện:** trang "Ứng dụng" bật, tắt gói cho cả org; chế độ "Chỉnh sửa" đổi nhãn, ẩn hiện,
  thứ tự, kiểu trình bày, khối và ngưỡng thẻ số, lưu vào lớp ghi đè giữ được khi cài lại gói; trường tùy chỉnh do
  quản trị org định nghĩa, CSDL kiểm kiểu và bắt buộc.
- **Thành phần:** trang gồm khối có kiểu trình bày, khối trong chi tiết một dòng lọc theo dòng đó; danh mục có kiểu
  Kanban và Lịch, sửa và thêm dòng tại chỗ, nạp dòng con từ Excel; biến giao diện theo bản cài; bản đồ có nền
  OpenStreetMap tự lưu trữ.
- **Gói:** gói Kho dùng chung (phiếu nhập, xuất, tồn kho tính trong CSDL); gói vận hành hiện trường `field-ops`; gói
  cơ sở vật chất xã thêm tin công khai, đăng ký nhận diện tích vượt và niêm phong hồ sơ rà soát.
- **Vận hành:** mẫu cài (`make install PRESET=chinh-quyen|dien-mat-troi`) và hai bản cài trên một máy; trình cài gói
  dùng chung bộ kiểm với `make check-fast`; `make assistant-eval` đo trợ lý hỏi văn bản.

Nâng cấp từ 0.1.0: mục menu `component: documents` trong `app.yaml` không còn dùng được, khai tài liệu đính kèm bằng
`detail.documents` của danh mục; `.env` tạo trước bản này còn khóa S3 `change-me`, cần đổi tay (mục Fixed).

### Added

- Khối trong chi tiết một dòng của danh mục: bản đồ, bảng điều hành, danh sách, hồ sơ chỉ hiện dữ liệu của dòng đang
  xem; tên điểm trên bản đồ và dòng bảng điều hành mở chi tiết dòng
  ([ADR 0068](docs/adr/0068-blocks-in-record-detail.md)).
- Truy vết phân tán, mặc định tắt: `MORTISE_TRACING=on` cùng `make obs-up` cho xem trong Grafana từng chặng của một
  yêu cầu qua cổng tới dịch vụ tự viết, Flowable, Scorpio, CSDL (Jaeger, không lưu chuỗi truy vấn hay header;
  [ADR 0038](docs/adr/0038-distributed-tracing.md)).
- `make deps-check`: kiểm image và thư viện được ghim đúng phiên bản, giấy phép nằm trong danh sách cho phép, báo bản
  mới mà không tự nâng cấp; `make check-fast` chặn ghim hay giấy phép sai; workflow hằng tuần đăng báo cáo vào issue
  theo dõi (đã cấu hình, chưa chạy) ([ADR 0039](docs/adr/0039-dependency-check-script.md)). Image Python của các
  dịch vụ tự viết ghim `3.13.18`, công cụ kiểm chạy qua `uvx` ghim phiên bản.
- Chính sách đăng nhập theo tenant: `make tenant-login TENANT=<tenant> POLICY=otp|default` bắt mọi tài khoản của một
  tenant nhập OTP hoặc bỏ yêu cầu đó; tenant demo `tinh-khac` bắt buộc OTP, có thêm `user.k` (ADR 0040).
- Giấy tờ đính kèm trên màn hình chi tiết của danh mục: xem, tải về, đính kèm tệp qua API tệp của lõi; tệp nhiễm mã độc
  bị từ chối bằng lời báo tiếng Việt. Gói cơ sở vật chất xã đính kèm giấy tờ vào cơ sở
  ([ADR 0041](docs/adr/0041-documents-on-catalog-records.md)).
- Đăng nhập bằng Passkey cho tenant được bật (`make tenant-login TENANT=<tenant> POLICY=passkey`): nút "Thêm Passkey"
  trên giao diện, trang đăng nhập có lựa chọn Passkey thay mật khẩu, ai phải nhập OTP vẫn nhập; tenant demo `xa-c`
  (ADR 0042).
- Giao diện dùng chung một bộ cỡ chữ, khoảng cách, màu đạt tương phản WCAG AA (màu chính mặc định đổi sang xanh
  dương); tên, logo, màu theo bản cài trong `branding.json`, ghi đè bằng `MORTISE_BRANDING_DIR` không cần dựng lại
  image ([ADR 0043](docs/adr/0043-design-tokens-and-install-branding.md)).
- Menu bên chia nhóm theo gói, mỗi mục có biểu tượng, nhóm mẫu thử của lõi thu gọn ở cuối; thanh trên ghi đơn vị và
  người dùng; dùng được trên điện thoại. Bản cài cũ chạy `make seed` và cài lại các gói để menu có tên nhóm và biểu
  tượng ([ADR 0044](docs/adr/0044-menu-groups-and-icons.md)).
- Danh mục có nhãn trạng thái màu theo `tone` của gói, công tắc Bảng/Thẻ và trang chi tiết dạng lưới ô; trường biểu
  mẫu có dòng gợi ý `help` ([ADR 0050](docs/adr/0050-catalog-tones-cards-form-help.md)).
- Danh sách của thành phần danh mục xuất được ra CSV, Excel và PDF: mọi dòng khớp tìm, lọc đang xem, bằng quyền của
  người xuất, đầu tệp ghi nguồn, đơn vị, thời điểm và người xuất ([ADR 0052](docs/adr/0052-catalog-export.md)).
- Hồ sơ của quy trình khai niêm phong được băm khi kết thúc; `/instances/{id}`, `/cases/{id}` trả mã băm và thời điểm,
  `make seal-verify` báo hồ sơ bị sửa lén; lõi ghi hạn của bước chờ hẹn giờ ([ADR
  0053](docs/adr/0053-case-seals-and-timer-deadlines.md)).
- Trường tùy chỉnh (phần CSDL và API): quản trị org định nghĩa trường chữ, số, ngày, lựa chọn cho bảng của gói; CSDL
  từ chối khóa lạ, sai kiểu, thiếu trường bắt buộc ([ADR 0059](docs/adr/0059-custom-fields.md)).
- Quản trị org đổi nhãn, ẩn hiện, thứ tự cột, trường, khối và ngưỡng thẻ số cho cả org; cài lại gói vẫn giữ, xóa phần
  chỉnh là về mặc định ([ADR 0060](docs/adr/0060-config-overrides.md)).
- Trang "Ứng dụng" cho quản trị org: bật, tắt từng gói cho cả org bằng một nút; tắt thì menu, trang chủ và khối của
  gói ẩn ở mọi đơn vị, dữ liệu giữ nguyên; gói đang được gói khác cần thì không tắt được ([ADR
  0065](docs/adr/0065-package-on-off.md)).
- Trang gồm khối: gói khai khối và trang trong `app.yaml`, mỗi thành phần có kiểu trình bày; trang Tổng quan của gói
  cơ sở vật chất xã ([ADR 0061](docs/adr/0061-block-composition.md)).
- Danh mục có thêm kiểu Kanban (cột theo trường trạng thái, chuyển thẻ bằng kéo thả hay nút "Chuyển sang", có so phiên
  bản) và Lịch (tháng, tuần theo trường ngày); gói cơ sở vật chất xã dùng cả hai ([ADR
  0066](docs/adr/0066-catalog-kanban-and-calendar.md)).
- Bộ biến giao diện theo bản cài trong `branding.json`: màu phụ, bo góc, phông, nền trang; màu tự khai bằng mười sắc
  độ, tệp dưới AA bị bỏ ([ADR 0063](docs/adr/0063-install-theme-tokens.md)).
- Gói vận hành hiện trường `field-ops`: khách hàng, điểm lắp đặt trên bản đồ, thiết bị, phiếu công việc có ảnh và biên
  bản, nghiệm thu do người khác xác nhận, sản lượng thấp mở hồ sơ sửa chữa, bảng điều hành; hàm
  `platform.row_version_attach` ([ADR 0067](docs/adr/0067-field-operations-package.md)).
- Bảng con của danh mục có nút "Nạp từ tệp": tải tệp mẫu .xlsx, chọn tệp Excel hay CSV, xem trước lỗi theo dòng và cột
  rồi thêm mọi dòng trong một lần; gói xã nạp phòng vào một tòa ([ADR
  0064](docs/adr/0064-import-child-rows-from-file.md)).
- `make assistant-eval` đo trợ lý hỏi văn bản trên bộ câu hỏi có đáp án của gói: trích đúng, từ chối đúng, độ trễ;
  lượt đầu 2026-11-28 ghi ở [docs/assistant-eval.md](docs/assistant-eval.md).
- Chạy hai bản cài độc lập trên một máy (tên dự án, cổng, tên máy trong `.env`) và dựng một org bằng `make install
  PRESET=chinh-quyen|dien-mat-troi` ([ADR 0058](docs/adr/0058-two-installs-and-install-presets.md)).
- Gói cơ sở vật chất xã: hồ sơ rà soát sang bước công khai thì sinh tin công khai; xã cùng tỉnh xem "Tin công khai" và
  đăng ký nhận phần diện tích vượt trong hạn (sau hạn CSDL từ chối); ở bước trình, người trình chọn đơn vị nhận từ
  danh sách xếp theo thứ tự ưu tiên thay vì gõ tay ([ADR 0069](docs/adr/0069-public-notices-and-receive-requests.md)).
- Chế độ "Chỉnh sửa" trên trang cho quản trị org: đổi nhãn, ẩn hiện, thứ tự, kiểu, thêm gỡ khối gói đã khai, ngưỡng
  của thẻ số; hoàn tác trước khi lưu, "Về mặc định" xóa phần đã chỉnh ([ADR
  0070](docs/adr/0070-in-page-edit-mode.md)).
- Trường tùy chỉnh trên giao diện: quản trị org thêm, sửa, xóa trường ở phần "Trường tùy chỉnh" trong chế độ Chỉnh sửa
  của danh mục; danh sách, chi tiết, biểu mẫu và tệp xuất đọc, ghi giá trị; CSDL từ chối giá trị sai kiểu kèm lý do
  ([ADR 0059](docs/adr/0059-custom-fields.md)).

### Changed

- Bảng điều hành: số chính nổi bật ở khối chính, cách tính và nguồn thu gọn trong "Xem cách tính", biểu đồ ghi số trên
  từng thanh, số 0 vẫn hiện; mô tả khối bằng lời người xem, `make check-fast` chặn tên bảng, cột trong chữ người xem
  thấy ([ADR 0045](docs/adr/0045-readable-dashboard.md)).
- Mọi trang báo đang tải, rỗng, lỗi cùng một kiểu bằng lời tiếng Việt kèm cách sửa và nút Thử lại; lý do do máy chủ
  viết (ví dụ quy tắc người lập không tự duyệt, tệp chứa mã độc) giữ nguyên, chi tiết kỹ thuật thu gọn ([ADR
  0046](docs/adr/0046-shared-ui-states.md)).
- Các trang dùng chung đầu trang, nhãn trạng thái, định dạng ngày giờ; bảng cuộn ngang được trên điện thoại, nút việc
  chính nổi bật; câu truy vấn của trợ lý dữ liệu nằm sau nút "Xem câu truy vấn" ([ADR
  0047](docs/adr/0047-page-header-status-badge-formatting.md)).
- Giao diện kiểu Bento dịu: nền xám nhạt, thẻ viền mảnh bo 12px, ô nhập viền rõ, liên kết gạch chân, phông Be Vietnam
  Pro đóng gói cùng giao diện; nhãn trạng thái dùng một bộ nghĩa màu chung ([ADR
  0048](docs/adr/0048-bento-tokens-status-tones-font.md)).
- Bảng điều hành xếp lưới bốn cột theo thứ tự khai; khối chính có vòng đo phần trăm do gói tính, thẻ số có màu và chữ
  mức độ theo ngưỡng của gói, biểu đồ có trần ([ADR 0049](docs/adr/0049-bento-dashboard.md)).
- Trang chủ sau khi đăng nhập: một ô lối tắt cho mỗi gói và việc đang chờ dạng liên kết; menu có "Trang chủ" đầu nhóm
  "Chung" ([ADR 0051](docs/adr/0051-home-page.md)).
- Gói cơ sở vật chất xã có mục "Hỏi văn bản": trả lời về rà soát trụ sở bằng câu trích nguyên văn Điều 3 NĐ 155/2025
  và Điều 3a, 3b do NĐ 369/2026 bổ sung; khoản đã sửa hay bãi bỏ không được trích ([ADR
  0021](docs/adr/0021-document-assistant.md)).
- Sửa cơ sở, tòa, phòng và thêm tòa, phòng ngay trên màn hình danh mục; hai người sửa cùng lúc thì người lưu sau được
  báo, không ghi đè ([ADR 0054](docs/adr/0054-edit-and-add-child-from-catalog.md)).
- Bản đồ có nền OpenStreetMap tự lưu trữ (`make basemap`), mặc định không chữ, luôn ghi nguồn ODbL; chưa có tệp nền
  thì nền trơn ([ADR 0056](docs/adr/0056-self-hosted-osm-basemap.md)).
- Bản đồ trụ sở demo: ranh giới, tên ba xã tự vẽ trên nền bản đồ, trụ sở nằm trong ranh giới, ghi rõ là hư cấu ([ADR
  0020](docs/adr/0020-facility-locations.md)).
- `make app-install` kiểm gói bằng đúng bộ kiểm của `make check-fast` (`scripts/contracts.sh package`) và dừng trước
  khi đụng CSDL nếu cấu hình sai; `make app-check APP=<gói>` chỉ kiểm.
- Gói kho vật tư xã thành gói Kho dùng chung: phiếu nhập, phiếu xuất, tồn kho tính trong CSDL, CSDL chặn xuất quá tồn;
  có dữ liệu demo cho doanh nghiệp ([ADR 0062](docs/adr/0062-shared-warehouse-package.md)).

### Removed

- `component: documents` không còn là giá trị của mục menu trong `app.yaml`: tài liệu đính kèm là một phần của màn
  hình chi tiết danh mục, không có trang menu riêng (ADR 0041). Nâng cấp: gói đã khai mục menu `component: documents`
  chuyển cấu hình đó vào `detail.documents` của cấu hình danh mục.

### Fixed

- Cổng trả lỗi 429 (vượt giới hạn tần suất) của mọi API dưới `/v1` dạng JSON `{"error": "..."}` như lỗi 401,
  thay vì trang HTML; header `X-RateLimit-*` vẫn giữ.
- Chữ gợi ý trong ô nhập đạt tương phản AA; hộp thoại không còn tạo vùng banner thứ hai; menu gập trên điện thoại
  không còn nhận Tab. `make e2e` chặn lỗi trợ năng mức nghiêm trọng trên các trang của kịch bản demo và có bài đi kịch
  bản bằng bàn phím.
- Nút bỏ tệp đã chọn ở ô chọn tệp (đính kèm giấy tờ, nạp từ tệp) có tên cho trình đọc màn hình.
- `make env` lấy đủ mọi biến của `.env.example`: trước đây biến có chữ số trong tên (`S3_PORT`, `S3_ACCESS_KEY`,
  `S3_SECRET_KEY`) bị chép nguyên giá trị mẫu, nên khóa S3 của `.env` tạo trước bản này vẫn là `change-me` và cần đổi
  tay.

## [0.1.0] - 2026-11-25

Bản phát hành đầu tiên: lõi Tầng 1, các thành phần dùng chung Tầng 2 và hai gói minh họa, chạy bằng Docker Compose.

- **Lõi:** đăng nhập một lần (Keycloak) với OTP cho người duyệt; một cổng API (APISIX); API dữ liệu GraphQL
  (Hasura) cách ly theo tenant; quy trình BPMN (Flowable sau workflow-api) có quy tắc người lập không tự duyệt, bảng
  phân cấp thẩm quyền và tenant cha duyệt bước được phân cấp; tệp có quét mã độc; dữ liệu thiết bị qua MQTT và NGSI-LD,
  số đo vượt ngưỡng tự mở hồ sơ; nhật ký thay đổi có chuỗi băm và kho lạnh.
- **Vận hành:** sao lưu, khôi phục và diễn tập trên máy trắng; dịch vụ tự dựng lại khi tiến trình thoát; giám sát
  (Prometheus, Loki, Grafana) trong profile riêng; phát hành theo tag, máy chủ tự kéo bản mới.
- **Thành phần dùng chung:** giao diện web với menu theo gói, danh mục, biểu mẫu, bảng việc, theo dõi hồ sơ, bản đồ,
  bảng điều hành; trợ lý hỏi văn bản và hỏi dữ liệu (câu GraphQL chỉ đọc qua guard, mô hình tại chỗ hay qua API).
- **Gói minh họa:** `facilities-commune` (cơ sở vật chất xã: diện tích theo định mức, rà soát, tổng hợp cho tỉnh) và
  `supplies-commune` (kho vật tư xã, chỉ gồm tệp khai báo).

Chạy từ mã nguồn: `make up && make seed && make smoke` (README). Máy chủ chạy image của bản này: `deploy/README.md`.

### Added

- Giám sát trong profile `observability` (ADR 0037): `make obs-up` chạy Prometheus, Loki, Alloy, blackbox và Grafana
  chỉ ở `127.0.0.1:3000` (tài khoản `admin`, mật khẩu `GRAFANA_ADMIN_PASSWORD`) với dashboard "Mortise: tổng quan";
  `make obs-check` kiểm, `make obs-down` dừng mà giữ số liệu và log. APISIX và Keycloak xuất số liệu ở cổng nội bộ.
- Phát hành theo tag (ADR 0036): tag `vX.Y.Z` trên main chạy lại CI, đẩy image tám dịch vụ tự viết lên
  `ghcr.io/clauki-org/mortise-dx/<dịch vụ>:<tag>`, kéo lại không đăng nhập để smoke, rồi tạo GitHub Release kèm gói
  `mortise-dx-<tag>.tar.gz` và `SHA256SUMS`. `MORTISE_NO_BUILD=1` cấm dựng image tại chỗ.
- Máy chủ demo tự kéo Release mới (`deploy/pull-deploy.sh`, systemd timer): sao lưu, dựng, smoke, lỗi thì quay về tag
  trước; CSDL không tự khôi phục (`deploy/README.md`).
- `make heal-check SERVICE=<dịch vụ>` kiểm dịch vụ có tiến trình chính thoát được Docker dựng lại; `make restore-drill
  CONFIRM=yes` diễn tập khôi phục trên máy trắng và đo thời gian từng giai đoạn (`docs/restore-drill.md`).
- Bảng điều hành đọc số hồ sơ và số đo thiết bị (ADR 0035): `GET /v1/workflow/processes/{key}/counts` đếm hồ sơ của
  một quy trình trong tenant, chỉ cho người có vai trò của một bước; nguồn `workflow` và `context` của thành phần bảng
  điều hành. Gói `facilities-commune` có khối hồ sơ rà soát, việc đang chờ và độ ẩm thiết bị.
- Trợ lý hỏi dữ liệu nhận câu hỏi gõ tự do (ADR 0034, `POST /v1/assistant/data-questions`): mô hình viết câu GraphQL
  chỉ đọc từ mô tả bảng, cột, không thấy dòng dữ liệu; câu qua cùng guard với câu mẫu, bị từ chối thì viết lại một
  lần, rồi chạy bằng token người hỏi.
- Thành phần theo dõi hồ sơ `cases` (ADR 0032, `GET /v1/workflow/cases`, `GET /v1/workflow/cases/{id}`): người lập
  thấy hồ sơ mình đã lập, bước đang chờ, các bước đã qua và kết quả, không thấy ý kiến hay danh tính người xử lý.
- Thành phần bảng điều hành (ADR 0033, `contracts/dashboard.schema.json`): thẻ số và biểu đồ cột ngang đọc cột do gói
  tính sẵn qua GraphQL bằng token người xem, mỗi số kèm cách tính và câu truy vấn đã gửi, biểu đồ kèm bảng số liệu.
  Gói `facilities-commune` có "Bảng điều hành" cho xã và tỉnh.
- Thành phần biểu mẫu (ADR 0030, `contracts/form.schema.json`): gói khai trường và danh sách chọn, rồi khởi tạo quy
  trình (Idempotency-Key) hay thêm một dòng vào bảng của gói; `make check-fast` kiểm biểu mẫu với BPMN và quyền Hasura
  của gói.
- Tenant cha hoàn thành bước thuộc thẩm quyền của mình trong hồ sơ tenant con (ADR 0029): với dòng `scope: parent` của
  bảng phân cấp, workflow-api gán bước cho `<tenant cha>/<vai trò>`, luôn cần OTP; các bước khác vẫn 404 với tenant
  cha. Tenant demo `tinh-khac` với `manager.k`.
- Quy trình rà soát của `facilities-commune` có bước "Quyết định của người có thẩm quyền" (`decide`): vai trò lấy từ
  bảng phân cấp của xã, cần OTP; phần vượt trên 1000 m² (ngưỡng minh họa) thì bước thuộc tỉnh.
- Bảng phân cấp thẩm quyền theo tenant (ADR 0028, `core.step_authorities`): bước có `candidateGroups` là
  `${authority_<bước>}` nhận vai trò do workflow-api chọn lúc khởi tạo theo ngưỡng của hồ sơ; quản trị tenant cha
  (`admin.tinh`) sửa bảng của tenant con; gói khai dòng mặc định ở `authorities` của app.yaml.
- Keycloak hỏi OTP người có vai trò `otp_required` của client `mortise-web`; `manager` gộp vai trò này (ADR 0011, bổ
  sung). Tài khoản demo `admin2.a`.
- Trợ lý chọn nhà cung cấp mô hình qua cấu hình (ADR 0021, bổ sung): mặc định Ollama tại chỗ,
  `ASSISTANT_LLM_PROVIDER=openai-compatible` gọi một API tương thích OpenAI; câu trả lời và nhật ký ghi mô hình và nơi
  chạy.
- Trợ lý hỏi dữ liệu (ADR 0027, `POST /v1/assistant/data-queries`): câu mẫu của gói chạy câu GraphQL chỉ đọc bằng
  token người hỏi sau guard trên cây cú pháp (một query, chỉ bảng, cột đã khai, có limit, không introspection); kết
  quả là bảng kèm câu đã chạy, nhật ký ghi câu và số dòng.
- Gói thứ hai `supplies-commune` (kho vật tư xã), chỉ gồm tệp khai báo: kho và vật tư theo xã, đề nghị cấp vật tư cho
  người duyệt của xã, dữ liệu demo hư cấu nạp bằng `make seed-demo`.
- Lập hồ sơ từ một dòng danh mục (ADR 0026): nút `detail.actions` khởi tạo quy trình của gói với biến lấy từ dòng đang
  xem, kèm xác nhận và Idempotency-Key. Gói `facilities-commune` có nút "Lập hồ sơ rà soát".
- Thành phần bản đồ (ADR 0024, `contracts/map.schema.json`): lớp điểm đọc qua GraphQL theo cấu hình của gói, nền trơn
  không tải tile, tô màu theo bậc, chú giải và danh sách điểm. Gói `facilities-commune` có bản đồ trụ sở tô theo phần
  vượt của xã.
- Trợ lý hỏi văn bản (ADR 0021, `POST /v1/assistant/questions`): tìm đoạn bằng token người hỏi, hỏi Qwen3.5 4B qua
  Ollama, chỉ trả lời khi mọi câu trích và con số có trong đoạn đã tìm, không thì từ chối có lý do. Giao diện hiện
  từng câu trích kèm tên văn bản và vị trí.
- Nhật ký câu hỏi của trợ lý (ADR 0021, `platform.assistant_questions`): dịch vụ chỉ được thêm dòng, không ghi được
  thì không trả lời; `tenant_admin` đọc nhật ký của tenant mình.
- Văn bản cho trợ lý (ADR 0021): bộ cài gói nạp mục `knowledge` của app.yaml vào `platform.knowledge_documents` và
  `platform.knowledge_passages`, có nhật ký; mỗi người chỉ đọc bản của tenant mình.
- Profile `ai` (ADR 0021): `make ai-up` chạy Ollama 0.40.16, tải Qwen3.5 4B và dừng nếu trọng số khác digest ghim
  trong `core/ollama/models.txt`.
- Gói chỉ gồm tệp khai báo (ADR 0022): `make check-fast` kiểm gói trong `DECLARATIVE_APPS` không có tệp mã; `make
  seed-demo` nạp `seed/demo.yaml` bằng bộ nạp chung.
- Quy trình rà soát của `facilities-commune`: người lập không tự duyệt; phần vượt trên ngưỡng thì công khai một thời hạn
  rồi trình người có thẩm quyền. Ngưỡng và thời hạn là `settings` của gói, ghi đè bằng `make app-install SETTINGS=...`
  (ADR 0019).
- Tọa độ cơ sở trong `facilities-commune` (ADR 0020): cột `latitude`, `longitude` (WGS 84) có kiểm miền giá trị; view
  `facility_rollup` cho `leader.tinh` thấy trụ sở đang dùng của các xã kèm phần vượt mà không đọc bảng gốc.
- `make archive` xóa đoạn nhật ký đã lưu trữ khỏi CSDL trong cùng giao dịch ghi nhận đoạn; chuỗi băm nối qua phần đã
  xóa, `make audit-verify` và `make cold-verify` kiểm cả phần đó.
- Menu của giao diện dựng từ các gói đã cài; mục của gói mở thành phần danh mục theo cấu hình tại `/apps/<gói>/<mục>`.
- Gói `facilities-commune` mở việc "Kiểm tra kho lưu trữ" khi độ ẩm kho vượt 75% liên tục 5 phút (ngưỡng minh họa);
  `/v1/context/temporal/entities/{id}` đọc lịch sử số đo.
- Luật ngưỡng (`contracts/threshold-rule.schema.json`): số đo vượt ngưỡng liên tục đủ lâu thì iot-bridge mở quy trình
  cho tenant của thiết bị, không mở thêm khi hồ sơ cũ còn mở; gói khai luật ở mục `rules` của app.yaml.
- Tài khoản dịch vụ cho workflow-api (ADR 0017): client `mortise-iot-bridge` (client credentials) chỉ được khởi tạo
  quy trình thay cho tenant ghi ở `X-Mortise-Tenant` (`contracts/service-token-claims.schema.json`).
- Tenant cha (ADR 0016): `core.tenants.parent_id` và vai trò `rollup_reader`; `leader.tinh` của `tinh-mau` thấy diện
  tích tổng hợp của ba xã (view `area_rollup`) mà không đọc được cơ sở, tòa, phòng.
- Phân công cán bộ theo cơ sở trong `facilities-commune` (ADR 0015): cán bộ chỉ thấy và sửa cơ sở được phân công,
  `manager` đọc toàn xã, `tenant_admin` tạo cơ sở và sửa phân công.
- Gói `facilities-commune` tính diện tích được phép và phần vượt tiêu chuẩn, định mức của từng xã theo NĐ 155/2025 sửa
  bởi NĐ 369/2026 (view `area_summary`), mức m² có trích dẫn.
- `make app-install` nạp cả quy trình BPMN, khai báo bước và menu của gói cho mọi xã; `make app-uninstall` xóa chúng,
  kể cả hồ sơ đang chạy.
- `make seed-demo`: dữ liệu demo hư cấu của ba xã cho `facilities-commune`, nạp qua cổng bằng tài khoản từng xã, chạy
  lại không tạo bản trùng.
- Khung giao diện Tầng 2 tại `/` (`platform/web/`, React, Mantine): đăng nhập Authorization Code + PKCE qua Keycloak,
  tự làm mới token; nginx phục vụ kèm Content-Security-Policy; `make web-check`.
- Trang "Việc của tôi": việc đang chờ người đăng nhập, gần hạn đứng đầu, lọc theo hạn, hiện tên hồ sơ, người gửi và
  hạn. Màn hình xử lý một việc hiện thông tin hồ sơ, biểu mẫu và nút quyết định theo khai báo của bước.
- Thành phần danh mục (ADR 0013, `contracts/catalog.schema.json`): danh sách có tìm, lọc, sắp xếp, phân trang và chi
  tiết có đối tượng con nhiều cấp theo cấu hình của gói; gói `facilities-commune` khai danh mục cơ sở → tòa → phòng.
- Khai báo bước của quy trình (`contracts/workflow.schema.json`, bảng `platform.workflow_steps`): biểu mẫu, nút quyết
  định và hồ sơ liên quan của từng bước; `make check-fast` kiểm mọi userTask có khai báo.
- Task của API quy trình có `process`, `step`, `due`; khởi tạo quy trình nhận `Idempotency-Key`, gửi lặp không tạo quy
  trình thứ hai.
- Gói Tầng 3 đầu tiên `apps/facilities-commune`: bảng cơ sở → tòa → phòng theo tenant, có nhật ký; `make app-install`,
  `make app-uninstall CONFIRM=yes`, `make app-status`, `make app-smoke`. Gỡ gói thì lõi vẫn qua smoke.
- Hợp đồng API giữa các tầng trong `contracts/` (ADR 0008): JSON Schema cho claim token và `app.yaml`, OpenAPI của
  workflow-api; `make check-fast` báo lỗi khi lệch, `make smoke` kiểm token thật.
- Lược đồ CSDL của lõi quản lý bằng migration dbmate: `make up` áp migration chưa chạy; `make migrate-new`, `make
  migrate-status`.
- Đăng nhập hai bước cho người duyệt (ADR 0011): vai trò `manager` nhập mã OTP, token có claim `amr`, workflow-api từ
  chối duyệt khi token không có bước OTP; `make otp` cho tài khoản demo.
- Nhật ký thay đổi `core.audit_log` (ADR 0009): ai sửa gì, lúc nào, trước và sau; chuỗi băm phát hiện sửa lén, `make
  audit-verify` chỉ ra chỗ bị sửa, `make restore` đối chiếu băm cuối trong bản sao lưu.
- Kho lạnh cho nhật ký (ADR 0014): `make archive BEFORE=<ngày>` xuất dòng cũ sang Parquet trên SeaweedFS có kiểm băm
  từng dòng; `make cold-query SQL=…` truy vấn gộp bằng DuckDB.
- API tệp `/v1/files` (files-api trước SeaweedFS): tải lên, xem, tải xuống theo tenant; giới hạn cỡ, băm SHA-256,
  thông tin tệp trong `core.files`.
- Quét mã độc tệp tải lên bằng ClamAV trước khi lưu (ADR 0010): tệp nhiễm trả 422 kèm tên mẫu nhận diện và không được
  lưu; chưa quét được thì 503.
- Dữ liệu thiết bị theo NGSI-LD (ADR 0012): Scorpio với CSDL PostGIS riêng, đọc qua `/v1/context` (context-api) chỉ
  thấy thiết bị của đơn vị mình.
- Nhận số đo qua MQTT (ADR 0012): Mosquitto trong mạng riêng `ot`, mỗi thiết bị một tài khoản chỉ gửi vào chủ đề của
  mình (`make device-add`, `make device-remove`); `iot-bridge` ghi vào Scorpio theo tenant của chủ đề.
- Bộ giả lập thiết bị demo (`devices/simulator`, `make simulate`): gửi nhiệt độ, độ ẩm, có người, điện năng qua MQTT;
  `--set` ép một số đo để thử vượt ngưỡng.
- `make e2e`: kịch bản demo trên trình duyệt thật qua cổng (Playwright).
- `make backup` và `make restore`: sao lưu PostgreSQL (gồm CSDL của Scorpio), SeaweedFS và `.env` kèm checksum; khôi
  phục ghi đè có xác nhận.
- Workflow BPMN tại `/v1/workflow/*` (ADR 0004): Flowable đứng sau `workflow-api`, cách ly tenant, chỉ vai trò ứng
  viên được hoàn thành task, quy tắc người lập không tự duyệt; `make test` chạy kiểm thử đơn vị.
- Lõi Tầng 1 chạy bằng Docker Compose: PostgreSQL + pgvector, Keycloak, APISIX (standalone), Hasura CE, SeaweedFS;
  `make up` chờ tới khi cổng đã nạp xong tuyến đường.
- Cổng APISIX chặn yêu cầu không token hoặc token giả, chặn console quản trị Keycloak, giới hạn tần suất API theo
  token (không theo IP, để người dùng sau cùng một NAT không chặn lẫn nhau).
- Tenant demo cách ly dữ liệu bằng claim `tenant` và quyền Hasura theo dòng.
- `make up`, `make seed`, `make smoke` (kiểm tra đầu-cuối); `make env` tự thêm biến mới từ `.env.example` vào `.env`
  đã có.
- Tài liệu API của lõi (`docs/api.md`) và tài liệu công cụ (`docs/tools.md`).
- Giấy phép Apache-2.0 và header SPDX cho mọi tệp, kiểm bằng `make check-fast`; hook pre-push qua `make hooks`.
- Quy tắc làm việc (`AGENTS.md`), hướng dẫn đóng góp, quy tắc ứng xử, chính sách bảo mật, mẫu issue và pull request;
  ADR 0001–0003 về quy ước, thành phần lõi và bố cục ba tầng.

### Changed

- Tenant demo là ba xã của "Tỉnh Mẫu" (hư cấu): `xa-a`, `xa-b`, `xa-c`, thay cho `xuong-a`, `xuong-b`.
- Quyền dữ liệu của Hasura khai báo trong repo (`core/hasura/`, `platform/schema/hasura/`): `make seed` ghi đè quyền
  bị sửa sai, `make smoke` báo lệch, `make check-fast` báo quyền không lọc theo tenant.
- Cổng chỉ mở các đường đăng nhập OIDC của realm `mortise`; console quản trị, realm `master` và trang tài khoản của
  Keycloak trả 403 (ADR 0007).
- Client giao diện `mortise-web` chỉ còn Authorization Code + PKCE, không nhận mật khẩu trực tiếp; kiểm thử dùng
  client `mortise-test`.
- Định danh kỹ thuật đổi từ `dxos` sang `mortise`: realm, client, CSDL, project compose, biến `MORTISE_PUBLIC_URL` và
  `MORTISE_BIND`.
- Quy trình mẫu của lõi chuyển sang `core/workflow/fixtures/`, chỉ dùng để kiểm thử lõi.

### Fixed

- Nội dung của một bước chỉ do người làm bước đó ghi (ADR 0031): workflow-api trả 400 khi người lập hay người làm bước
  khác gửi trường của một bước; trước đây người lập gửi sẵn được `decision` của bước quyết định.
- Người lập không đặt sẵn được quyết định của người duyệt (ADR 0025): workflow-api trả 400 khi biến khởi tạo trùng
  biến dùng trong điều kiện rẽ nhánh sau một bước người làm, ví dụ `approved`.
- `make backup` dừng các dịch vụ ghi dữ liệu trong lúc sao lưu; trước đây tệp tải lên giữa chừng thành đối tượng không
  có dòng `core.files`. `make restore` kiểm `core.files` khớp kho tệp (`make files-verify`).
- `make restore` dừng cả files-api trong lúc nạp dữ liệu, để không có tệp ghi xen vào dữ liệu đang bị ghi đè.
- Cổng trả lỗi 401 của `/v1/graphql` và `/v1/workflow/*` dạng JSON `{"error": "..."}` như hợp đồng, thay vì trang
  HTML.
- API quy trình trả 422 khi thân request có khóa ngoài `variables`, thay vì bỏ qua khóa đó và rẽ sang nhánh mặc định.
- Flowable không còn tự deploy các quy trình minh họa của image `flowable-rest`.

[Unreleased]: https://github.com/clauki-org/mortise-dx/compare/v1.3.0...HEAD
[1.3.0]: https://github.com/clauki-org/mortise-dx/compare/v1.2.2...v1.3.0
[1.2.2]: https://github.com/clauki-org/mortise-dx/compare/v1.2.1...v1.2.2
[1.2.1]: https://github.com/clauki-org/mortise-dx/compare/v1.1.0...v1.2.1
[1.1.0]: https://github.com/clauki-org/mortise-dx/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/clauki-org/mortise-dx/compare/v0.1.0...v1.0.0
[0.1.0]: https://github.com/clauki-org/mortise-dx/releases/tag/v0.1.0
