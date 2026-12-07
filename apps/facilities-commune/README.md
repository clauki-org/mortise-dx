<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Gói cơ sở vật chất xã (`facilities-commune`)

Gói Tầng 3 minh họa: mỗi xã là một tenant quản lý các cơ sở nhà, đất (trụ sở) của mình, gồm cơ sở → tòa → phòng,
với diện tích thông thủy và loại diện tích của từng phòng để tính tiêu chuẩn, định mức. Gói gồm các tệp khai báo
(mục Bố cục) và một bộ nạp dữ liệu demo `seed/load.py`; không có mã chạy trong lõi.

## Bố cục

```
app.yaml             khai báo gói theo contracts/app.schema.json: lược đồ, thư mục migration, Hasura, quy trình,
                     settings (ngưỡng, thời hạn) và menu
schema/migrations/   migration dbmate của gói; bảng theo dõi public.facilities_commune_schema_migrations (ADR 0005)
hasura/tables.yaml   bảng đăng ký, quan hệ và quyền theo tenant và phân công, cùng định dạng với core/hasura/
catalog/             cấu hình thành phần danh mục (cơ sở → tòa → phòng; tin công khai → đăng ký nhận) theo
                     contracts/catalog.schema.json
forms/               biểu mẫu đăng tin công khai theo contracts/form.schema.json
map-layers/          cấu hình thành phần bản đồ (trụ sở tô theo phần vượt) theo contracts/map.schema.json
dashboards/          cấu hình bảng điều hành (diện tích, hồ sơ, độ ẩm của xã, tổng hợp cho tỉnh) theo
                      contracts/dashboard.schema.json
reports/             mẫu văn bản báo cáo (rà soát diện tích nhà làm việc) theo contracts/report.schema.json
assistant/           cấu hình trợ lý hỏi dữ liệu (diện tích của xã, cơ sở được phân công) và hỏi văn bản theo
                     contracts/assistant.schema.json
knowledge/           văn bản pháp luật cho trợ lý hỏi văn bản theo contracts/knowledge.schema.json
cases/               trang hồ sơ rà soát đã lập theo contracts/cases.schema.json
bpmn/                quy trình BPMN của gói, deploy cho từng tenant khi cài
workflows/           khai báo bước của từng quy trình theo contracts/workflow.schema.json
authorities/         bảng phân cấp mặc định của bước quyết định theo contracts/authority.schema.json (ADR 0028)
rules/               luật ngưỡng của số đo thiết bị theo contracts/threshold-rule.schema.json
pages/               trang tổng quan của gói
seed/                dữ liệu demo (demo.yaml) và bộ nạp seed/load.py
tests/               smoke.sh kiểm qua cổng và gọi các bài kiểm khác trong thư mục; câu hỏi mẫu cho trợ lý
```

## Dữ liệu

Lược đồ `app_facilities_commune`.

