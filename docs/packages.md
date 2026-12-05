<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Một gói gồm những gì

Tóm tắt cách các tệp của một gói nối với nhau, cho người viết gói và cho trợ lý soạn bản nháp cấu hình gói
([ADR 0071](adr/0071-package-config-drafts.md)), dịch vụ đó đọc nguyên văn tệp này. Luật chi tiết của từng tệp nằm ở
`contracts/`; lý do của bố cục ở [ADR 0022](adr/0022-declarative-packages.md) và
[ADR 0061](adr/0061-block-composition.md).

## Tệp và cách nối

- Gói là thư mục `apps/<id>/`; `id` trong `app.yaml` trùng tên thư mục.
- `app.yaml` (`contracts/app.schema.json`) khai tên, phiên bản, lược đồ CSDL, quy trình, menu và khối của gói.
- Mỗi mục `menu` có `id`, `label`, `component` (tên một thành phần Tầng 2) và `config`: đường dẫn tới tệp cấu hình
  của mục, viết theo `contracts/<component>.schema.json`. Thành phần đọc tệp đó để vẽ màn hình; gói không có mã giao
  diện.
- Mục `blocks` có cùng dạng nhưng không lên menu: khối chỉ hiện trên một trang (thành phần `page`) của chính gói, trang
  trỏ tới khối hay mục menu bằng `id`. `id` của mục menu và khối không trùng nhau.
- Bảng của gói nằm trong lược đồ `database.schema` (bắt đầu bằng `app_`), tạo bằng migration trong thư mục
  `database.migrations`. Cấu hình thành phần đọc bảng qua GraphQL bằng tên `<lược đồ>_<bảng>`, ví dụ bảng `stores`
  của lược đồ `app_supplies_commune` là `app_supplies_commune_stores`.
- Quyền đọc, ghi từng bảng khai trong thư mục `hasura`; mọi quyền lọc theo tenant trong token.
- Gói có trợ lý hỏi dữ liệu khai lớp ngữ nghĩa ở `semantics` (`contracts/semantics.schema.json`,
  [ADR 0084](adr/0084-data-assistant-intents.md)): thực thể, số đo, chiều lọc và tập dòng mỗi vai trò nhận. Vai trò chỉ
  được khai hỏi điều mà quyền đọc Hasura của nó cho; `make check-fast` đối chiếu.
- Danh mục muốn hiện trong ô tìm chung khai `global_search` (cột kiểu chữ được tìm, `subtitle`), migration của gói
  gọi `platform.search_attach('<lược đồ>.<bảng>', ARRAY[<cùng các cột>])`, và `hasura/` đăng ký hàm `<bảng>_search`
  với `session_argument: hasura_session` ([ADR 0093](adr/0093-full-text-search.md)). Mọi vai trò đọc được bảng phải
  đọc được mọi cột tìm; `make check-fast` đối chiếu cả ba chỗ.
- Cột dữ liệu cá nhân (số điện thoại, số giấy tờ, email, họ tên của người không có tài khoản) khai ở `personal_data`
  với kiểu che và vai trò được đọc bản gốc ([ADR 0094](adr/0094-personal-data-masking.md)). Migration của gói viết hàm
  nhận dòng của bảng gọi `platform.mask_<kiểu>`, `hasura/` đăng ký nó trong `computed_fields`; chỉ vai trò được phép có
  cột gốc trong quyền đọc, mọi vai trò đọc bảng có computed field. Trường của danh mục khai `masked: { field, roles }`.
  `make check-fast` chặn cột lộ qua quyền đọc, view, quan hệ, danh mục, tìm kiếm chung và lớp ngữ nghĩa.
- Báo cáo theo mẫu là một mục menu `component: report` trỏ tới một tệp mẫu (`contracts/report.schema.json`,
  [ADR 0103](adr/0103-report-templates.md)): phần đầu, tên loại, trích yếu, "Kính gửi", đoạn văn có chỗ điền
  `{nguồn.cột}`, bảng, chỗ ký, "Nơi nhận". Mỗi nguồn ở `sources` là một bảng hay view của gói, `rows: one` cho chỗ điền
  (đúng một dòng) hay `rows: many` cho bảng; số phải là cột hay computed field gói tính sẵn. Tên đơn vị lấy từ đơn vị
  của người xuất, không ghi trong mẫu. `make check-fast` kiểm mọi chỗ điền trỏ tới nguồn và cột đã khai, và vai trò của
  nguồn đọc được mọi cột. Ví dụ: `apps/facilities-commune/reports/area-review.yaml`.
- Quy trình là tệp BPMN khai ở `workflows`. Biểu mẫu (`submit.process`) và nút trên chi tiết danh mục
  (`detail.actions[].process`) khởi tạo quy trình bằng khóa của nó trong tệp BPMN của chính gói.

## Chữ cho máy và chữ cho người

- Chữ máy đọc viết chữ thường không dấu, số và gạch: `id` của gói, mục menu, khối; đường dẫn tệp; tên lược đồ, bảng,
  cột, trường; khóa quy trình; giá trị lưu của một lựa chọn. Chúng nằm trong đường dẫn, câu truy vấn và CSDL;
  `contracts/` chỉ nhận ký tự ASCII ở mọi chỗ trên trừ giá trị lựa chọn, giá trị đó phải trùng đúng từng chữ với dữ
  liệu trong bảng.
- Chữ người dùng đọc trên màn hình viết tiếng Việt chuẩn, có dấu, đúng chính tả: `name`, `description` của gói;
  `label`, `title`, `description`, `message` của mục menu, cột, trường, nút; nhãn của một lựa chọn. `contracts/`
  nhận mọi chữ Unicode ở đó.

