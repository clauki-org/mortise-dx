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
- Chỉ danh mục ngoài cùng; bảng con, view tổng hợp, hồ sơ quy trình (ở Flowable) và tệp chưa tìm được.
- Thứ tự theo `ts_rank` nằm trong hàm. Hasura không hứa giữ thứ tự của hàm khi bọc truy vấn, nên giao diện không ghi
  là "khớp nhất".
- Gói cài từ bản cũ cần `make app-install` lại để chạy migration và đăng ký hàm; trước đó nhóm của gói báo lỗi riêng,
  các nhóm khác vẫn hiện.