| Bảng | Nội dung | Ràng buộc chính |
|---|---|---|
| `facilities` | Cơ sở nhà, đất của một xã; `status` là `in_use` (đang dùng), `surplus` (dôi dư, không còn dùng) hoặc `disposed` (đã thanh lý, không tính vào số nào, [ADR 0118](../../docs/adr/0118-facility-lifecycle.md)); `latitude`, `longitude` là tọa độ WGS 84, trống khi chưa đo ([ADR 0020](../../docs/adr/0020-facility-locations.md)) | `UNIQUE (tenant_id, code)`; `tenant_id` tham chiếu `core.tenants`; tọa độ trong miền hợp lệ, có đủ cả hai hoặc trống cả hai; trigger không cho thanh lý cơ sở có tin công khai còn hạn |
| `buildings` | Tòa trong một cơ sở | Khóa ngoại ghép `(tenant_id, facility_id)`, `ON DELETE RESTRICT` |
| `rooms` | Phòng, với `clear_area_m2` (thông thủy) và `area_type`: `working`, `shared`, `specialized` | Khóa ngoại ghép `(tenant_id, building_id)`, `ON DELETE RESTRICT` |
| `working_area_norms` | Phụ lục mức m² theo chức danh của NĐ 369/2026/NĐ-CP, STT 1–10, chép nguyên văn cả ghi chú; dữ liệu chung, không đăng ký trong Hasura | Khóa chính `row_no` (STT) |
| `staffing` | Biên chế được giao của xã: chức danh, dòng phụ lục (`norm_row`), số người | `UNIQUE (tenant_id, position)`; `norm_row` tham chiếu `working_area_norms` |
| `specialized_allowances` | Diện tích chuyên dùng do cấp có thẩm quyền quyết định, kèm căn cứ | `UNIQUE (tenant_id, name)` |
| `staffing_allowances` (view) | Mỗi dòng biên chế kèm mức m², diện tích được phép và trích dẫn dòng phụ lục | Chỉ đọc |
| `area_summary` (view) | Mỗi xã một dòng: làm việc, sử dụng chung, chuyên dùng, được phép, đang dùng, dôi dư, phần vượt, phần trăm đang dùng so với được phép (làm tròn, trống khi chưa có diện tích được phép) | Chỉ đọc |
| `facility_status_counts` (view) | Mỗi xã và trạng thái (`in_use`, `surplus`; không có `disposed`) một dòng: số cơ sở, tổng diện tích thông thủy | Chỉ đọc; mọi vai trò trong xã |
| `area_by_type` (view) | Mỗi xã và loại diện tích một dòng: đang dùng, được phép (lấy từ `area_summary`); chỉ để đối chiếu, phần vượt tính trên tổng | Chỉ đọc; mọi vai trò trong xã |
| `facility_coverage` (view) | Mỗi xã một dòng: số cơ sở chưa thanh lý, số cơ sở chưa có người phụ trách, chưa có người duyệt | Chỉ đọc; `manager`, `tenant_admin` |
| `facility_assignments` | Phân công: `user_id` (`sub` của cán bộ trong token) phụ trách (`custodian`) hay duyệt (`approver`) một cơ sở | Khóa ngoại ghép `(tenant_id, facility_id)`, `ON DELETE CASCADE`; `UNIQUE (tenant_id, facility_id, user_id, duty)` |
| `area_rollup` (view) | Mỗi xã có tenant cha một dòng, lấy nguyên số của `area_summary`, kèm `parent_tenant_id` và tên xã | Chỉ đọc; chỉ vai trò `rollup_reader` của tenant cha đọc ([ADR 0016](../../docs/adr/0016-parent-tenant-rollup.md)) |
| `notices` | Tin công khai của một hồ sơ rà soát đang công khai: cơ sở, địa chỉ (chép lúc đăng), công năng, diện tích dự kiến bố trí, sơ đồ hay tài liệu hiện trạng, thông tin khác, đường dẫn tin trên cổng tỉnh, thời hạn chép từ `core.case_deadlines` ([ADR 0069](../../docs/adr/0069-public-notices-and-receive-requests.md)) | Khóa `case_id`; khóa ngoại ghép `(tenant_id, facility_id)`; trigger chỉ nhận hồ sơ đang ở bước công khai của chính xã, trước hạn, cho cơ sở chưa thanh lý |
| `receive_requests` | Đăng ký nhận: đơn vị đăng ký (`tenant_id`, từ token), xã đăng tin (`owner_tenant_id`, trigger đặt), tên đơn vị thuộc xã, mục đích, diện tích đề nghị và theo tiêu chuẩn, thuyết minh | Trigger từ chối sau hạn, từ tỉnh khác, và đăng ký từ chính xã đăng tin mà không ghi tên đơn vị; không sửa, không xóa |
| `request_assessments` | Tiêu chí thứ nhất của điểm c (phù hợp công năng, diện tích) do xã đăng tin ghi | Trigger chỉ nhận xã đăng tin của đăng ký đó |
| `priority_tiers` | Bậc ưu tiên theo quan hệ với xã đăng tin, kèm trích dẫn; dữ liệu chung, không đăng ký trong Hasura | Khóa `relation` |
| `notice_board`, `request_board`, `publication_cases` (view) | Tin cho xã đăng tin, xã cùng tỉnh và tỉnh, kèm mẫu tin; đăng ký xếp theo thứ tự ưu tiên cho xã đăng tin và tỉnh, đơn vị khác chỉ thấy dòng của mình; hồ sơ đang công khai chưa có tin | Chỉ đọc; lọc theo `reader_tenant_id` |
| `facility_rollup` (view) | Mỗi cơ sở đang dùng của xã có tenant cha một dòng: mã, tên, tọa độ, phần vượt của cả xã | Chỉ đọc; chỉ vai trò `rollup_reader` của tenant cha đọc ([ADR 0020](../../docs/adr/0020-facility-locations.md)) |

Khóa ngoại ghép kèm `tenant_id` làm CSDL tự chặn việc nối tòa, phòng hay phân công vào cơ sở của xã khác, dù lớp
API có lọt. Mọi quyền Hasura lọc theo tenant trong token trước, rồi xét phân công
([ADR 0015](../../docs/adr/0015-assignment-as-data.md)):

| Vai trò | Được làm |
|---|---|
| `user` | Thấy cơ sở có phân công của mình cùng tòa, phòng của nó; nhiệm vụ `custodian` sửa cơ sở chưa thanh lý (không đặt được `disposed`), thêm, sửa, xóa tòa và phòng; đọc phân công của chính mình |
| `manager` | Chỉ đọc toàn xã; danh mục cơ sở và bản đồ trên giao diện đọc bằng vai trò này khi người xem có nó |
| `tenant_admin` | Đọc, ghi toàn xã: thêm cơ sở (nút "Thêm cơ sở"), sửa và thanh lý mọi cơ sở; thêm, xóa phân công. Không vai trò nào xóa cơ sở |

