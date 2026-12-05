<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0081. Nguồn dữ liệu của con số đọc từ catalog của PostgreSQL

- Trạng thái: Chấp nhận
- Ngày: 2026-11-29

## Bối cảnh

Con số trên bảng điều hành là một cột của view trong migration của gói ([ADR 0033](0033-dashboard-component.md)).
"Xem cách tính" ghi view, cột và câu truy vấn đã gửi; bấm số mở các dòng tạo nên số
([ADR 0072](0072-drill-down-and-data-quality.md)). Người xem vẫn không biết view đó đọc từ đâu: số "Diện tích được
phép" của gói cơ sở vật chất xã đi qua view `area_summary`, view đó đọc view `staffing_allowances`, rồi mới tới các bảng
biên chế, định mức, cơ sở, tòa, phòng. Viết tay chuỗi này vào tài liệu thì sẽ lệch ngay khi một migration đổi câu của
view.

Các lựa chọn đã xét:

| Câu hỏi | Lựa chọn | Đánh giá |
|---|---|---|
| Phụ thuộc lấy từ đâu | `pg_rewrite` và `pg_depend` của catalog | Chọn: PostgreSQL tự ghi mỗi khi tạo hay đổi view, nên không ai phải giữ cho khớp |
| | `information_schema.view_table_usage` | Chỉ trả quan hệ mà vai trò đang truy vấn sở hữu; đổi vai trò kết nối của Hasura thì cây rỗng mà không ai báo |
| | Gói khai trong tệp cấu hình | Viết tay, lệch với SQL khi không ai nhớ sửa |
| Đưa ra thế nào | View `platform.relation_lineage` đăng ký trong Hasura | Chọn: quyền khai cùng chỗ và cùng cách kiểm với mọi bảng khác (`make check-fast` buộc lọc theo tenant) |
| | Hàm SQL đăng ký trong Hasura | Làm được (`scripts/hasura-metadata.py` quản lý hàm từ [ADR 0080](0080-semantic-retrieval-pgvector.md)), nhưng view đã đủ và quyền của view kiểm cùng cách với bảng |
| | Đường dẫn mới ở một dịch vụ | Thêm một dịch vụ phải cấp quyền, kiểm token cho điều Hasura đã làm được |
| View trả gì | Cạnh một bước (quan hệ và các quan hệ nó đọc), cây ghép trên trình duyệt | Chọn: câu SQL ngắn, cách ghép cây kiểm được bằng kiểm thử đơn vị |
| | Cả cây cho từng gốc | Lặp dữ liệu theo từng gốc, khó kiểm hơn mà không được gì |
| Ai thấy gì | Quan hệ của gói đã cài và đang bật ở org của người xem, mọi người đăng nhập | Chọn: xem phần Quyết định |
| | Theo quyền đọc dữ liệu của vai trò | Hasura không cho biết vai trò nào đọc được view nào ở mức SQL; muốn làm phải chép quyền của Hasura vào CSDL |

## Quyết định

**Nguồn.** Migration `20261204110000_relation_lineage.sql` của Tầng 2 tạo view `platform.relation_lineage`. Với mỗi
gói trong `platform.apps`, view lấy mọi bảng, view trong lược đồ của gói, rồi lần theo `pg_rewrite` và `pg_depend` tới
các quan hệ mà view đọc, đệ quy, chỉ khi quan hệ đó nằm trong lược đồ của chính gói hay trong `core`, `platform`.
Hiện chưa view nào của gói đọc `platform`; lược đồ đó vẫn được lần theo vì gói được dùng thành phần Tầng 2, và bảng
của Tầng 2 cũng không phải của một gói khác có thể đang tắt. Mỗi
dòng có `tenant_id`, `app`, `source` (tên GraphQL mà Hasura sinh, `<lược đồ>_<quan hệ>`, trùng `graphql.field` của
bảng điều hành và `source` của danh mục), `schema_name`, `relation_name`, `kind` (`table`, `view`,
`materialized_view`), `columns` (tên cột theo thứ tự) và `reads` (các quan hệ đọc trực tiếp, trong cùng phạm vi).
Không có dòng dữ liệu nào, không có câu của view.

**Lược đồ của gói.** `platform.apps` có thêm cột `db_schema`, do bộ cài gói ghi từ `database.schema` của `app.yaml`.
Hợp đồng chỉ buộc tên bắt đầu bằng `app_`, nên không suy ra từ mã gói. Gói cài trước migration này được điền bằng
`app_` cộng mã gói đổi gạch ngang thành gạch dưới, chỉ khi lược đồ đó có thật; lần cài lại sau ghi đúng giá trị của
`app.yaml`.

