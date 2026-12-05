<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0094. Che dữ liệu cá nhân theo vai trò ở CSDL

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01

## Bối cảnh

Đề yêu cầu ở Tầng 1 một động cơ rà soát và che giấu thông tin định danh cá nhân (PII). Gói nghiệp vụ giữ những cột
như số điện thoại, số giấy tờ, email, họ tên của người không có tài khoản. Người cần làm việc với dòng đó không nhất
thiết cần đọc đủ số: cán bộ phụ trách một trụ sở cần biết trụ sở có người liên hệ, lãnh đạo xã mới cần gọi.

Ràng buộc:

- Che ở giao diện là không đủ: dữ liệu đọc qua Hasura cũng đi tới tệp xuất, trợ lý hỏi dữ liệu, tìm kiếm chung và bất
  kỳ ai gọi thẳng `/v1/graphql` bằng token của mình. Che phải nằm ở chỗ mọi đường đọc cùng đi qua.
- Quyền dòng của gói không chỉ là vai trò: danh mục đọc bằng vai trò mặc định `user` (ADR 0023), nên `manager.a` trên
  danh mục cơ sở chỉ thấy cơ sở có phân công. Đổi vai trò của cả câu đọc để thấy bản gốc sẽ đổi luôn tập dòng.
- Lõi và Tầng 2 không biết cột nào của gói là dữ liệu cá nhân; gói khai, `make check-fast` kiểm.

Các lựa chọn đã xét:

| Lựa chọn | Đánh giá |
|---|---|
| Che trên trình duyệt theo vai trò | Loại: bản gốc vẫn tới trình duyệt, tệp xuất và trợ lý |
| View che riêng cho từng vai trò | Loại: chép quyền dòng, quan hệ, tìm kiếm sang view; danh mục phải đổi nguồn theo người xem |
| Cột che sinh sẵn (`GENERATED ... STORED`) | Bản che vào nhật ký thay đổi và bản sao lưu cùng bản gốc; đổi kiểu che phải viết lại cả bảng |
| Hàm SQL nhận dòng, đăng ký làm computed field của Hasura; cột gốc chỉ có trong quyền đọc của vai trò được phép | Chọn: Hasura áp che cho mọi đường đọc, kiểu che đổi bằng một migration |

## Quyết định

**Hàm che (Tầng 2, `platform/schema/migrations/20261206140000_personal_data_masks.sql`).** Bốn hàm `IMMUTABLE`:
`platform.mask_phone` giữ hai chữ số đầu và ba chữ số cuối (`0912 345 678` thành `09** *** 678`), `mask_id_number`
giữ ba ký tự cuối, `mask_email` giữ ký tự đầu và tên miền, `mask_name` giữ chữ cái đầu mỗi từ.

**Khai báo của gói.** `personal_data` trong `app.yaml` (`contracts/app.schema.json`): bảng, cột, kiểu che, tên
computed field (`masked`) và vai trò được đọc bản gốc (`raw_roles`). Migration của gói viết hàm nhận dòng của bảng gọi
hàm che; `hasura/` đăng ký nó trong `computed_fields` của bảng. Cột gốc chỉ có trong `columns` của quyền đọc của
`raw_roles`; mọi vai trò đọc bảng có computed field trong `computed_fields`. Quyền thêm, sửa giữ nguyên; vai trò chỉ
đọc bản che không được sửa cột qua biểu mẫu điền sẵn, để bản che không ghi đè bản gốc.

**Quản lý computed field.** `scripts/hasura-metadata.py` apply thêm computed field sau
khi đăng ký bảng và trước khi tạo quyền, check báo lệch, computed field trỏ tới hàm ngoài lược đồ của gói bị
từ chối như hàm. Gỡ gói thì bỏ đăng ký bảng kéo theo computed field.

**Danh mục.** Trường khai `masked: { field, roles }`, khớp `app.yaml`. Câu đọc của danh sách, chi tiết, Kanban và tệp
xuất chọn computed field dưới bí danh là tên trường (`contact_phone: contact_phone_masked`), nên phần hiển thị và
xuất tệp không biết có che. Người có một vai trò trong `roles` thì thành phần đọc thêm cột gốc của đúng các dòng đang
hiện bằng vai trò đó (header `X-Hasura-Role`) rồi thay vào; danh sách, chi tiết và tệp xuất làm vậy, Kanban và Lịch
giữ bản che. Chọn cách đọc thêm thay vì đổi vai trò của cả câu đọc vì tập dòng phải giữ nguyên theo người xem. Xếp
theo trường che là xếp theo bản che. Trường che không dùng để tìm, lọc, làm tiêu đề hay biến của nút.