Vai trò khác `user` gửi kèm header `X-Hasura-Role`. Cột `tenant_id` không nhận từ dữ liệu gửi lên mà gán từ token.
Mọi bảng xã nhập gắn nhật ký thay đổi (`core.audit_attach`, ADR 0009): mỗi thao tác qua Hasura ghi lại `sub` của
token và vai trò.

Biên chế, diện tích chuyên dùng và hai view diện tích không gắn với cơ sở nên không xét phân công: mọi vai trò
trong xã đọc được; `user` và `tenant_admin` sửa được biên chế, diện tích chuyên dùng.

Mỗi cơ sở có quan hệ `summary` tới dòng `area_summary` của xã mình, nên đọc được phần vượt của xã cùng với cơ sở
(ví dụ để tô màu cơ sở trên bản đồ) mà quyền vẫn là quyền của từng bên.

## Trợ lý

Mục menu "Trợ lý" (`ask`, `assistant/ask.yaml`, [ADR 0099](../../docs/adr/0099-routed-assistant-screen.md)) mở màn hình
"Trợ lý": một ô hỏi cho cả số liệu của xã và văn bản; trợ lý chọn đường cho từng câu, người hỏi đổi được bằng một lần
bấm.

### Hỏi dữ liệu

Màn hình có ba câu mẫu dữ liệu ([ADR 0027](../../docs/adr/0027-data-assistant-guarded-graphql.md)): phần vượt của
xã, cơ sở mình phụ trách, cơ sở dôi dư. Bấm là chạy câu GraphQL chỉ đọc trên view `area_summary` và bảng `facilities`
bằng token người hỏi, nên cán bộ chỉ thấy số của xã mình và cơ sở mình được phân công; kết quả là bảng kèm câu truy
vấn đã chạy. Tên cơ sở hiện nguyên văn trong ô, dù chứa chữ trông như lệnh. Smoke của gói kiểm cán bộ xã Thanh Đông
hỏi đúng mã cơ sở của xã Thanh Tây không nhận dòng nào, câu xóa biên chế bị guard chặn, và nhật ký câu hỏi không chứa
dòng dữ liệu.

### Hỏi văn bản

Câu hỏi về văn bản ([ADR 0021](../../docs/adr/0021-document-assistant.md)) được trả lời bằng câu trích nguyên văn
của hai văn bản ở `knowledge/`, mỗi đoạn là một khoản, một điểm được sửa riêng, hay một dòng của phụ lục:

| Tệp | Văn bản | Các đoạn |
|---|---|---|
| `nd-155-2025.yaml` | NĐ 155/2025/NĐ-CP | Điều 3 tới 7; Phụ lục II STT 6 tới 10 (các dòng có chức danh cấp xã) |
| `nd-369-2026.yaml` | NĐ 369/2026/NĐ-CP | Điều 2 khoản 1, 2 (sửa khoản 2, 3 Điều 3 NĐ 155); Điều 3 (Điều 3a khoản 1 tới 4 bổ sung vào NĐ 155); Điều 4 (Điều 3b khoản 1 tới 4); Điều 5, 6, 7 (sửa Điều 5, 6, 7 NĐ 155); Điều 10 khoản 2 tới 4; Điều 11 khoản 1; Phụ lục STT 1 tới 10 và Ghi chú |

Điều 3a, 3b chỉ có nguyên văn trong NĐ 369, nên nằm ở văn bản NĐ 369 cho khớp mã băm của tệp đó; nhãn đoạn ghi điều,
khoản của NĐ 155 mà đoạn trở thành. Đoạn của NĐ 155 đã hết hiệu lực khai `superseded_by` và trợ lý không trích:

- khoản hay điểm được NĐ 369 viết lại trỏ tới đoạn viết lại nó; điểm được sửa riêng (Điều 6 khoản 1 điểm đ, Điều 7
  khoản 1 điểm a, d) tách thành đoạn riêng để phần còn lại của khoản vẫn được trích;
- khoản chỉ bị thay hay bỏ một cụm từ (Điều 4 khoản 2, Điều 5 khoản 1, Điều 7 khoản 3, 4) và khoản 5 Điều 3 bị bãi
  bỏ trỏ tới khoản của Điều 10 NĐ 369 nêu việc đó;
- các dòng Phụ lục II trỏ tới Điều 10 khoản 4 NĐ 369, khoản thay Phụ lục I, II bằng Phụ lục mới. Phụ lục mới xếp
  theo nhóm, bậc của Quy định 368-QĐ/TW và không ghi tên chức danh cấp xã; văn bản đang có hiệu lực trong kho không có
  số m² cho chủ tịch, phó chủ tịch xã, chỉ có căn cứ xác định (khoản thay phụ lục, Điều 3 khoản 2 sửa bởi NĐ 369).

