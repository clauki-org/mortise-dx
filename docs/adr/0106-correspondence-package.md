<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0106. Gói Công văn: sổ văn bản đến, đi ghép từ thành phần đã có

- Trạng thái: Chấp nhận
- Ngày: 2026-12-02

## Bối cảnh

Mọi org trong hai mẫu cài đều nhận và gửi văn bản: xã nhận văn bản của tỉnh, công ty nhận văn bản của đơn vị điều độ.
Ba gói văn phòng ([ADR 0074](0074-general-office-packages.md)) chưa có sổ văn bản đến, đi. Gói mới phải là gói khai
báo (`DECLARATIVE_APPS`, [ADR 0022](0022-declarative-packages.md)): không hàm, không trigger, BPMN chỉ có userTask, và
chỉ dùng năng lực nền tảng đã có.

Với cơ quan nhà nước và doanh nghiệp nhà nước, Nghị định 30/2020/NĐ-CP về công tác văn thư (bản đăng trên
vanban.chinhphu.vn) quy định: số văn bản đi lấy liên tiếp trong năm, từ 01 ngày 01 tháng 01 (Điều 15 khoản 1); số đến
lấy liên tiếp theo thứ tự tiếp nhận trong năm (Điều 22 khoản 2); người có thẩm quyền ghi ý kiến chỉ đạo, đơn vị hoặc
người nhận và thời hạn giải quyết (Điều 23 khoản 4); ký hiệu gồm chữ viết tắt tên loại và tên cơ quan, riêng công văn
gồm chữ viết tắt tên cơ quan và đơn vị soạn thảo hoặc lĩnh vực (Phụ lục I Phần I Mục II khoản 3); chữ viết tắt tên
loại ở Phụ lục III. Gói theo cấu trúc đó nhưng không gắn với ngành nào: doanh nghiệp tư nhân đặt chữ viết tắt của mình.

Những ràng buộc rút ra khi đọc nền tảng:

- Cấp số tự động cần hàm hay trigger. Số tính bằng thứ tự dòng trong view đổi khi có dòng bị xóa.
- Quy trình không ghi được vào bảng của gói, nên trạng thái xử lý nằm ở hồ sơ của workflow-api, không ở cột của sổ.
- Trong repo, biểu thức ở `candidateGroups` chỉ có `${authority_*}` do lõi đặt; biến khác ở đó chưa có ai dùng và
  chưa có kiểm thử, nên gói không dùng.
- Trường chọn của một bước (`sources`) chỉ đọc dòng gắn với hồ sơ (cột `case`), và giao diện chưa có ô chọn người dùng.
  Chọn một người cụ thể làm người xử lý vì vậy chưa làm được.

## Quyết định

Gói `correspondence` "Công văn", sáu bảng trong lược đồ `app_correspondence`:

- `settings` (mỗi tenant một dòng, chữ viết tắt tên đơn vị) và `doc_types` (loại văn bản, chữ viết tắt tên loại; công
  văn để trống), quản trị đơn vị sửa. Dữ liệu demo của mỗi mẫu cài nạp chữ của org đó, gói không viết tên đơn vị nào.
- `incoming`: số đến, ngày đến, nơi gửi, số và ký hiệu, ngày văn bản, loại, trích yếu. Văn thư (`user`) vào sổ và sửa
  dòng của mình. Số đến do văn thư gõ; chỉ mục duy nhất `(tenant, năm của ngày đến, số đến)` chặn trùng.
- `outgoing`: loại, đơn vị soạn thảo, trích yếu, nơi nhận, trạng thái, số, ngày ban hành, người ký. Người lập (`user`)
  soạn bản nháp của mình. Phát hành là quyền sửa của `manager`: chỉ ghi số, ngày, trạng thái, `filter` loại bản nháp do
  chính người gọi lập, `set` ghi người ký từ token. CSDL chặn lại bằng `CHECK (signer_id <> created_by)` và đòi bản đã
  phát hành có đủ số, ngày, người ký. Số trùng trong năm bị chỉ mục duy nhất từ chối. View `outgoing_references` ghép
  ký hiệu: `<số>/<loại>-<đơn vị>`, công văn `<số>/<đơn vị>-<đơn vị soạn thảo>`.
- `incoming_files`, `outgoing_files`: tệp qua files-api (quét mã độc), chỉ thêm, không sửa, xóa; chữ nhận dạng gắn qua
  `platform.file_text_attach` ([ADR 0092](0092-ocr-for-scanned-uploads.md)). Hai sổ khai `global_search`
  ([ADR 0093](0093-full-text-search.md)).
- Quy trình `incoming-handling` mở từ nút "Trình lãnh đạo": bước `direct` (bút phê) lấy vai trò từ bảng phân cấp (mặc
  định `manager`, [ADR 0028](0028-step-authority-table.md)), người lập không tự duyệt; ý kiến, vai trò xử lý, hạn là
  trường của bước. Cổng sau bước chọn `handle_staff` (`user`) hay `handle_leader` (`manager`); cả hai có
  `flowable:dueDate` đọc biến `dueOn`, nên hạn hiện ở "Việc của tôi". Người xử lý đính kèm tệp kết quả ở chi tiết văn
  bản rồi hoàn thành. Hồ sơ niêm phong khi kết thúc ([ADR 0053](0053-case-seals-and-timer-deadlines.md)).

Quy tắc người lập không tự phát hành văn bản đi đặt ở quyền Hasura và ràng buộc CSDL, không ở BPMN: bước quy trình không
ghi được số và người ký vào sổ, nên phát hành bằng BPMN vẫn cần một lệnh sửa riêng mà lớp dữ liệu không kiểm.

## Hệ quả

- Gói viết xong và qua `make check-fast`; smoke, e2e chưa chạy trên lõi thật ở ngày ghi ADR.
- Hai mẫu cài có sổ văn bản; smoke của gói kiểm cách ly tenant, người lập không tự làm ở cả hai sổ, hạn trên bảng việc
  và niêm phong.
- Số do người gõ: có thể bỏ sót số. Cấp số tự động cần một năng lực nền tảng (hàm sinh số theo tenant và năm mà gói
  gọi được), để sau.
- Chỉ giao xử lý theo vai trò (cán bộ hay lãnh đạo), chưa giao cho một người hay một bộ phận. Cần một nguồn chọn người
  cho trường của bước, không gắn với hồ sơ.
- `flowable:dueDate` đọc biến là cách dùng mới trong repo (trước đây chỉ có thời hạn cố định). Flowable 7.2.0 đọc chuỗi
  `YYYY-MM-DD` là nửa đêm theo múi giờ mặc định của JVM (`DateUtil.parseDate`); smoke của gói kiểm hạn trên bảng việc.
- Ký hiệu đọc từ cấu hình hiện tại: đổi chữ viết tắt của đơn vị thì văn bản cũ cũng hiện ký hiệu mới.
- Quản trị đơn vị xóa được dòng của sổ (để dọn dữ liệu thử); mọi lần xóa có trong nhật ký.
- Chưa có: ký số, liên kết bấm sang hồ sơ của gói khác, theo dõi văn bản quá hạn trên bảng điều hành.
