<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0103. Mẫu văn bản báo cáo do gói khai, số đọc bằng token người xuất, PDF dựng trên trình duyệt

- Trạng thái: Đề xuất
- Ngày: 2026-12-02

## Bối cảnh

Cán bộ xã phải gửi báo cáo bằng văn bản lên cấp trên: phần đầu có tên đơn vị, quốc hiệu, tiêu ngữ, số, nơi và ngày
ban hành; tên loại và trích yếu; "Kính gửi"; các đoạn có số liệu; bảng; chỗ ký và "Nơi nhận". Số liệu đã có trên bảng
điều hành (ADR 0033), nhưng người dùng phải chép tay sang tệp Word, dễ sai và không ai đối chiếu được số trên giấy với
CSDL. Ràng buộc:

- Số phải đúng quyền của người xuất: cán bộ xã Thanh Tây không được thấy số của xã Thanh Đông. Không thêm dịch vụ mới,
  không dùng admin secret của Hasura.
- Thiếu số thì không được ra văn bản: một báo cáo trình ký với ô trống là báo cáo sai.
- `platform/` không có chữ của lĩnh vực nào; câu chữ của báo cáo thuộc về gói.

Các cách đã xét:

- **Dựng PDF trên máy chủ** (dịch vụ mới đọc CSDL, hay workflow-api). Phải dựng lại quyền của Hasura ở chỗ khác, hoặc
  gọi Hasura thay người dùng. Thêm một dịch vụ cho một việc mà trình duyệt đã làm được với danh mục (ADR 0052). Loại.
- **Mẫu là tệp Word có chỗ điền.** Cần thư viện đọc, ghi .docx; mẫu không kiểm được bằng schema; người viết gói không
  sửa được bằng tay trong một pull request. Loại.
- **Mẫu là YAML trong gói, trình duyệt đọc số bằng token người xuất, dựng PDF bằng pdfmake đã có.** Chọn.

## Quyết định

- **Thành phần mới `report`**, gắn vào `app.yaml` như mọi thành phần: một mục menu (`component: report`) trỏ tới một tệp
  mẫu. Chọn mục menu, không chọn nút trên khối hay trang, vì báo cáo là một màn hình riêng có ô nhập, bản xem trước và
  nút tải; mục menu đã có sẵn `roles`, `on_menu`, chế độ Chỉnh sửa, bộ cài và bước kiểm theo thành phần. Gói muốn mở
  báo cáo từ trang khác thì đặt mục ngoài menu (`on_menu: false`) và trỏ liên kết tới nó.
- **Mẫu** (`contracts/report.schema.json`): `issuer_above`, `number_suffix`, `place`, `kind`, `subject`, `recipients`,
  `sources`, `body` (đoạn văn và bảng), `signature`, `copies`. Tên đơn vị không khai trong mẫu mà đọc từ đơn vị của
  người xuất (`core_tenants` với vai trò `user`, chỉ trả đúng đơn vị trong token), để mọi xã dùng chung một mẫu.
- **Nguồn**: mỗi nguồn là một bảng hay view của chính gói, các cột, một điều kiện `where` tùy chọn, thứ tự, vai trò
  (mặc định `user`). `rows: one` cho chỗ điền `{nguồn.cột}` trong đoạn văn, phải trả đúng một dòng; `rows: many` cho
  bảng. Lọc theo đơn vị là việc của quyền Hasura, không phải của mẫu.
- **Không tính số trên trình duyệt**, như bảng điều hành (ADR 0033). Số của từng cơ sở trong mẫu đầu tiên là computed
  field `clear_area_m2` của bảng `facilities` (hàm SQL trong migration của gói), nên dòng nào hiện vẫn do quyền đọc của
  bảng đó quyết định.
- **Không ra PDF khi thiếu số**: nguồn lỗi, nguồn một dòng trả không đúng một dòng, ô của chỗ điền trống, nguồn nhiều
  dòng vượt `limit` đều thành lời báo nêu nguồn và lý do; trang không có bản xem trước và không có nút "Tải PDF". Bảng
  không có dòng nào thì in câu `empty` của mẫu: một cán bộ chưa được phân công cơ sở nào vẫn lập được báo cáo.
