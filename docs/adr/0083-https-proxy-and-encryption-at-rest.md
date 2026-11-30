<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0083. Chạy sau proxy HTTPS, mã hóa tệp và bản sao lưu lúc lưu

- Trạng thái: Đề xuất
- Ngày: 2026-11-30

## Bối cảnh

Lõi chỉ nghe HTTP ở cổng APISIX. Đặt một proxy TLS (Caddy) ở cổng 443 phía trước thì đăng nhập hỏng: trang ở
`https://<tên miền>` nhưng tài liệu discovery của Keycloak trả `token_endpoint` dạng `http://<tên miền>:9080`, trình
duyệt chặn và báo "Failed to fetch". Keycloak dựng URL đó từ `X-Forwarded-*` (`KC_PROXY_HEADERS=xforwarded`,
`KC_HOSTNAME_BACKCHANNEL_DYNAMIC`), mà APISIX ghi đè `X-Forwarded-Proto/Host/Port` bằng giá trị nó tự thấy, trừ khi
yêu cầu đến từ địa chỉ trong `apisix.trusted_addresses`. Caddy cũng không gửi `X-Forwarded-Port`; thiếu nó thì APISIX
điền cổng nó nghe.

Tệp người dùng nằm trong tệp volume của SeaweedFS (`*.dat`) dạng rõ: ai có một tệp volume hay bản sao lưu là đọc được
tệp. Bản sao lưu còn chứa bản dump CSDL và `.env` (mọi mật khẩu) dạng rõ.

## Quyết định

**Địa chỉ proxy được tin lấy từ `.env`.** `core/apisix/config.yaml` đặt `trusted_addresses` là
`${{MORTISE_TRUSTED_PROXIES}}`. APISIX 3.19 thay biến trong từng giá trị chuỗi sau khi đọc YAML
(`apisix/cli/file.lua`), nên một biến là một mục: một IP hoặc một CIDR. Schema đòi ít nhất một mục là địa chỉ hợp lệ;
biến rỗng hay thiếu thì APISIX không khởi động (đã thử `apisix init` trên image `3.19.0-debian`). Vì vậy compose
truyền `${MORTISE_TRUSTED_PROXIES:-127.0.0.1}`: mặc định chỉ tin chính container cổng, tức không tin ai bên ngoài.
Caddy chạy trên máy chủ thì APISIX thấy nó ở gateway của mạng docker của bản cài (ví dụ `172.18.0.1`); hai bản cài
có hai mạng, hai gateway, nên mỗi `.env` đặt địa chỉ của mình. Không dùng cả dải `172.16.0.0/12`: mọi container
trong mạng sẽ giả được header.

**Mẫu Caddy** ở `deploy/Caddyfile.example`, có `header_up X-Forwarded-Port 443`. Lõi không thêm Caddy vào compose:
proxy TLS và chứng chỉ là việc của máy chủ, một Caddy phục vụ được nhiều bản cài.

**SeaweedFS mã hóa từng khối tệp** bằng `-s3.encryptVolumeData` (files-api và kho lạnh ghi qua S3) và
`-filer.encryptVolumeData` (ghi thẳng vào filer). Mỗi khối có khóa AES-256-GCM ngẫu nhiên riêng, lưu trong metadata của
filer (`/data/filerldb2`), không lưu trên volume. Đã thử trên image `4.52` ngày 2026-11-30: tệp có chuỗi đánh dấu
tải qua S3, grep thấy chuỗi trong `/data` khi tắt cờ, không thấy khi bật, cả hai đọc lại đúng. Khối ghi trước khi bật
cờ vẫn là bản rõ; SeaweedFS không mã hóa lại. Phần của tải lên nhiều phần (boto3 dùng khi tệp trên 8 MB) đi qua
cùng hàm ghi có cờ mã hóa (đọc mã nguồn 4.52, chưa thử).

Khóa của khối nằm cùng volume docker `seaweed` với khối. Cờ này chống người chỉ có tệp volume (chép ra, đĩa của
máy chủ volume tách riêng sau này), không chống người đọc được cả volume `seaweed`; chống mất bản sao là việc của mã
hóa bản sao lưu bên dưới.

**Bản sao lưu mã hóa bằng `openssl enc`** (AES-256-CBC, PBKDF2 100 000 vòng, SHA-256), từng tệp một, ghi thẳng từ
đường ống nên bản rõ không chạm đĩa: `postgres.sql.gz.enc`, `scorpio.sql.gz.enc`, `mqtt-auth.tar.gz.enc`,
`seaweed.tar.gz.enc`, `env.enc`. `MANIFEST` và `SHA256SUMS` để rõ vì diễn tập khôi phục, `audit-verify` và người vận
hành đọc chúng; chúng không chứa bí mật. Khóa là 32 byte ngẫu nhiên dạng hex ở `~/.config/mortise-dx/backup.key`
(`MORTISE_BACKUP_KEY` để đổi), ngoài thư mục sao lưu và ngoài `.env` (`.env` nằm trong bản sao lưu). `make backup` tạo
khóa với quyền 600 khi chưa có; `make restore` không bao giờ tạo khóa. `MANIFEST` ghi `backup_key_sha256`, băm của
khóa: `openssl enc` không xác thực, sai khóa không phải lần nào cũng báo lỗi, nên khôi phục đối chiếu dấu này trước
khi dừng hay ghi đè gì. Bản sao lưu làm trước thay đổi này (không có `.enc`) vẫn khôi phục được.

`seaweed.tar.gz.enc` chép cả `/data`, gồm metadata của filer giữ khóa của từng khối, nên tệp đọc được sau khôi phục.

Đã xét `age` hay `gpg`: thêm một công cụ phải cài, trong khi `openssl` đã là yêu cầu của dự án. Đã xét gói cả thư mục
thành một tệp mã hóa: diễn tập khôi phục và `audit-verify` sẽ phải giải mã chỉ để đọc `MANIFEST`.

## Hệ quả

- Chạy sau HTTPS: đặt `MORTISE_PUBLIC_URL=https://<tên miền>` và `MORTISE_TRUSTED_PROXIES` trong `.env`, chạy Caddy
  theo mẫu (deploy/README.md, mục "Chạy sau HTTPS").
- Khi `trusted_addresses` có giá trị, APISIX bỏ `X-Forwarded-For` của yêu cầu từ địa chỉ không được tin thay vì nối
  thêm. Keycloak đọc header này (`KC_PROXY_HEADERS=xforwarded`) làm địa chỉ người đăng nhập: với mặc định, nó nhận
  địa chỉ APISIX thấy chứ không phải giá trị client tự khai; sau Caddy được tin, nó nhận địa chỉ Caddy ghi. Dịch vụ
  tự viết không đọc header này. Giới hạn tần suất của route WebSocket tính theo `remote_addr`, nên sau proxy mọi người
  dùng chung một bộ đếm 120 lần mỗi phút; các route khác tính theo token.
- Mất khóa sao lưu là mất mọi bản sao lưu đã mã hóa bằng nó. Người vận hành giữ một bản khóa ở nơi khác; khôi phục
  trên máy mới cần chép cả khóa lẫn thư mục sao lưu.
- Tệp đã có trên bản cài cũ vẫn là bản rõ tới khi bị xóa hay tải lại.
- Mã hóa bản sao lưu không có xác thực; checksum trong `SHA256SUMS` chỉ phát hiện hỏng, không chống người sửa được cả
  thư mục.
- Chưa chạy trên lõi đầy đủ: luồng đăng nhập qua Caddy, sao lưu rồi khôi phục bản mã hóa, và khối tệp do files-api
  ghi chờ người tích hợp kiểm.