Chưa nạp: Điều 1, 2, 8 tới 15 NĐ 155 và Phụ lục I, Phụ lục II STT 1 tới 5 (chức danh trung ương, cấp tỉnh); Điều 1,
8, 9, Điều 10 khoản 1, Điều 12 (chuyển tiếp) NĐ 369; Quy định 368-QĐ/TW và NĐ 186/2025.

Nguồn là tệp PDF trên datafiles.chinhphu.vn ghi ở `source.url`, tải ngày 2026-11-27; `source.sha256` là SHA-256 của
tệp tải về. Hai tệp là bản quét có chữ ký số, không có lớp chữ: chữ lấy bằng `pdftoppm` và `tesseract -l vie`, rồi
soát từng dòng với ảnh trang 300 dpi (NĐ 155 trang 2 tới 6, 16, 17; NĐ 369 trang 1 tới 9, 12, 13, 15, 16), sửa lỗi dấu,
số và ký hiệu của OCR theo ảnh; ô diện tích của bảng đọc từ ảnh, không lấy từ OCR. Phần sửa đổi trong bản gốc đặt trong ngoặc kép; `text` bỏ ngoặc kép bao ngoài và số khoản ở đầu
(số nằm ở nhãn); "m" kèm số 2 viết trên được ghi là "m²".

## Bảng điều hành

Mục menu "Bảng điều hành" (`dashboard`, `dashboards/overview.yaml`, [ADR 0033](../../docs/adr/0033-dashboard-component.md))
hiện diện tích được phép, đang dùng, phần vượt và dôi dư của cả xã (`area_summary`), số cơ sở theo trạng thái
(`facility_status_counts`), diện tích theo loại (`area_by_type`), biên chế và diện tích chuyên dùng. Khối diện tích là
khối chính, số lớn trên cùng, có vòng đo phần trăm đang dùng so với được phép (cột `in_use_percent` của
`area_summary`); thẻ phần vượt lớn hơn 0 tô đỏ kèm chữ "Vượt định mức", thẻ chưa phân công, bước hay việc quá hạn lớn
hơn 0 cũng có màu và chữ; biểu đồ độ ẩm có thang tới 100 ([ADR 0049](../../docs/adr/0049-bento-dashboard.md)). Khối
chỉ hiện số liệu; cách tính ghi ở `method` cho người viết gói, không hiện trên trang
([ADR 0045](../../docs/adr/0045-readable-dashboard.md)). Số tính cho cả xã, kể cả với cán bộ chỉ được phân công một phần cơ sở. Lãnh đạo xã
(`manager`) thấy thêm số cơ sở chưa có người phụ trách, chưa có người duyệt (`facility_coverage`). Tỉnh
(`rollup_reader`) thấy biểu đồ và bảng số của từng xã con (`area_rollup`); các xã không được cộng lại.

Khối đọc qua API của lõi ([ADR 0035](../../docs/adr/0035-case-counts-and-device-readings-on-dashboards.md)): lãnh đạo xã
thấy số hồ sơ rà soát (tổng và theo bước) và số hồ sơ kiểm tra kho do luật ngưỡng mở, do workflow-api đếm; số đó là số
hồ sơ, không phải số lần đo vượt ngưỡng. Mọi người thấy số việc rà soát đang chờ chính mình và độ ẩm mới nhất của từng
thiết bị của xã.

## Báo cáo rà soát diện tích

Mục menu "Báo cáo rà soát diện tích" (`area-report`, `reports/area-review.yaml`,
[ADR 0103](../../docs/adr/0103-report-templates.md)) điền số của cả xã từ `area_summary` (được phép, đang dùng, phần
vượt, dôi dư) và bảng các cơ sở đang dùng từ `facilities` kèm computed field `clear_area_m2` (tổng diện tích thông thủy
của cơ sở, hàm SQL trong migration `20261208120000_facility_clear_area.sql`), đều bằng vai trò `user` của người xuất.
Cán bộ chỉ thấy cơ sở được phân công trong bảng, còn số ở đoạn văn tính cho cả xã. Tên xã ở phần đầu lấy từ đơn vị
của người xuất.

## Diện tích được phép và phần vượt

Căn cứ: Nghị định 155/2025/NĐ-CP, sửa đổi, bổ sung bởi Nghị định 369/2026/NĐ-CP (hiệu lực 11/11/2026). View
`area_summary` tính cho từng xã:

- Làm việc: tổng số người theo biên chế nhân mức m² của dòng phụ lục (Điều 5; phụ lục của NĐ 369 thay Phụ lục I, II
  của NĐ 155). Chức danh nào thuộc dòng nào do xã xác định theo Quy định 368-QĐ/TW hoặc văn bản của cấp có thẩm
  quyền (Điều 3 khoản 2, sửa bởi NĐ 369): phụ lục không ghi tên chức danh cấp xã, nên gói không tự suy ra.
