<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0072. Con số trỏ về bản ghi nguồn và quy ước chỉ số chất lượng dữ liệu

- Trạng thái: Chấp nhận
- Ngày: 2026-11-28

## Bối cảnh

Bảng điều hành ([ADR 0033](0033-dashboard-component.md)) hiện con số do view của gói tính, kèm cách tính và câu truy
vấn đã gửi. Người xem đối chiếu được cách tính nhưng không thấy được các dòng tạo nên số: thẻ "Chưa có người duyệt: 3"
không cho biết đó là ba cơ sở nào. Gói cũng chưa có chỗ nói dữ liệu đang thiếu ở đâu (cơ sở chưa có tọa độ thì không
lên bản đồ, chưa có tòa nhà thì không góp diện tích), dù các số khác dựa vào những dữ liệu đó.

Hai ràng buộc có sẵn quyết định thiết kế:

- Danh mục đọc bằng vai trò mặc định `user`, mà quyền `user` của gói xã chỉ cho thấy cơ sở được phân công cho người
  xem. View của bảng điều hành đếm cho cả xã. Mở danh sách bằng vai trò `user` thì số và danh sách lệch nhau mà không
  ai báo.
- Điều kiện qua quan hệ đổi nghĩa theo vai trò: Hasura lọc dòng của bảng đích bằng quyền của vai trò đang dùng. Với
  `user`, "không có dòng phân công nhiệm vụ duyệt" thành "mình không là người duyệt", vì `user` chỉ đọc dòng phân công
  của chính mình.

Các lựa chọn đã xét:

| Câu hỏi | Lựa chọn | Đánh giá |
|---|---|---|
| Điều kiện của danh sách nằm ở đâu | Danh mục khai điều kiện có tên (`presets`), thẻ trỏ tới tên | Chọn: điều kiện là của bảng mà danh mục đọc, kiểm được với quyền của bảng đó; nhiều thẻ, nhiều nơi dùng chung một tên; đường dẫn chỉ mang tên, không mang điều kiện |
| | Thẻ tự mang where, đưa lên đường dẫn | Ai sửa đường dẫn cũng gửi được bool_exp tùy ý; điều kiện không kiểm được trước khi chạy |
| | Mở rộng `f.<tên>` của ô lọc | Ô lọc chỉ có phép bằng; "không có", "trống" không viết được |
| Danh sách đọc bằng vai trò nào | Vai trò khai trên điều kiện, phải bằng vai trò của khối, và phải thấy mọi dòng của đơn vị | Chọn: người thấy số mở được danh sách, cùng phạm vi dòng; `make check-fast` từ chối khi quyền của vai trò lọc hẹp hơn tenant |
| | Luôn đọc bằng `user`, kèm lời ghi "danh sách có thể ít hơn" | Số và danh sách lệch nhau đúng ở chỗ người xem cần đối chiếu; điều kiện qua quan hệ còn sai nghĩa |
| Dòng của danh sách có mở chi tiết không | Vai trò khác `user` thì không | Chọn: màn hình chi tiết, bảng con, tài liệu đọc bằng `user`; mở ra sẽ báo "không tìm thấy" với cơ sở không được giao |
| | Mang vai trò sang chi tiết | Mọi phần của chi tiết (bảng con, tài liệu, khối, nút) phải đổi vai trò theo; nút sửa vẫn theo quyền ghi của `user` |
| Chỉ số chất lượng tính ở đâu | Cột của view trong migration của gói | Chọn: như mọi số khác của bảng điều hành, thành phần không đếm (ADR 0033) |
| | Đếm trên trình duyệt bằng `_aggregate` | Trái ADR 0033; quyền đọc không nhất thiết cho đếm |

## Quyết định