**Kiểm (`scripts/check-personal-data.py`, `make check-fast` và bộ cài gói).** Với mỗi cột khai, vai trò ngoài
`raw_roles` không được:

- có cột trong quyền đọc, kể cả `columns: "*"`; mọi vai trò đọc bảng phải có computed field;
- đọc cột qua view của gói (view nhắc tên cột thì phải tự khai ở `personal_data`) hay qua quan hệ (trường
  `<quan hệ>.<cột>` của danh mục);
- gặp cột trong danh mục ngoài `fields` có `masked` và `list.columns`: tìm, lọc, thứ tự, tiêu đề, Kanban, Lịch, điều
  kiện có tên, biến của nút, biểu mẫu sửa của vai trò không được đọc bản gốc;
- tìm cột qua tìm kiếm chung: `global_search` và `platform.search_attach` không được nhắc cột, vì chỉ mục giữ bản gốc;
- hỏi cột qua lớp ngữ nghĩa của trợ lý (thực thể có tập dòng cho vai trò đó) hay cấu hình thành phần khác đọc bảng.

**Rà soát dữ liệu demo (2026-12-01).** Đọc cột kiểu chữ trong migration và dữ liệu demo của bảy gói, migration của
lõi và Tầng 2, tìm số điện thoại, số giấy tờ, email, họ tên, người liên hệ:

| Nơi | Cột | Kết luận |
|---|---|---|
| `facilities-commune` | không có cột cá nhân; phân công chỉ lưu `sub` của Keycloak (ADR 0015) | thêm `contact_phone` (điện thoại người liên hệ tại cơ sở, số hư cấu), khai `personal_data`: `manager`, `tenant_admin` đọc bản gốc, `user` đọc bản che |
| `field-ops` | `customers.phone` | không khai: khách hàng trong dữ liệu demo là công ty, trường học, số là của tổ chức. Gói có khách hàng là hộ gia đình thì phải khai |
| `tasks`, `drive`, `equipment-register`, `bulletin` | `created_by_name`, `assignee_name`, `author_name`, `user_name` | không khai: tên đăng nhập của tài khoản, do token đóng dấu, người cùng đơn vị cần thấy ai làm |
| `supplies-commune` | không có cột tên người hay liên hệ | không có gì để khai |
| lõi | `core.notification_settings.email_address` | Hasura không đăng ký bảng; chỉ workflow-api đọc để gửi thư cho chính người đó (ADR 0085) |

## Hệ quả

- Mọi đường đọc qua Hasura nhận bản che, kể cả gọi thẳng API. Trợ lý hỏi dữ liệu chạy bằng token người hỏi nên không
  đọc được cột gốc; cấu hình trợ lý và lớp ngữ nghĩa của gói xã không nhắc cột, `make check-fast` giữ như vậy.
- Người được đọc bản gốc tốn thêm một yêu cầu cho mỗi trang danh sách, chi tiết hay lần xuất; yêu cầu đó lỗi thì
  màn hình giữ bản che, tệp xuất dừng và báo.
- Nhật ký thay đổi (ADR 0009) và kho lạnh giữ bản gốc như mọi cột khác; chỉ `tenant_admin` đọc nhật ký, vai trò đó đọc
  được bản gốc.
- Che là cố định theo kiểu, không theo từng người: không có quyền xem bản gốc của riêng một dòng.
- Cột dữ liệu cá nhân không có trong tìm kiếm chung.
- Gói cài từ bản cũ cần `make app-install` lại để chạy migration và đăng ký computed field.

## Cập nhật 2026-12-05

Danh mục nay có vai trò đọc riêng (`role`, [ADR 0023](0023-package-pages-in-the-web-shell.md)), nên danh mục cơ sở đọc
bằng `manager` khi lãnh đạo xã mở. Cách che không đổi: câu đọc vẫn chọn bản che dưới bí danh là tên trường, rồi người
có vai trò trong `roles` của trường đọc thêm bản gốc của các dòng đang hiện. Lãnh đạo, quản trị xã vẫn thấy số gốc như
trước, cán bộ vẫn thấy bản che. Điều thay đổi là tập dòng: tập dòng theo vai trò đọc của danh mục, không còn luôn là
tập dòng của `user`.