- Sử dụng chung: bằng phần làm việc, mức tối đa 100% (Điều 6 khoản 2 điểm a, sửa bởi NĐ 369). Phần bù theo diện tích
  tối thiểu của Tiêu chuẩn quốc gia (điểm b) chưa tính.
- Chuyên dùng: tổng các dòng `specialized_allowances` (Điều 7).
- Đang dùng: tổng diện tích thông thủy các phòng của mọi cơ sở `in_use` (Điều 3 khoản 3, sửa bởi NĐ 369: tính trên
  tổng các trụ sở). Cơ sở `surplus` cộng riêng vào `surplus_m2`; cơ sở `disposed` không vào số nào.
- Phần vượt: đang dùng trừ được phép, không âm.

Địa chỉ và SHA-256 của bản gốc hai văn bản ghi ở `source` của `knowledge/nd-155-2025.yaml` và
`knowledge/nd-369-2026.yaml` (mục Trợ lý).

## Quy trình rà soát

`bpmn/facilities-review.bpmn20.xml` (khóa `facilities-review`). Cán bộ mở một cơ sở trong mục "Cơ sở nhà, đất",
bấm "Lập hồ sơ rà soát", xem lại các giá trị rồi gửi (nút khai trong `catalog/facilities.yaml`,
[ADR 0026](../../docs/adr/0026-start-process-from-catalog-row.md)). Hồ sơ mang các biến `title` (tên cơ sở),
`facilityId` (id của cơ sở) và `excessM2` (phần vượt tiêu chuẩn, định mức, m²). Người có vai trò `manager` trong cùng
xã duyệt; người lập không tự duyệt được.

`excessM2` là phần vượt của cả xã trong view `area_summary`, đọc qua quan hệ `summary` của cơ sở, nên mọi cơ sở
trong một xã mang cùng số. Lý do: diện tích đang dùng tính trên tổng các trụ sở (Điều 3 khoản 3 NĐ 155/2025/NĐ-CP,
sửa bởi NĐ 369/2026/NĐ-CP, mục trên), không tính riêng từng cơ sở.

- **Phần vượt từ ngưỡng trở xuống** (`review_report`): duyệt xong là kết thúc ở "báo cáo để tiếp tục sử dụng".
- **Phần vượt trên ngưỡng** (`review_publish`): duyệt xong thì công khai trong thời hạn, không có bước nào cho người
  dùng. Hết hạn thì `manager` của xã làm bước `submit`, trình người có thẩm quyền kèm đơn vị đề nghị nhận chọn từ các
  đăng ký nhận (mục dưới); rồi người
  có thẩm quyền theo bảng phân cấp làm bước `decide`, ghi nhận quyết định, và hồ sơ kết thúc ở "đã có quyết định".
- **Phần vượt thiếu hay âm:** đi nhánh công khai.
- **Phần vượt không đọc được thành số:** không lập được hồ sơ, API quy trình trả 502.

Nhánh được chọn ngay khi lập hồ sơ, trước bước duyệt: người duyệt gửi kèm biến khi duyệt cũng không đổi được nhánh.

```
lập hồ sơ ─┬─ vượt ≤ ngưỡng ─ review_report ─┬─ duyệt ─── báo cáo để tiếp tục sử dụng
           │                                 └─ trả lại ─ trả lại
           └─ vượt > ngưỡng, ── review_publish ─┬─ duyệt ─── công khai (hẹn giờ) ─ submit ─ decide ─ đã có quyết định
              thiếu hay âm                      └─ trả lại ─ trả lại
```

### Tin công khai và đăng ký nhận

Trong thời hạn công khai ([ADR 0069](../../docs/adr/0069-public-notices-and-receive-requests.md)), người duyệt của xã
đăng tin ở mục "Đăng tin công khai" (`forms/notice.yaml`) với các nội dung của NĐ 155/2025/NĐ-CP Điều 3a khoản 3 điểm a.
Người đăng chỉ chọn hồ sơ; cơ sở của tin là cơ sở của hồ sơ, do CSDL điền.
Mục "Tin công khai" (`catalog/notices.yaml`) là bản sao của tin trên Cổng thông tin điện tử của UBND tỉnh, nơi công
khai theo luật: xã đăng tin, các xã cùng tỉnh và tỉnh thấy tin; mẫu tin sinh từ dữ liệu, tải về được thành tệp `.txt`.
Đơn vị cùng tỉnh đăng ký nhận trên tin; đơn vị thuộc chính xã đăng tin đăng ký từ tenant của xã, ghi tên đơn vị. CSDL
so `now()` với hạn workflow-api ghi cho bước `publication`, nên đăng ký sau hạn bị từ chối dù trình duyệt gửi gì.

