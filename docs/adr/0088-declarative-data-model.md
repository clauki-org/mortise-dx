<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0088. Mô hình dữ liệu khai báo: bộ sinh ghi tệp của gói, quyền từ mẫu đã review

- Trạng thái: Đề xuất
- Ngày: 2026-12-01

## Bối cảnh

Viết một gói khai báo ([ADR 0022](0022-declarative-packages.md)) vẫn cần người viết SQL và quyền Hasura: bảng có
`tenant_id`, khóa ngoại ghép, nhật ký ([ADR 0009](0009-tamper-evident-audit-log.md)), quyền lọc theo tenant và theo
người tạo. Người không lập trình chỉ mô tả được đối tượng, trường, quan hệ và ai được xem, sửa (#331).

Ba điều quyết định cách làm:

- **Ai chạy DDL.** Cài gói là lệnh của người vận hành (`make app-install`). [ADR 0059](0059-custom-fields.md) đã loại
  DDL lúc chạy cho trường tùy chỉnh: vai trò Hasura của người dùng không được có quyền đó, và cột thêm ngoài migration
  làm lệch lịch sử migration của gói. Một dịch vụ web chạy DDL sẽ giữ quyền chủ CSDL và khóa quản trị Hasura; chiếm
  được tài khoản quản trị org là có đường tới DDL.
- **Lỗi của bộ sinh mở mọi gói sinh ra.** Lint hiện có chỉ đòi `filter`, `check` có điều kiện tenant. Cột người tạo cho
  client ghi, điều kiện "của tôi" bị bỏ, khóa ngoại một cột trỏ sang dòng của tenant khác, bảng thiếu nhật ký, migration
  có `GRANT` hay `DROP` đều qua được.
- **Đổi tên.** Nhật ký thay đổi lưu dòng theo tên cột; đổi tên cột làm dòng nhật ký cũ trỏ sai.

## Quyết định

- **Mô hình là tệp `apps/<gói>/model.yaml`** theo `contracts/model.schema.json`. `make model-gen APP=<gói>`
  (`scripts/model_gen.py`) ghi các tệp của một gói thường: migration tạo bảng và view số đo, `hasura/tables.yaml`,
  danh mục, biểu mẫu, `app.yaml`. Người vận hành cài bằng `make app-install` như mọi gói. Không đường web nào chạy DDL
  hay đổi metadata Hasura; giao diện hay trợ lý soạn mô hình về sau chỉ ra được tệp này.
- **Mã ASCII không đổi, nhãn đổi tự do.** Mã thực thể, trường, lựa chọn (`[a-z][a-z0-9_]*`, tối đa 40 ký tự) thành tên
  bảng, cột, giá trị trong CSDL; bộ sinh từ chối từ khóa của PostgreSQL và cột hệ thống. Đổi nhãn không sinh DDL.
- **Danh sách đóng.**
  - Tám kiểu trường: `text` (200 ký tự), `long_text` (4000), `integer` (`bigint`), `decimal` (`numeric(14, 2)`),
    `boolean` (luôn có giá trị, mặc định không), `date`, `choice` (`CHECK ... IN`), `code` (bắt buộc, duy nhất theo
    tenant).
  - Hai loại quan hệ: `belongs_to` (thuộc về) và `part_of` (là một phần của, quyền đi theo dòng cha). Cả hai là cột
    `<quan hệ>_id` với khóa ngoại ghép `(tenant_id, <quan hệ>_id)` tới `(tenant_id, id)` của bảng đích, `RESTRICT`. Đích
    chỉ là thực thể khai trước trong cùng mô hình.
  - Quyền của `user` và `manager`: đọc và ghi, mỗi thứ `none`, `own` (dòng do chính mình tạo) hay `unit` (cả đơn vị);
    ghi không rộng hơn đọc. `tenant_admin` luôn đọc, ghi cả đơn vị và là vai trò duy nhất được xóa.
  - Số đo: `count`, `sum`, `avg`, không nhóm (mỗi tenant một dòng), theo một trường `choice` hay theo tháng của một
    trường `date`. Mỗi số đo là một view; chỉ vai trò đọc được cả đơn vị mới đọc view.
- **Mọi bảng sinh ra có** `tenant_id NOT NULL` trỏ `core.tenants`, `created_by`, `created_by_name`, `created_at`,
  `updated_at`, `UNIQUE (tenant_id, id)`, và gọi `core.audit_attach`, `platform.row_version_attach`,
  `platform.custom_fields_attach`.
- **Quyền từ mẫu đã review** (`scripts/model-templates.yaml`). Mỗi tổ hợp thao tác và mức có một đoạn YAML viết tay;
  bộ sinh chỉ thay tên bảng, cột, quan hệ. `tenant_id` và người tạo đặt từ token (`set`), không nằm trong cột ghi được.
  Mẫu SQL nằm cùng tệp.
- **Kết quả xác định và có dấu.** Mỗi tệp sinh mang dòng "Sinh bởi scripts/model_gen.py" kèm phiên bản bộ sinh, phiên
  bản mẫu và `model_version`. Dấu thời gian của migration lấy lại từ tên tệp đã có. Bộ sinh không ghi đè tệp viết tay.
  `make model-check`, chạy trong `make check-fast`, sinh lại mọi gói có `model.yaml` và so từng byte.
- **Bộ kiểm độc lập** `scripts/check-model-package.py`, không dùng chung mã hay mẫu với bộ sinh, chạy cho mọi gói trong
  `make check-fast`:
  - mọi gói: cột tenant và người tạo không ghi được từ client, người tạo đặt từ token; khóa ngoại tới bảng khác có
    `tenant_id` ở cả hai phía; bảng tạo ra có `core.audit_attach`; phần up của migration không `GRANT`, `REVOKE`,
    `DROP`, `OWNER TO`;
  - gói có `model.yaml`: quyền từng vai trò đúng mức trong mô hình, điều kiện "của tôi" còn nguyên kể cả qua dòng cha,
    chỉ `tenant_admin` xóa, view số đo chỉ cho vai trò đọc cả đơn vị, khóa ngoại chỉ tới `core.tenants` và bảng của
    gói, mỗi quan hệ có khóa ngoại ghép và quan hệ Hasura trỏ đúng bảng, đúng cột.
  Lỗi đã có của gói viết tay ghi nguyên văn trong danh sách `KNOWN` của bộ kiểm; lỗi mới thì dừng.
  `scripts/test_model_check.py` cố ý làm hỏng từng mẫu và đòi bộ kiểm báo đúng lỗi.
- Gói có `model.yaml` luôn qua `scripts/check-declarative.sh`, không cần ghi tên vào `DECLARATIVE_APPS`.

## Hệ quả

- Người viết gói có bảng, quyền, danh mục, biểu mẫu mà không viết SQL hay quyền. Gói mẫu `apps/equipment-register`
  (phòng, thiết bị, phiếu báo hỏng, lần sửa chữa) sinh từ mô hình; chưa nằm trong mẫu cài hay `make smoke`.
- Bản đầu chỉ sinh lần tạo. Đổi mô hình khi đã có dữ liệu (thêm trường, nới ràng buộc, bản chụp theo phiên bản,
  migration nối tiếp) là việc sau; tới lúc đó sửa `model.yaml` của gói đã cài làm `make model-check` báo migration đã áp
  khác kết quả sinh.
- Danh mục đọc bằng vai trò `user`, nên mô hình đòi `user` đọc được mọi thực thể; `none` chỉ dùng cho quyền ghi của
  `user` và cho `manager`.
- Chưa có: "giao cho người khác" (cần danh bạ tài khoản), tệp đính kèm (`core.files` chưa có `UNIQUE (tenant_id, id)`),
  nhiều với nhiều, tham chiếu bảng của gói khác, thẻ số trên bảng điều hành từ view số đo, lớp ngữ nghĩa cho trợ lý.
- Bộ kiểm đọc SQL bằng biểu thức chính quy, không phân tích cú pháp; đủ cho dạng lệnh của gói khai báo.
- Migration và quyền sinh ra chưa được cài thử trên PostgreSQL và Hasura; chỉ mới qua `make check-fast`. Chưa có bài
  kiểm cách ly hai tenant trên CSDL thật cho gói sinh.
- Chưa làm so với thiết kế đầy đủ: "của tôi" theo người tự nhận dòng (`claimer`), băm của mô hình trong header, bản
  chụp mô hình theo phiên bản.
- Với gói viết tay, khóa ngoại một cột tới `core.tenants` được nhận ở mọi cột (cột đó là mã một tenant, như tenant
  đăng tin của `facilities-commune`); gói sinh chỉ có `tenant_id` trỏ `core.tenants`.
- Bộ kiểm độc lập báo tám lỗi đã biết của gói viết tay (khóa ngoại một cột tới `core.files` ở `drive`, `field-ops`,
  `facilities-commune`; bảng dữ liệu chung và đăng ký nhận liên xã của `facilities-commune`); chúng nằm trong `KNOWN`.
