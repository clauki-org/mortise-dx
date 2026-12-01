<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0093. Tìm toàn văn chung trong quyền của người hỏi

- Trạng thái: Đề xuất
- Ngày: 2026-12-01

## Bối cảnh

Mỗi danh mục có ô "Tìm" riêng (`list.search`, `_ilike` trên vài cột), nhưng không có chỗ tìm chung: người dùng phải
biết dòng cần tìm nằm ở ứng dụng nào, mục nào, và phải gõ đúng dấu tiếng Việt. Đề yêu cầu một cỗ máy đánh chỉ mục toàn
văn ở Tầng 1 và tìm kiếm toàn văn ở không gian [I].

Ràng buộc:

- Kết quả chỉ gồm dòng người hỏi được xem, theo cùng quyền dòng và cột của Hasura như mọi truy vấn khác. Quyền dòng của
  gói không chỉ là tenant: ở gói cơ sở vật chất xã, vai trò `user` chỉ thấy cơ sở được phân công.
- Không dịch vụ nào có quyền đọc riêng để tìm thay người dùng.
- Lõi và Tầng 2 không biết bảng nào của gói đáng tìm; gói khai.
- Gõ không dấu phải khớp chữ có dấu ("truong mam non" khớp "Trường mầm non").

Các lựa chọn đã xét:

| Lựa chọn | Đánh giá |
|---|---|
| Máy tìm riêng (OpenSearch, Meilisearch) nạp dữ liệu của mọi gói | Loại: phải chép quyền dòng của từng gói sang máy tìm, và dịch vụ nạp cần quyền đọc mọi tenant |
| Một hàm chung của Tầng 2 trả kết quả của mọi bảng | Loại: kết quả là kiểu riêng, Hasura không áp được quyền của bảng gốc; quyền dòng phải viết lại trong hàm |
| Cột chữ chuẩn hóa sinh sẵn trên bảng, tìm bằng `_ilike` qua Hasura | Khớp chuỗi con chứ không theo từ, cách bỏ dấu phải viết hai lần (SQL và trình duyệt), cột mới vào nhật ký thay đổi |
| Chỉ mục toàn văn của PostgreSQL trên từng bảng, hàm tìm trả kiểu dòng của bảng, đăng ký trong Hasura | Chọn: Hasura áp đúng quyền đọc của bảng lên kết quả; bỏ dấu một lần trong CSDL |

## Quyết định

**Chuẩn hóa và câu tìm (Tầng 2, `platform/schema/migrations/20261206130000_full_text_search.sql`).** Phần mở rộng
`unaccent` của PostgreSQL (có sẵn trong image, chủ CSDL tự bật được). `platform.search_normalize` đưa chữ về NFC, đổi
đ thành d, bỏ dấu, về chữ thường. Tài liệu của một dòng là `to_tsvector('simple', ...)` trên các cột nối lại: cấu hình
`simple` không rút gốc từ, nên không cắt hay bỏ từ tiếng Việt. `platform.search_query` biến chữ gõ thành câu tìm mà mỗi
từ là một tiền tố và mọi từ phải có, tối đa 8 từ.

**Gắn vào bảng của gói.** Migration của gói gọi `platform.search_attach('<lược đồ>.<bảng>', ARRAY[<cột>])`. Hàm tạo:

- chỉ mục GIN trên biểu thức tài liệu, không thêm cột, nên nhật ký thay đổi và view của bảng không đổi;
- hàm `<lược đồ>.<bảng>_search(hasura_session json, q text) RETURNS SETOF <bảng>`, `STABLE`, lọc theo tenant trong
  phiên trước rồi so tài liệu với câu tìm, xếp theo `ts_rank`.

Chỉ nhận bảng thật và cột kiểu chữ. Migration down gọi `platform.search_detach`.

**Quyền.** Gói đăng ký hàm trong `hasura/*.yaml` với `session_argument: hasura_session`.
`scripts/hasura-metadata.py` nay cho tệp của gói khai hàm, chỉ trong lược đồ của gói như bảng; gỡ gói thì bỏ đăng ký
hàm trước bảng. Hasura cho vai trò gọi hàm khi vai trò đọc được bảng kết quả (suy quyền hàm, mặc định), và áp bộ lọc
dòng, cột của vai trò đó lên kết quả. Lọc tenant trong hàm là lớp thứ hai, để giới hạn số dòng của Hasura không bị
dòng của tenant khác chiếm chỗ.

**Khai báo.** Danh mục khai `global_search: { columns, subtitle }` ở cấp ngoài cùng (`contracts/catalog.schema.json`).
`scripts/check-search.py` chạy trong `make check-fast` và bộ cài gói. Nó đòi bốn điều:

- `source` là bảng của gói;
- cột tìm là cột kiểu chữ đã khai trong `fields`;
- `columns` đúng bằng cột mà lần gọi `platform.search_attach` sau cùng trong migration truyền vào;
- `hasura/` đăng ký hàm `<bảng>_search` kèm phiên.

Kiểm thêm: mọi vai trò đọc được bảng đều đọc được mọi cột tìm, cùng khóa, tiêu đề và `subtitle`. Thiếu luật này thì
vai trò không được xem một cột vẫn tìm ra dòng nhờ chữ trong cột đó.

**Giao diện.** Ô "Tìm trong mọi ứng dụng" trên thanh trên cùng (từ cỡ `md`; màn hình hẹp có nút mở trang tìm) mở
`/search?q=`. Trang kết quả lấy nguồn từ mục danh mục có `global_search` mà người xem thấy trên menu, mỗi bảng một
nhóm, mục bị quản trị org ẩn thì không tìm. Mỗi nhóm một truy vấn riêng bằng vai trò `user`, tối đa 10 dòng, mỗi dòng
là liên kết tới chi tiết của danh mục. Gói đã khai: `facilities-commune` (mã, tên, địa chỉ cơ sở) và `bulletin` (tiêu
đề, nội dung tin).

## Hệ quả

- Tìm đi qua cùng cổng, cùng token và cùng quyền Hasura với danh mục; không thêm dịch vụ, không thêm quyền đọc.
- Thêm bảng vào tìm chung là ba chỗ trong gói: migration, `hasura/`, cấu hình danh mục. `make check-fast` bắt chỗ lệch.
- Bỏ dấu làm các từ khác nghĩa trùng nhau: "đồng" và "dòng" cùng là "dong", nên kết quả có thể dư; gõ thêm từ để thu
  hẹp. Ký tự ngoài chữ và số tách từ ở cả tài liệu lẫn câu tìm, nên "155/2025/NĐ-CP" tìm được bằng "155 2025".
- Tìm theo tiền tố từ, không theo chuỗi con: "non" khớp "mầm non" nhưng "amnon" không khớp. Không sửa lỗi chính tả,
  không gợi ý.
- Chỉ danh mục ngoài cùng; bảng con và view tổng hợp chưa tìm được. Hồ sơ quy trình và tệp tìm theo phần bổ sung dưới
  đây.
- Thứ tự theo `ts_rank` nằm trong hàm. Hasura không hứa giữ thứ tự của hàm khi bọc truy vấn, nên giao diện không ghi
  là "khớp nhất".
- Gói cài từ bản cũ cần `make app-install` lại để chạy migration và đăng ký hàm; trước đó nhóm của gói báo lỗi riêng,
  các nhóm khác vẫn hiện.

## Bổ sung 2026-12-02: hồ sơ quy trình và văn bản

Trang kết quả thêm hai nhóm sau các danh mục: "Hồ sơ" và "Văn bản". Mỗi nhóm một truy vấn riêng, lỗi của nhóm này
không làm mất nhóm khác.

**Hồ sơ.** `GET /v1/workflow/cases` nhận thêm `q`, cần `process`. Luật thấy giữ nguyên của trang theo dõi (ADR
0032): chỉ hồ sơ người gọi lập trong tenant của mình, lọc ở Flowable rồi lọc lại trên dòng trả về; không thêm lối
đọc Flowable nào. Flowable không so được chữ bỏ dấu, nên workflow-api đọc lần lượt các trang hồ sơ của người gọi, mới
nhất trước, tối đa 1000 hồ sơ mỗi lần tìm, rồi lọc trong `case_search.py`. Chuẩn hóa chữ giống
`platform.search_normalize` (NFC, đ thành d, bỏ dấu, chữ thường, ký tự ngoài chữ số thành khoảng trắng), mỗi từ là
tiền tố, mọi từ phải có, tối đa 8 từ. Chỉ so với biến khai ở `title` và `details` của khai báo bước
(`platform.workflow_steps` của tenant người gọi), trong số biến người lập được xem (`visible_variables`): so với biến
khác thì kết quả tìm cho đoán được ý kiến của người duyệt mà trang hồ sơ giấu. Còn hồ sơ chưa xét thì kết quả có
`partial: true` và trang kết quả nói rõ. Giao diện chỉ hỏi quy trình của mục theo dõi hồ sơ mà người xem thấy trên menu,
mỗi kết quả mở màn hình hồ sơ ở mục đó. Hồ sơ người xem đang xử lý mà không lập không có trong nhóm này; chúng ở bảng
việc.