**Điều kiện có tên.** Cấu hình danh mục có `presets: {<tên>: {label, role?, where}}` ở danh sách ngoài cùng
(contracts/catalog.schema.json). `where` là bool_exp của Hasura trên bảng của danh mục: cột, quan hệ, `_and`, `_or`,
`_not` và các phép `_eq`, `_neq`, `_gt`, `_gte`, `_lt`, `_lte`, `_in`, `_nin`, `_is_null`, `_regex`. Đường dẫn
`?preset=<tên>` chọn điều kiện; tên lạ không áp gì. Điều kiện đi qua biến của truy vấn và cộng với tìm, lọc bằng
`_and`; nút xuất dùng cùng điều kiện, vai trò và ghi nhãn của điều kiện ở đầu tệp. Danh sách hiện nhãn "Đang xem" kèm
nhãn của điều kiện và nút bỏ điều kiện. Mọi lần đọc gửi vai trò của điều kiện (bỏ trống là `user`) trong header
`X-Hasura-Role`; token không có vai trò đó thì danh sách không đọc và báo, không đọc thay bằng `user`. Vai trò khác
`user` thì danh sách chỉ ở dạng bảng (Kanban, Lịch đọc bằng `user`) và dòng không dẫn tới chi tiết, nhãn ghi lý do.
Danh mục trong khối của trang hay bảng đối tượng con không dùng điều kiện.

**Thẻ trỏ về bản ghi nguồn.** Thẻ số của nguồn graphql có `source: {item, preset}` (contracts/dashboard.schema.json):
con số thành liên kết tới danh sách của mục danh mục `item` với `?preset=`, chữ của thẻ không đổi, tên liên kết gồm
nhãn và số. Liên kết không hiện khi mục không trên menu của người xem, khi số chưa có, hay khi khối nằm trong chi tiết
một dòng với attach ([ADR 0068](0068-blocks-in-record-detail.md)): số khi đó chỉ đếm dòng thuộc dòng đang xem, danh
sách thì không.

**Kiểm trước khi chạy.** `scripts/check-drilldown.py`, gọi từ `scripts/contracts.sh package` nên chạy cả ở
`make check-fast`, bộ cài gói và `make overrides-check`, từ chối: cột không nằm trong quyền đọc của vai trò của điều
kiện, quan hệ không khai trong quyền Hasura của gói hay bảng đích không đọc được bằng vai trò đó, phép so ngoài danh
sách trên, khóa hay cột của list.columns mà vai trò đó không đọc được; thẻ trỏ tới mục không phải danh mục, tới điều
kiện không có, điều kiện có vai trò khác vai trò của khối, hay vai trò đó có quyền lọc hẹp hơn tenant ở view của
khối, ở bảng của danh mục hoặc ở bảng đích của một quan hệ mà where đi qua.

**Quy ước chỉ số chất lượng dữ liệu.** Gói khai mỗi chỉ số là một cột của một view, một dòng cho mọi tenant (như
`facility_coverage`), quyền đọc chỉ lọc theo tenant, cho vai trò thấy mọi dòng của đơn vị. Mỗi cột có một điều kiện có
tên viết lại đúng điều kiện mà view đếm, và một thẻ trỏ tới điều kiện đó. Hai bản của một điều kiện (SQL và bool_exp)
được so trên dữ liệu thật: smoke của gói đọc cặp thẻ, điều kiện từ hai tệp cấu hình và so con số với số dòng khớp
where. Gói cơ sở vật chất xã có view `data_quality` (cơ sở chưa có địa chỉ, chưa có tọa độ, chưa có tòa nhà) và
dùng cùng cách cho hai số của khối phân công (chưa có người phụ trách, chưa có người duyệt), đọc bằng vai trò
`manager`. Lọc "chưa có tòa nhà" cần quan hệ `buildings` trên bảng cơ sở; dòng tòa vẫn đi qua quyền của bảng tòa.

## Hệ quả

- Người thấy một con số mở được đúng các dòng tạo nên nó, với cùng phạm vi dòng; `make check-fast` chặn cấu hình làm
  hai bên lệch nhau vì quyền.
- Điều kiện viết hai lần, một trong SQL của view, một trong bool_exp của danh mục. Bước kiểm tĩnh không biết hai bản
  có cùng nghĩa; chỉ smoke của gói trên dữ liệu thật bắt được khi chúng lệch.
- Danh sách mở bằng vai trò khác `user` không dẫn tới chi tiết; người xem bỏ điều kiện để mở dòng được giao. Mang vai
  trò sang màn hình chi tiết là việc riêng nếu cần.
- Danh sách có phân trang; số lớn hơn một trang thì người xem đếm qua nhiều trang, danh sách không hiện tổng số dòng.
- Thẻ của nguồn workflow, context không trỏ về bản ghi: số của chúng không phải dòng của bảng nào.