Ở bước `submit`, ô "Đơn vị đề nghị nhận" liệt kê đăng ký của hồ sơ theo thứ tự ưu tiên của điểm c: đăng ký người
duyệt ghi phù hợp cả công năng lẫn diện tích, rồi chưa ghi, rồi không phù hợp; trong cùng mức, đơn vị thuộc xã (bậc 2)
trước đơn vị thuộc phạm vi của tỉnh (bậc 3), rồi đăng ký sớm hơn. Tiêu chí thứ nhất do người ghi trên đăng ký, hai diện
tích hiện cạnh nhau; không đăng ký nào bị tự loại. Nhãn của đăng ký được chọn ghi vào biến `recipient` và hiện ở bước
`decide`. Đơn vị tỉnh khác (thứ tự thứ năm) cần đề nghị của Chủ tịch UBND tỉnh, chưa hỗ trợ. `tests/notices.sh` kiểm
cả luồng khi thời hạn công khai ngắn.

Bước `decide` chỉ có một nút, "Ghi nhận quyết định", với nội dung quyết định ở trường `decision`; sau bước này không
có cổng rẽ nhánh. Người lập không tự quyết định hồ sơ của mình. Mỗi bước khai trong BPMN trường nó ghi
(`flowable:formProperty`, [ADR 0031](../../docs/adr/0031-step-fields.md)): `decision` và `decided` là trường của
`decide`, nên workflow-api từ chối người lập gửi chúng lúc lập hồ sơ, và người duyệt hay người trình gửi chúng khi
hoàn thành bước của mình. `comment` là trường chung của hai bước duyệt và bước trình, nên bước nào trong ba bước đó
cũng ghi được.

Người lập theo dõi hồ sơ ở mục menu "Hồ sơ rà soát đã lập" (`cases/reviews.yaml`, thành phần `cases`,
[ADR 0032](../../docs/adr/0032-case-tracking-for-initiators.md)): bước đang chờ (kể cả "Công khai"), vai trò hay đơn
vị đang xử lý, các bước đã qua và kết quả, cùng phần vượt (`details` của bước duyệt). Ý kiến, nơi nhận và quyết định
là trường của bước nên không hiện cho người lập.

### Bảng phân cấp của bước quyết định

Vai trò làm bước `decide` không viết trong BPMN mà lấy từ bảng phân cấp của xã
([ADR 0028](../../docs/adr/0028-step-authority-table.md)): BPMN ghi `candidateGroups="${authority_decide}"`,
workflow-api chọn dòng lúc lập hồ sơ và đặt biến `authority_decide`. Dòng mặc định ở
`authorities/facilities-review.yaml`, khai trong `authorities` của `app.yaml`:

| Mã dòng | So biến | Ngưỡng | Vai trò | Vai trò được chọn | Phạm vi |
|---|---|---|---|---|---|
| `default` | | | `manager` | `manager`, `tenant_admin` | xã của hồ sơ |
| `province` | `excessM2` | 1000 (minh họa) | `manager` | `manager` | tỉnh, tenant cha của xã |

- **Ai sửa:** `tenant_admin` của tỉnh (tenant cha), trên trang "Phân cấp thẩm quyền" hay qua GraphQL, chỉ cột `role`
  và `above` của dòng thuộc xã con, và chỉ trong các vai trò được chọn
  ([ADR 0086](../../docs/adr/0086-authority-table-page.md)). Quản trị xã không sửa được bảng của chính xã mình. Cài lại
  gói giữ vai trò và ngưỡng tỉnh đã sửa.
- **Đổi một dòng thì hồ sơ lập sau đi theo dòng mới; hồ sơ đã lập giữ vai trò cũ**, kể cả khi dòng được đổi lại.
- **Bước quyết định cần OTP với mọi vai trò.** `manager` luôn có OTP. Giao bước cho vai trò khác, ví dụ
  `tenant_admin`, thì người vận hành gán vai trò `otp_required` của client `mortise-web` cho tài khoản nhận bước; bản
  demo có `admin2.a`. Tài khoản cùng vai trò mà không có nó (`admin.a`) thấy việc nhưng bị từ chối khi hoàn thành.
- **Dòng `province`: bước quyết định thuộc thẩm quyền của tỉnh** khi phần vượt trên 1000 m²
  ([ADR 0029](../../docs/adr/0029-parent-completes-delegated-step.md)). 1000 m² là ngưỡng minh họa, không lấy từ văn bản
  nào: chưa đối chiếu được văn bản đặt mức phần vượt chuyển hồ sơ lên cấp khác; quản trị tỉnh sửa `above` của dòng ở
  từng xã. Mọi hồ sơ tới `decide` đã vượt trên ngưỡng công khai hoặc thiếu số liệu, nên ngưỡng từ 300 m² trở xuống là
  mọi bước quyết định thuộc về tỉnh. Hồ sơ thiếu hay âm `excessM2` coi như vượt mọi ngưỡng (ADR 0028), nên tới tỉnh. Xã
  Thanh Đông của dữ liệu demo vượt 420 m², bước quyết định vẫn ở xã.