- **Bản xem trước và PDF dựng từ cùng một văn bản đã điền** (`platform/web/src/report.ts`); "Tải PDF" không đọc lại
  nguồn, nên số trên giấy đúng bằng số trên màn hình.
- **Số và ô người xuất điền**: số có kiểu số viết theo kiểu Việt Nam (1.000; 12,5); chữ giữ nguyên, kể cả mã toàn
  chữ số. Số văn bản và nơi ban hành để trống được (PDF để chỗ trống, hàng chấm) cho văn thư điền khi vào sổ; ngày
  ban hành bắt buộc, ngày dưới 10 và tháng 1, 2 có số 0 ở trước.
- **Thể thức gần với văn bản hành chính, không khẳng định đúng hoàn toàn**: A4 đứng, lề trên, dưới 20 mm, trái 30 mm,
  phải 15 mm; nội dung cỡ 14, phần đầu cỡ 12 tới 13; tên đơn vị in hoa đậm bên trái, quốc hiệu và tiêu ngữ bên phải,
  nơi và ngày in nghiêng; chỗ ký bên phải, "Nơi nhận" bên trái.
- **Phông Be Vietnam Pro** (OFL-1.1, đã đóng gói cùng giao diện, ADR 0048), không phải Times New Roman mà văn bản
  hành chính thường dùng: Times New Roman không có giấy phép cho phép đóng gói, còn phông tương đương có giấy phép mở
  thì phải thêm một gói phông mới. `@fontsource` chỉ có tệp theo từng tập chữ (Latin, Latin mở rộng, tiếng Việt) mà
  pdfmake vẽ mỗi đoạn chữ bằng một phông, nên mỗi tập là một họ phông trong pdfmake và chữ được chia đoạn theo tập chứa
  nó (`reportFont.ts`), sau khi chuẩn hóa NFC. Tệp phông tải cùng origin khi bấm "Tải PDF" (CSP không cho `data:`).
- **Kiểm trong `make check-fast`**: schema của mẫu; `scripts/check-report-config.py` kiểm nguồn đọc bảng trong quyền
  Hasura của gói, vai trò của nguồn đọc được mọi cột (kể cả computed field), mỗi chỗ điền trỏ tới nguồn một dòng đã
  khai và cột nguồn đó đọc, mỗi bảng trỏ tới nguồn nhiều dòng; `scripts/test_check_report.py` giữ các luật đó.
- **Không có trong quyết định này**: xuất Word (.docx), ký số, lưu bản đã xuất hay cấp số văn bản trên máy chủ, chọn
  kỳ báo cáo, ảnh và chữ ký ảnh.

## Hệ quả

- Gói thêm một báo cáo bằng một tệp YAML và một mục menu; số đúng quyền người xuất mà không thêm dịch vụ hay quyền.
- Mẫu đầu tiên: "Báo cáo rà soát diện tích nhà làm việc" của `facilities-commune`, số của xã từ view `area_summary`,
  bảng từng cơ sở đang dùng từ `facilities` kèm `clear_area_m2`. Cán bộ chỉ thấy cơ sở mình được phân công trong bảng,
  còn số ở đoạn văn tính cho cả xã; mẫu ghi rõ câu đó ngay dưới bảng.
- Bản bố cục PDF chỉ gần đúng thể thức; đơn vị cần đúng từng chi tiết vẫn phải sửa trên tệp khác. Xuất Word để sửa
  tiếp là việc sau, cần một quyết định riêng.
- Nâng `@fontsource/be-vietnam-pro` thì so lại khoảng mã trong `reportFont.ts`; kiểm thử `reportPdf.test.ts` báo chữ
  tiếng Việt rơi ra ngoài mọi tập.
- Bản cài đã có gói chạy `make app-install APP=facilities-commune` để áp migration và computed field mới.