**Ai thấy gì.** View nối với `platform.apps_by_tenant` và chỉ giữ gói đang bật, nên tenant chỉ thấy quan hệ của gói đã
cài và đang bật ở org của mình. Quyền Hasura cho vai trò `user`, lọc `tenant_id` bằng tenant trong token. Gói chưa cài
hay đang tắt không có dòng nào, kể cả khi lược đồ của nó còn nằm trong CSDL; cạnh từ một gói sang lược đồ của gói khác
bị bỏ, vì gói kia có thể không bật ở org này.

Tên bảng, view và cột là cấu trúc của gói, cùng nội dung với migration công khai trong repo, không phải dữ liệu của
tenant. Vì vậy người đăng nhập thấy cả tên của view mà vai trò của họ không đọc được dữ liệu, ví dụ cán bộ thấy tên
`facility_coverage` dù chỉ lãnh đạo đọc được số của nó. Giới hạn theo gói đã cài vẫn cần: org không cài một gói thì
không có lý do để biết cấu trúc của gói đó có trong CSDL.

**Giao diện.** Khối nguồn graphql của bảng điều hành có mục "Nguồn dữ liệu" ngay dưới "Xem cách tính"; danh sách ngoài
cùng của danh mục có cùng mục ở cuối. Mục đóng sẵn và chỉ đọc khi được mở, một truy vấn cho cả gói. Cây đi từ quan hệ
của khối xuống tới bảng gốc; mỗi mục ghi nhãn, loại, tên kỹ thuật và các cột. Nhãn lấy từ cấu hình danh mục của cùng
gói trên menu của người xem (tiêu đề của danh mục, nhãn của loại con); bảng không có trong danh mục nào mang tên kỹ
thuật. View mà hai nhánh cùng đọc chỉ mở nhánh con ở lần đầu, các lần sau ghi là đã có ở trên. Cây là danh sách lồng
nhau trong phần tử `details`, nên bàn phím và trình đọc màn hình dùng được mà không cần mô hình phím của `role="tree"`.

**Kiểm.** `platform/schema/tests/lineage.sql` (gọi từ `make smoke`) kiểm ở CSDL: gói chưa cài, đang tắt ở một org,
đã gỡ thì không có dòng; thêm cột vào view thì cột đổi theo; view đọc view; cạnh sang gói khác bị bỏ.
`apps/facilities-commune/tests/lineage.sh` kiểm qua cổng chuỗi của `area_summary` và không có quan hệ ngoài gói đang
bật. `lineage.spec.ts` mở mục trên trình duyệt.

## Hệ quả

- Thêm một cột hay đổi câu của view thì cây đổi theo ở lần mở sau, không ai sửa tài liệu.
- Phụ thuộc qua hàm SQL (view gọi một hàm đọc bảng) không có trong `pg_depend`, nên không hiện. Cây không nói view dùng
  cột nào của quan hệ nó đọc, chỉ liệt kê cột của từng quan hệ.
- Cây dừng ở bảng của gói: dữ liệu vào bảng đó từ đâu (biểu mẫu, bộ nạp, quy trình) không có trong catalog.
- Khối nguồn workflow, context không có cây; số của chúng không phải cột của view nào.
- Bản cài đã có gói từ trước được điền `db_schema` theo cách đặt tên hiện có; gói đặt lược đồ khác tên đó thì cây rỗng
  tới khi cài lại gói.
- Mọi người đăng nhập thấy tên mọi bảng, view của gói đang bật. Muốn ẩn theo vai trò thì phải đưa quyền của Hasura vào
  CSDL hay đọc metadata của Hasura, là việc riêng.

## Cập nhật 2026-12-05

Giao diện không còn mục "Nguồn dữ liệu", cả ở khối của bảng điều hành lẫn cuối danh sách của danh mục: mục đó cho mọi
người xem thấy tên bảng, view và cột của gói. `LineageDetails.tsx`, `lineage.ts` và `lineage.spec.ts` đã bỏ. View
`platform.relation_lineage`, quyền của nó trong Hasura và các bài kiểm `lineage.sql`, `tests/lineage.sh` giữ nguyên.
Lời giải thích kèm nguồn chỉ còn ở câu trả lời của trợ lý, trong mục "Chi tiết".