- **Tỉnh chỉ thấy bước của tỉnh.** `manager.tinh` thấy và hoàn thành `decide` của hồ sơ xã con, cùng mọi biến
  của hồ sơ ở bước đó; không thấy bước duyệt, bước trình, không đọc được trạng thái hồ sơ, không đọc được bảng cơ sở
  của xã. Người của xã khác và của tỉnh khác nhận 404; bản demo chỉ có một tỉnh nên trường hợp tỉnh khác chỉ có ở
  kiểm thử đơn vị của workflow-api.

`tests/workflow.sh` kiểm: quản trị tỉnh (`admin.tinh`) đổi dòng của xã Thanh Đông sang `tenant_admin`, hồ sơ lập sau có
bước `decide` ở `tenant_admin`, hồ sơ lập trước vẫn ở `manager`; `admin.a` không sửa được bảng và bị từ chối ở bước
`decide` vì thiếu OTP; `admin2.a` và `manager.a` đăng nhập kèm OTP thì ghi nhận được quyết định. Bài đặt lại dòng về
`manager` ngay sau khi lập hồ sơ thứ hai. Bài cũng kiểm lập hồ sơ kèm `decision`, và hoàn thành bước `submit` kèm
`decision`, đều nhận `400`. Hồ sơ thứ ba vượt 1500 m²: `manager.tinh` không thấy bước duyệt và bước trình của nó, thấy
và ghi nhận được bước `decide`; `manager.a` và `manager.b` không thấy bước đó và nhận 404 khi gửi thẳng mã task;
trạng thái hồ sơ trả 404 với tỉnh.

Ngưỡng và thời hạn là `settings` trong `app.yaml` (ADR 0019): `review_threshold_m2: 300`, `publication_period: P30D`
theo Điều 3a khoản 2, 3 NĐ 155/2025/NĐ-CP, bổ sung bởi Điều 3 NĐ 369/2026/NĐ-CP. Demo và CI ghi đè thời hạn khi cài:
`make app-install APP=facilities-commune SETTINGS=publication_period=PT20S`.

**Giới hạn:**

- `excessM2` do trình duyệt đọc từ `area_summary` lúc bấm nút rồi gửi đi. Người gọi thẳng API vẫn gửi được số khác,
  nên người duyệt đối chiếu với hồ sơ. Quy trình chưa tự lấy phần vượt ở phía máy chủ; đó là việc sau.
- Lập hai hồ sơ cho cùng một cơ sở không bị chặn. Bấm đúp trong cùng hộp xác nhận chỉ tạo một hồ sơ.
- Người lập khai thấp `excessM2` là né được dòng `province`, tức hồ sơ ở lại xã thay vì lên tỉnh, vì `excessM2` do
  người lập gửi (ADR 0028, giới hạn đã biết). Người có thẩm quyền của xã phải đối chiếu với hồ sơ.
- Với dòng mặc định, cùng một `manager` của xã làm được cả bước trình lẫn bước quyết định: quy tắc người lập không tự
  duyệt chỉ loại người lập.
- Biến người lập gửi (`title`, `facilityId`, `excessM2`) không phải trường của bước nào, nên người hoàn thành bước sau
  vẫn ghi đè được chúng qua API ([ADR 0031](../../docs/adr/0031-step-fields.md)): workflow-api chỉ chặn trường của
  bước. Nhánh và người nhận bước quyết định đã chọn lúc lập hồ sơ nên không đổi, nhưng tên, cơ sở và phần vượt hiện
  trên hồ sơ thì đổi được.
- Mọi hồ sơ rà soát, kể cả nhánh báo cáo, cần xã có dòng trong bảng phân cấp: xã tạo sau khi cài gói nhận `409` khi
  lập hồ sơ cho tới khi chạy lại `make app-install APP=facilities-commune`.

## Cài và gỡ

Cần lõi đang chạy và đã `make seed`. Cài gói chạy migration, áp quyền Hasura, nạp bảng phân cấp mặc định, deploy quy
trình cho mọi xã, nạp khai báo bước và menu:

```bash
make app-install APP=facilities-commune                  # P30D theo app.yaml: smoke không chờ hết hạn công khai
make app-install APP=facilities-commune SETTINGS=publication_period=PT20S   # demo, CI: thời hạn 20 giây
make seed-demo                                           # dữ liệu demo hai xã (seed/demo.yaml), qua cổng
make app-smoke APP=facilities-commune                    # kiểm qua cổng
make app-status APP=facilities-commune                   # migration nào đã áp
make app-uninstall APP=facilities-commune CONFIRM=yes    # XÓA dữ liệu của gói ở mọi tenant; lõi vẫn qua smoke
```

Gói đã cài thì `make seed` áp lại quyền của gói và `make smoke` báo lệch nếu ai sửa tay trên Hasura, như bảng của
lõi. CI cài gói, chạy smoke của gói, chạy `make seed` và `make smoke` khi gói đang cài, rồi gỡ gói và chạy lại
`make smoke`.