**Văn bản.** Migration `platform/schema/migrations/20261208100000_file_text_search.sql` thêm chỉ mục GIN trên tên tệp
cùng chữ mọi trang của `platform.file_texts` (ADR 0092), hàm `platform.file_texts_search(hasura_session, q)` trả
`SETOF platform.file_texts` (lọc tenant trong phiên, rồi Hasura áp quyền đọc của bảng), và computed field `snippet(q)`:
chữ gốc quanh từ khớp đầu tiên trên trang khớp nhiều từ nhất. Không dùng `ts_headline`, vì trên chữ đã bỏ dấu nó trả
chữ không dấu, còn trên chữ gốc thì câu không dấu không khớp. Trang kết quả không đọc `pages`, và chỉ hỏi đoạn trích
cho các tệp nó hiện.

Quyền đọc `file_texts` chỉ lọc theo tenant, như `/v1/files`, trong khi gói có thể giấu dòng gắn tệp với người khác
(thư mục riêng của gói `drive`). Tìm theo từ khóa sẽ làm tệp đó dễ lộ hơn hẳn đọc theo mã tệp. Vì vậy trang kết quả chỉ
hiện tệp khi tìm được chỗ của nó. Chỗ là các danh mục người xem thấy trên menu có phần tài liệu đính kèm
(`detail.documents`, ADR 0041), ở mọi tầng con. Với mỗi chỗ, trang đọc dòng nối có các tệp khớp, rồi đọc dòng chứa tệp và
mọi dòng cha tới dòng ngoài cùng bằng token người xem; dòng nào Hasura không trả thì tệp không có chỗ đó. Liên kết mở chi tiết của dòng gắn tệp, nơi
có nút tải và "Xem chữ". Trang xin 50 tệp khớp rồi giữ 10 tệp đầu có chỗ, vì tệp bị bỏ sẽ chiếm chỗ của tệp mở được.
Đây là lớp lọc của giao diện trên quyền đã có, không phải bảo đảm mới ở API: ai gọi thẳng hàm tìm vẫn nhận mọi tệp của
tenant, như khi đọc thẳng `file_texts` hay `/v1/files` hôm nay. Đoạn trích kèm câu nhắc chữ máy nhận dạng có thể sai so
với bản gốc.

Hệ quả của phần bổ sung:

- Chỉ tệp có dòng trong `file_texts` tìm được, tức ảnh và PDF đã qua dịch vụ `ocr` (profile `ocr`). Chưa bật dịch vụ
  hay tệp văn phòng thì nhóm "Văn bản" không có gì. Không đăng ký `core.files` trong Hasura để tìm tên mọi tệp: đó là
  một danh sách mọi tệp của tenant mà hôm nay chưa có.
- Tệp không gắn vào dòng danh mục nào người xem thấy (tệp đính kèm trong biến của hồ sơ chẳng hạn) không hiện.
- Hồ sơ cũ hơn 1000 hồ sơ mới nhất của người lập không được xét; số này là giới hạn chọn trước, chưa đo thời gian tìm.
- Nhóm "Hồ sơ" cần CSDL (đọc khai báo bước) ngoài Flowable; CSDL lỗi thì nhóm báo lỗi, danh sách theo dõi vẫn chạy.

## Bổ sung 2026-12-02: tìm trong tệp qua dòng nối

Phần "Văn bản" ở trên ghi rằng chỉ giao diện lọc tệp theo chỗ, còn ai gọi thẳng `platform_file_texts_search` vẫn nhận
mọi tệp của tenant. Phần này thay đoạn đó: lọc nay ở API, theo quyền của bảng nối (ADR 0092, bổ sung cùng ngày).

- `platform.file_texts_search` không còn đăng ký trong Hasura; `scripts/hasura-metadata.py apply` bỏ đăng ký hàm của
  lược đồ `core`, `platform` mà tệp khai báo của lõi không khai, nên bản cài nâng cấp không giữ hàm cũ trên API.
- Migration `platform/schema/migrations/20261208110000_file_text_links.sql` thêm `platform.file_text_attach(<bảng
  nối>, <cột tệp>)`, như `search_attach`: hàm sinh `<lược đồ>.<bảng nối>_file_search(hasura_session, q)` trả
  `SETOF <bảng nối>`, gồm dòng nối có tệp khớp, giữ thứ tự xếp hạng của `platform.file_texts_search` (chỉ mục, cách
  chuẩn hóa không đổi). Hasura áp quyền đọc của bảng nối lên kết quả. Gói đăng ký hàm với `session_argument`.
- Trang kết quả gọi hàm này một lần cho mỗi bảng nối của các chỗ có tài liệu đính kèm, rồi vẫn đọc dòng chứa tệp và
  mọi dòng cha để có đường mở tệp (bảng nối có thể cho đọc rộng hơn dòng chứa tệp). Đoạn trích đọc qua quan hệ
  `file_text` của cùng bảng nối, chỉ cho các tệp được hiện.
- Thứ tự giữa các bảng nối theo thứ tự chỗ trên menu, trong một bảng nối theo hàm tìm; `FILE_FETCH` (50) tính cho
  từng bảng nối.