## Kiểm và cài

- `make check-fast` kiểm mọi gói: schema của từng tệp, luật nhiều tệp của `app.yaml` (tệp được khai có thật, `id` không
  trùng), cấu hình thành phần với BPMN và quyền Hasura của gói.
- `make app-install APP=<id>` kiểm lại như trên, chạy migration, nạp quyền Hasura, quy trình và menu.

## Gói sinh từ mô hình dữ liệu

Gói có `model.yaml` (`contracts/model.schema.json`, [ADR 0088](adr/0088-declarative-data-model.md)) không viết tay
migration, quyền, danh mục và biểu mẫu:

- `model.yaml` khai thực thể, trường (tám kiểu), quan hệ `belongs_to` hay `part_of`, quyền đọc và ghi của `user`,
  `manager` (`none`, `own`, `unit`) và số đo (`count`, `sum`, `avg`, theo một trường lựa chọn bắt buộc hay theo
  tháng).
- `make model-gen APP=<id>` ghi `app.yaml`, migration, `hasura/tables.yaml`, `catalog/`, `forms/`, bảng điều hành
  từ số đo (`dashboards/overview.yaml`), lớp ngữ nghĩa và mục trợ lý `ask` (`assistant/`) và bản chụp
  `schema/model/v<N>.yaml`. `TIMESTAMP=YYYYMMDDHHMMSS` chọn tên migration mới; migration đã có giữ nguyên tên. Không
  sửa tay tệp sinh ra.
- Đổi mô hình khi đã có dữ liệu: tăng `model_version` một, chạy lại `make model-gen`. Bộ sinh so với bản chụp cuối và
  ghi migration nối tiếp, không bao giờ ghi lại migration đã có:
  - cộng thêm (thực thể, trường không bắt buộc, lựa chọn, quan hệ không bắt buộc, số đo) và nới (bỏ bắt buộc, `text`
    sang `long_text`) thì sinh luôn; đổi nhãn hay quyền không có SQL;
  - siết (thêm trường hay quan hệ bắt buộc vào bảng đã có, đổi sang bắt buộc, bỏ lựa chọn, `long_text` sang `text`):
    `PLAN=1` in SQL và câu đếm dòng làm migration dừng, `make backup` trước, rồi `PLAN=1 CONFIRM=yes` mới ghi.
    Migration không sửa dữ liệu, có dòng vi phạm thì dừng nguyên khối;
  - từ chối: đổi mã, đổi kiểu khác, bỏ thực thể, trường, quan hệ hay số đo, đổi cách tính số đo; thông báo nói cách
    làm thay (giữ mã cũ và đổi nhãn, thêm trường mới).
- Số đo chỉ đếm, cộng, lấy trung bình trên một bảng; công thức nghiệp vụ phức tạp vẫn là view viết tay trong một gói
  thường. Khối và nguồn của trợ lý chỉ dành cho vai trò đọc được view theo mô hình.
- `tenant_admin` luôn đọc, ghi cả đơn vị. Danh mục và biểu mẫu sửa khai mọi vai trò có quyền, vai trò thấy cả đơn vị
  trước: `role: [manager, tenant_admin, user]`. Giao diện chạy bằng vai trò đầu tiên mà tài khoản có, nên người duyệt
  và quản trị đơn vị đọc, sửa mọi dòng của đơn vị, cán bộ chỉ dòng của mình. Biểu mẫu thêm, mục menu và khối số khai
  các vai trò được ghi hay đọc, ví dụ `role: [manager, tenant_admin]`; `user` được thì biểu mẫu thêm không khai vai
  trò ([ADR 0030](adr/0030-form-component.md)).
- `write` của một trường hẹp lại quyền ghi trường đó, ví dụ `write: [manager]` cho trạng thái duyệt: cán bộ sửa phiếu
  của mình mà không tự duyệt. Hasura không cho vai trò ngoài danh sách thêm hay sửa cột đó, biểu mẫu không hiện ô
  với vai trò đó (`roles` của trường trên biểu mẫu), dòng cán bộ thêm lấy `default`; trường bắt buộc phải có
  `default`. Bỏ trống `write` là mọi vai trò ghi được thực thể.
- Mỗi gói một biểu tượng (`icon`): `make model-gen` từ chối biểu tượng mà gói khác trong `apps/` đã khai và nêu các
  biểu tượng còn trống; `make app-install` từ chối biểu tượng của gói khác đã cài.
- Mã (`id`) không đổi sau khi cài; nhãn đổi tự do. Gói chưa cài ở đâu muốn bắt đầu lại thì xóa `schema/migrations` và
  `schema/model` rồi sinh lại.
- `make check-fast` sinh lại cả chuỗi từ bản chụp và so từng byte, chạy bộ kiểm độc lập
  (`scripts/check-model-package.py`, kể cả băm và nội dung từng migration nối tiếp), rồi kiểm gói như mọi gói. Cài và
  nâng cấp vẫn bằng `make app-install APP=<id>`.
- Trang "Tạo ứng dụng bằng trợ lý" soạn bản nháp `model.yaml` từ nhu cầu gõ tự do và kiểm như `make model-gen`
  ([ADR 0115](adr/0115-package-drafts-write-data-model.md)); biểu tượng của bản nháp chọn trong các biểu tượng chưa
  gói nào của đơn vị dùng. Người viết gói soát lại rồi cài như trên.
- Ví dụ: `apps/equipment-register/model.yaml` (mô hình 2 thêm trường Hạn bảo hành); `make app-smoke
  APP=equipment-register` kiểm cách ly hai tenant trên CSDL thật.