## Kiểm tra kho lưu trữ

Luật `rules/archive-humidity.yaml` (ADR 0018): độ ẩm (`humidity`) của một thiết bị trong xã lớn hơn 75% liên tục 5
phút thì lõi mở quy trình `archive-inspection` cho xã đó; người duyệt (`manager`) của xã thấy việc "Kiểm tra kho lưu
trữ" trên bảng việc và ghi kết quả kiểm tra. Còn việc chưa xử lý thì không mở thêm. Ngưỡng 75% và 5 phút là số minh
họa, không lấy từ quy định hay tiêu chuẩn nào.

Thử trên bản cài demo (đã chạy ngày 2026-11-21: sau khoảng 5 phút `manager.a` có việc "Kiểm tra kho lưu trữ:
archive-01"):

```bash
make simulate ARGS="--set xa-a/archive-01:humidity=78"   # giữ độ ẩm kho xã Thanh Đông ở 78%, dừng bằng Ctrl+C
```

## Chưa có

Phần bù diện tích sử dụng chung theo Tiêu chuẩn quốc gia; diện tích sử
dụng chung khi nhiều cơ quan chung một trụ sở (Điều 6 khoản 2 điểm a, sửa bởi NĐ 369).

## Dữ liệu demo

`seed/demo.yaml` là dữ liệu hư cấu của hai xã thuộc "Tỉnh Thanh Lam": tổng diện tích thông thủy của cơ sở đang dùng là
1.000 m² (xã Thanh Đông), 730 m² (xã Thanh Tây); xã Thanh Tây còn một trụ sở cũ dôi dư 250 m², tính riêng. Biên chế hư cấu chỉ dùng hai dòng phụ lục
có ghi thẳng chức danh (STT 9 chuyên viên chính 20 m², STT 10 chuyên viên 15 m²); kết quả: xã Thanh Đông được phép
580 m², vượt 420 m²; xã Thanh Tây được phép 600 m², vượt 130 m². `make seed-demo` nạp qua cổng bằng tài khoản quản trị của từng xã (`admin.*`, `seed/load.py`) rồi
phân công `user.*` phụ trách mọi cơ sở của xã mình; chạy lại không tạo bản trùng; smoke của gói kiểm các số này khi đã
nạp. Vị trí của các cơ sở cũng hư cấu: nằm trong ranh giới tự vẽ của xã mình, trên nền bản đồ của một vùng nông thôn có
thật, ở chỗ trống ven đường ([ADR 0020](../../docs/adr/0020-facility-locations.md)); chạy lại `make seed-demo` thì cơ sở
đã nạp từ trước nhận tọa độ mới.

Mục `menu` `facilities` trong `app.yaml` khai cấu hình danh mục, được `make check-fast` kiểm theo schema. Cài gói
thì mục "Cơ sở nhà, đất" hiện trên menu của giao diện và mở danh sách cơ sở → tòa → phòng dựng từ
`catalog/facilities.yaml`; gói không có mã giao diện riêng. Danh mục khai `role: [manager, tenant_admin, user]`:
lãnh đạo xã và quản trị xã đọc danh sách, chi tiết, tòa và phòng bằng vai trò của mình nên thấy mọi cơ sở của xã; cán
bộ thấy cơ sở mình được phân công. Nút sửa, thêm vẫn gửi bằng vai trò của biểu mẫu, nên lãnh đạo không ghi được.

Mục `menu` `map` mở bản đồ trụ sở dựng từ `map-layers/facilities.yaml` ([ADR 0024](../../docs/adr/0024-map-component.md)),
trên nền bản đồ của bản cài (`make basemap`, [ADR 0056](../../docs/adr/0056-self-hosted-osm-basemap.md)), chưa có thì
nền trơn. Ranh giới và tên hai xã tô nhạt dưới các điểm; khung tự căn để thấy trọn xã có trụ sở của người xem. Dưới bản
đồ luôn có dòng ghi ranh giới, tên xã và vị trí là hư cấu.

- Lớp "Trụ sở đang dùng": cơ sở người xem thấy được, tô theo phần vượt của xã (quan hệ `summary`): xanh khi không
  vượt, đỏ khi vượt. Hai lớp của xã khai `role: [manager, tenant_admin, user]` như danh mục: lãnh đạo, quản trị xã
  thấy mọi cơ sở của xã, cán bộ thấy cơ sở mình được phân công.
- Lớp "Cơ sở dôi dư": màu xám, vì cơ sở dôi dư không tính vào phần vượt.
- Lớp "Trụ sở đang dùng của các xã": đọc view `facility_rollup` với vai trò `rollup_reader`, nên chỉ hiện cho
  `leader.tinh`.

Cơ sở chưa có tọa độ không có trên bản đồ; trang báo số dòng như vậy.
