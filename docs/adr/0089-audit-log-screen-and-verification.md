<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0089. Màn hình nhật ký thay đổi cho quản trị đơn vị, kiểm chuỗi băm và niêm phong qua workflow-api

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01

## Bối cảnh

Nhật ký thay đổi ([ADR 0009](0009-tamper-evident-audit-log.md)) và niêm phong hồ sơ
([ADR 0053](0053-case-seals-and-timer-deadlines.md)) chỉ xem và kiểm được trên máy chủ: `psql`, `make audit-verify`,
`make seal-verify`. Người của đơn vị không thấy ai sửa dòng nào, cũng không tự kiểm được nhật ký hay hồ sơ đã niêm
phong còn nguyên không.

Ràng buộc:

- Chuỗi băm là một chuỗi chung cho mọi tenant. Chỉ nối các dòng của một tenant thì chuỗi luôn đứt.
- Giá trị trước và sau là bản sao nguyên dòng. Đọc nhật ký mà chỉ lọc theo tenant là vượt quyền của bảng gốc ở các bảng
  mà quản trị đơn vị không được đọc hết dòng: thông báo chỉ người nhận đọc (`core.notifications`), bảng phân cấp chỉ
  đơn vị cấp trên đọc (`core.step_authorities`), thư mục riêng của Ổ đĩa đơn vị chỉ người tạo đọc, tệp
  (`core.files`) chỉ đọc được khi biết mã tệp, kể cả tệp nộp vào thư mục riêng.
- Vai trò CSDL `workflow_api` không đọc được `core.audit_log`; `make seal-verify` đọc nhật ký bằng tài khoản postgres.
- Kiểm niêm phong cần dựng lại bản JSON từ lịch sử Flowable (`sealing.case_digest`), việc SQL không làm được.

Các lựa chọn cho nơi kiểm:

| Lựa chọn | Đánh giá |
|---|---|
| Hàm SQL đăng ký với Hasura | Kiểm được chuỗi băm, không kiểm được niêm phong; hai nút sẽ ở hai nơi |
| workflow-api, gọi hàm SQL bọc lại | Cả hai ở một nơi; dùng đúng `core.audit_verify`, `seal_verify.problem` và `core.case_seals_unlogged` như hai lệnh `make`; route đã có ở cổng (`/v1/workflow/*`) |

## Quyết định

- **Đọc:** view `core.audit_entries` trên `core.audit_log`, đăng ký với Hasura. Chỉ `tenant_admin` đọc, lọc
  `tenant_id` bằng tenant trong token. Không có `prev_hash`, `hash_version`, `db_role`.
- **Không cho đơn vị cấp trên:** `rollup_reader` chỉ đọc số tổng hợp của tenant con
  ([ADR 0016](0016-parent-tenant-rollup.md)); dòng nhật ký là dòng gốc, không phải số tổng hợp. Quản trị tỉnh cũng
  không đọc dòng nhật ký của xã: tỉnh không đọc bảng cơ sở của xã, nên đọc bản sao của chúng qua nhật ký là vượt quyền.
- **Bảng có dòng riêng:** `core.audit_conceal('<bảng>')` ghi tên bảng vào `core.audit_concealed`. View trả `before`,
  `after` rỗng và `values_hidden` đúng cho bảng đó; người đọc vẫn thấy ai sửa, lúc nào, dòng nào. Lõi khai cho
  `core.notifications`, `core.step_authorities`, `core.files`; gói `drive` khai cho ba bảng của mình. Gỡ gói không bỏ tên khỏi danh
  sách: dòng nhật ký cũ của gói vẫn còn và vẫn phải giấu. Gói thêm bảng có dòng riêng thì gọi hàm này trong migration.
- **Kiểm chuỗi:** `GET /v1/workflow/audit/verify`, chỉ `tenant_admin`. workflow-api gọi
  `core.audit_verify_tenant(tenant)`, hàm `SECURITY DEFINER` chạy `core.audit_verify()` trên cả chuỗi và trả số dòng
  của tenant cùng dòng hỏng đầu tiên. Dòng hỏng của đơn vị khác thì chỉ báo là hỏng ở đơn vị khác, không có mã dòng.
- **Kiểm niêm phong:** `GET /v1/workflow/cases/{id}/seal-check`, cùng quyền với `GET /v1/workflow/cases/{id}` (người
  lập, cùng 404). Chạy `seal_verify.problem` (dựng lại từ Flowable, so băm) và `core.case_seal_unlogged(case)` (bọc
  `core.case_seals_unlogged`). Hồ sơ chưa niêm phong thì `409`; route này không niêm phong bù.
- Hai hàm `SECURITY DEFINER` bỏ quyền của `PUBLIC`, chỉ cấp `EXECUTE` cho `workflow_api`.
- **Giao diện:** trang "Nhật ký thay đổi" ở nhóm "Chung" cho mọi `tenant_admin`: lọc theo bảng, người sửa, khoảng
  ngày; mỗi dòng mở ra các trường đã đổi, trước và sau; nút "Kiểm chuỗi băm". Màn hình một hồ sơ có khung "Niêm
  phong": "Đã niêm phong", lúc niêm phong, mã băm, nút "Kiểm lại".
- **Kiểm thử sửa lén:** không làm trong e2e, vì e2e chạy trên dữ liệu chung. `core/postgres/tests/audit_reader.sql`
  (smoke gọi) sửa lén bằng superuser trong một giao dịch rồi `ROLLBACK`. Smoke gọi "Kiểm lại" trong lúc ghi chú của hồ
  sơ `core-sealed` đang bị sửa lén, trong khoảng mà trap của smoke đã đặt lại sẵn.

## Hệ quả

- Quản trị đơn vị tự xem và tự kiểm, không cần quyền trên máy chủ.
- Người sửa hiện bằng `sub` của token hay tên tài khoản CSDL; chưa đổi thành tên người; danh bạ của
  [ADR 0097](0097-unit-user-admin.md) chưa được nối vào trang.
- Số dòng chỉ tính dòng còn trong CSDL. Dòng đã chuyển sang kho lạnh ([ADR 0014](0014-cold-audit-archive.md)) và băm
  neo trong bản sao lưu vẫn chỉ kiểm được bằng `make cold-verify`, `make audit-verify ANCHOR=...`.
- Mỗi lần bấm "Kiểm chuỗi băm" quét cả bảng nhật ký. Chưa đo thời gian khi bảng lớn; kết nối CSDL của workflow-api có
  hạn chờ 10 giây, nên bảng rất lớn có thể làm lời gọi trả 503.
- Giấu cả bảng chứ không theo từng dòng: quản trị đơn vị không thấy giá trị của thư mục chung trong Ổ đĩa đơn vị qua
  nhật ký, dù đọc được thư mục đó trên trang của gói.
- Lần tải tệp lên chỉ hiện ai tải, lúc nào, mã tệp; tên tệp không hiện, kể cả tệp của danh mục mà quản trị đơn vị
  đọc được trên trang của gói.
- Bảng chỉ cấp quyền theo vai trò trong đơn vị (ví dụ bảng chỉ `manager` đọc) không bị giấu: quản trị đơn vị đọc được
  giá trị của chúng qua nhật ký.
