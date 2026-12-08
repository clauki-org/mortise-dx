<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Vận hành bản cài

Chi tiết vận hành tách khỏi [README](../README.md): địa chỉ dịch vụ, tài khoản demo, sao lưu, thành phần tùy chọn
và mẫu cài. Mọi lệnh: `make help`.

## Địa chỉ dịch vụ

| Địa chỉ | Dịch vụ |
|---|---|
| `http://localhost:9080/` | Giao diện (đăng nhập bằng tài khoản demo bên dưới) |
| `http://localhost:9080/auth/...` | Đăng nhập, cấp token (qua cổng) |
| `http://localhost:9080/v1/graphql` | API dữ liệu, bắt buộc token |
| `http://localhost:9080/v1/setup` | Thiết lập lần đầu của bản cài trắng: không token, đòi mã thiết lập, khóa sau khi xong ([ADR 0109](adr/0109-first-run-setup.md)) |
| `http://localhost:9080/v1/demo-accounts` | Danh sách tài khoản demo cho trang đăng nhập: không token; đặt `MORTISE_DEMO_PIN` thì đòi mã PIN, bản cài chỉ chạy trên máy này, hay đặt `MORTISE_DEMO_OPEN=on`, mà không đặt mã thì mở luôn ([ADR 0113](adr/0113-demo-account-list-behind-pin.md)) |
| `http://localhost:9080/v1/workflow/...` | API quy trình, bắt buộc token |
| `http://localhost:9080/v1/files` | API tệp, bắt buộc token |
| `http://localhost:9080/v1/context/entities` | Dữ liệu thiết bị (NGSI-LD), chỉ đọc, bắt buộc token |
| `http://localhost:9080/v1/lake/catalog` | Kho dữ liệu: bảng tổng hợp và dòng gốc đã lưu trữ, chỉ đọc, bắt buộc token |
| `http://localhost:9080/v1/assistant/questions` | Trợ lý hỏi văn bản, bắt buộc token; trả lời cần bật profile `ai` hay khai API |
| `http://localhost:9080/v1/assistant/data-queries` | Trợ lý hỏi dữ liệu: câu GraphQL chỉ đọc qua guard, bắt buộc token; không cần mô hình |
| `http://localhost:9080/v1/assistant/package-drafts` | Trợ lý soạn bản nháp `model.yaml` của gói, chỉ quản trị đơn vị; cần mô hình, nên dùng API ([ADR 0115](adr/0115-package-drafts-write-data-model.md)) |
| `http://127.0.0.1:8081/auth/admin` | Quản trị Keycloak (chỉ máy chủ) |
| `http://127.0.0.1:8082/console` | Quản trị Hasura (chỉ máy chủ) |
| `http://127.0.0.1:8083/flowable-rest/docs` | REST API của Flowable (chỉ máy chủ) |
| `http://127.0.0.1:9090/ngsi-ld/v1/...` | API NGSI-LD của Scorpio, không xác thực (chỉ máy chủ) |
| `http://127.0.0.1:3000` | Grafana: số liệu, log, sức khỏe dịch vụ (chỉ máy chủ, sau `make obs-up`) |
| `http://127.0.0.1:8025` | Mailpit: thư thông báo của bản demo (chỉ máy chủ, sau `make mail-up`) |

Trang quản trị Keycloak, Hasura, Flowable và Grafana là công cụ kỹ thuật cho người vận hành, chỉ mở trong máy chủ; lõi không có giao
diện cho người dùng nghiệp vụ. Cách gọi API kèm ví dụ và ý nghĩa mã lỗi: [docs/api.md](api.md).

## Tài khoản demo

Tài khoản demo: `user.a`, `manager.a`, `admin.a` (tenant `xa-a`, "Xã Thanh Đông"), tương tự `.b` cho `xa-b` ("Xã
Thanh Tây"), hai xã của "Tỉnh Thanh Lam", tỉnh hư cấu; ở tenant cha `tinh-mau` có `leader.tinh` (đọc tổng hợp của hai
xã), `admin.tinh` (quản trị tỉnh, sửa bảng phân cấp thẩm quyền của các xã) và `manager.tinh` (người duyệt của tỉnh, làm
các bước thuộc thẩm quyền của tỉnh trong hồ sơ của xã); mật khẩu là `DEMO_USER_PASSWORD` trong `.env`. `admin.*` có
vai trò `tenant_admin` (quản trị xã); `admin2.a` cũng là quản trị xã Thanh Đông nhưng có thêm `otp_required`, nhận được
bước mà workflow-api gán cho `tenant_admin` theo bảng phân cấp. Người duyệt (`manager.*`) và `admin2.a` nhập thêm mã
OTP: `make otp` in mã hiện tại và khóa để nhập vào ứng dụng OTP trên điện thoại ([ADR 0011](adr/0011-approver-mfa.md)).
Xã Thanh Tây cho đăng nhập bằng Passkey ([ADR 0042](adr/0042-passkey-login.md)); không đơn vị demo nào bắt mọi tài
khoản nhập OTP, `make smoke` đặt tạm chính sách đó cho xã Thanh Tây rồi trả lại
([ADR 0040](adr/0040-tenant-login-policy.md), [ADR 0116](adr/0116-demo-one-province-two-communes.md)). Tài khoản demo
mang họ tên hư cấu (`scripts/seed.sh`, `name` của tài khoản trong `preset.yaml`), hiện ở chuông, người nhận việc và người
thực hiện; đăng nhập vẫn bằng tên đăng nhập. Thiết bị demo nằm
trong `devices/simulator/devices.yaml`, mật khẩu MQTT `DEMO_DEVICE_PASSWORD`; `make simulate` gửi số đo giả cho chúng.
Thiết bị khác cấp tài khoản bằng `make device-add TENANT=<tenant> DEVICE=<thiết bị>`. Mọi lệnh khác: `make help`.

Quản trị org của bản cài chính quyền là `admin.tinh` (tenant gốc `tinh-mau`): chỉ tài khoản này thấy trang "Ứng dụng"
và nút "Chỉnh sửa". `admin.a`, `admin.b` quản trị một xã, không phải org. Tỉnh không đọc bảng cơ sở của
xã, nên danh mục cơ sở của `admin.tinh` trống; phần chỉnh của tỉnh xem bằng tài khoản xã, ví dụ `user.a`.

## Sao lưu và khôi phục

Đã kiểm: sao lưu trong lúc đang tải tệp lên, xóa sạch lõi, dựng lại, khôi phục, `core.files`
khớp kho tệp, `make smoke` qua.

```bash
make backup                                       # CSDL, tệp, .env → ~/.local/share/mortise-dx/backups/<thời điểm>
make restore FROM=<thư mục sao lưu> CONFIRM=yes   # GHI ĐÈ dữ liệu hiện tại
```

Bản sao lưu được mã hóa bằng khóa `~/.config/mortise-dx/backup.key` (`MORTISE_BACKUP_KEY` để đổi), do `make backup`
tạo lần đầu; khóa không nằm trong bản sao lưu. Giữ một bản khóa ở nơi khác: thiếu khóa thì không khôi phục được. Tệp
mới trong SeaweedFS cũng được mã hóa lúc lưu, nhưng khóa của chúng nằm cùng volume, nên chỉ chống người có riêng tệp
volume; tệp ghi trước khi bật vẫn là bản rõ. Đã kiểm ngày 2026-11-30 trên bản cài trắng: sao lưu rồi khôi phục tải
về đúng tệp, thiếu hay sai khóa thì dừng trước khi ghi đè ([ADR 0083](adr/0083-https-proxy-and-encryption-at-rest.md)).

Trong lúc sao lưu, các dịch vụ ghi dữ liệu dừng, kể cả cổng: người dùng và thiết bị không gọi được lõi cho tới khi sao
lưu xong. Nhờ vậy CSDL, CSDL của Scorpio và kho tệp trong bản sao lưu cùng một thời điểm. Diễn tập khôi phục trên máy
trắng và kết quả đo: [docs/restore-drill.md](restore-drill.md).

## Phát hành và máy chủ demo

Bản phát hành là một tag `vX.Y.Z`. Máy chủ demo có thể chạy image CI đã dựng cho tag đó và tự kéo bản mới về (đã viết,
chưa cài trên máy chủ nào): cài đặt, ghim bản, quay về và khôi phục ở [deploy/README.md](../deploy/README.md), kể cả cách
chạy sau HTTPS bằng Caddy.

## Thành phần tùy chọn

Mô hình ngôn ngữ của trợ lý hỏi văn bản chạy tại chỗ bằng Ollama, tách khỏi lõi trong profile `ai`: `make ai-up` chạy
Ollama, tải mô hình đã ghim (lần đầu cần mạng) và dừng nếu trọng số khác digest đã ghim
([ADR 0021](adr/0021-document-assistant.md)). `make install` chạy sẵn bước này trước khi cài gói; máy ít RAM hay bản cài
dùng API mô hình bên ngoài thì thêm `AI=off`. Trợ lý chạy cùng lõi; chưa bật profile thì câu hỏi cần mô hình
nhận 503 kèm cách bật. Muốn gọi một API tương thích OpenAI thay cho Ollama, khai
`ASSISTANT_LLM_PROVIDER=openai-compatible` cùng `ASSISTANT_LLM_BASE_URL`, `ASSISTANT_LLM_MODEL`, `ASSISTANT_LLM_API_KEY`
trong `.env` rồi chạy `make up`; câu hỏi và các câu đã tìm khi đó rời máy chủ ([ADR 0021](adr/0021-document-assistant.md)). Tìm đoạn theo
nghĩa cùng từ khóa bật bằng `ASSISTANT_RETRIEVAL=hybrid` trong `.env` rồi `make up`; véc-tơ của đoạn tính bằng
`bge-m3` trên Ollama khi nạp văn bản hay bằng `make assistant-embed`, thiếu mô hình thì trợ lý tìm theo từ khóa
([ADR 0080](adr/0080-semantic-retrieval-pgvector.md)).

Nhận dạng chữ (OCR) của ảnh và PDF scan tải lên cũng tách khỏi lõi, trong profile `ocr`: `make ocr-up` dựng dịch vụ
chạy Tesseract với dữ liệu tiếng Việt ngay trong máy chủ; tệp đã tải lên trước đó cũng được nhận dạng. Chưa bật thì
tải lên vẫn chạy như cũ, chỉ không có chữ ([ADR 0092](adr/0092-ocr-for-scanned-uploads.md)).

Giám sát cũng tách khỏi lõi, trong profile `observability`: `make obs-up` chạy Prometheus, Loki, Alloy và Grafana ở
`http://127.0.0.1:3000` (tài khoản `admin`, mật khẩu `GRAFANA_ADMIN_PASSWORD` trong `.env`), `make obs-check` kiểm
chúng, `make obs-down` dừng mà giữ số liệu và log ([ADR 0037](adr/0037-observability-profile.md)). RAM mà
profile này cần chưa được đo. Truy vết phân tán mặc định tắt: đặt `MORTISE_TRACING=on` trong `.env`, chạy `make up` và
`make obs-up`, rồi xem vết trong Grafana, mục Explore, nguồn Jaeger ([ADR 0038](adr/0038-distributed-tracing.md)).

## Mẫu cài và hai bản cài trên một máy

`make install PRESET=<mẫu>` dựng một org bằng một lệnh: tạo `.env`, dựng lõi, seed, cài các gói, nạp dữ liệu demo và
đặt thương hiệu theo `presets/<mẫu>/preset.yaml` ([ADR 0058](adr/0058-two-installs-and-install-presets.md)). Có
hai mẫu: `chinh-quyen` (Tỉnh Thanh Lam, gói `facilities-commune`, `supplies-commune`) và `dien-mat-troi` ("Công ty
Điện mặt trời Lục Nguyên", hư cấu: tenant `dmt` với `admin.dmt`, `manager.dmt` và ba kỹ thuật viên `user.dmt`,
`ktv.a`, `ktv.b`, gói `supplies-commune`, `field-ops`; quản trị org là `admin.dmt`, `manager.dmt` nhập OTP như mọi
người duyệt). Cả hai mẫu cài thêm ba gói văn
phòng `tasks`, `bulletin`, `drive` và gói Công văn `correspondence`; danh sách đủ ở `packages` của `preset.yaml`. Tài
khoản demo của lõi có ở mọi bản cài vì `make smoke` dùng chúng. CI chạy `make install PRESET=dien-mat-troi AI=off` trên máy trắng, xuất lại cấu hình và đòi
`git diff` rỗng; mẫu `chinh-quyen` và hai bản cài cạnh nhau được kiểm tay.

Bản cài trắng cho một org mới, không viết `preset.yaml`: `make install PRESET=blank` dựng tenant gốc `org` không tài
khoản, cài sáu gói của mẫu `dien-mat-troi` ở trạng thái tắt, rồi in địa chỉ `/setup` và một mã thiết lập dùng một lần
(hết hạn sau 24 giờ; cứ 10 lần nhập sai thì tạm khóa 1, 2, 4... phút, trần 30 phút; đổi bằng `SETUP_CODE_HOURS`,
`SETUP_CODE_ATTEMPTS`). Trên `/setup`, không
cần đăng nhập: nhập mã, đặt tên org, chọn gói để bật, tạo tài khoản quản trị org đầu tiên (mật khẩu tạm, đổi ở lần
đăng nhập đầu). Hoàn tất thì `/setup` khóa vĩnh viễn. Mã mất hay hết hạn: `make setup-code`. Bản cài trắng đặt
`MORTISE_DEMO_ACCOUNTS=off`: tài khoản demo của lõi bị khóa, không có client kiểm thử `mortise-test`, nên `make smoke`,
`make e2e` không chạy được trên đó (`make install PRESET=blank DEMO_ACCOUNTS=on` giữ chúng để kiểm thử). Bản cài thật
theo mẫu khác cũng đặt `MORTISE_DEMO_ACCOUNTS=off` trong `.env` rồi `make seed` ([ADR 0109](adr/0109-first-run-setup.md)). Thương hiệu của bản cài trắng là bản trung tính trong
`presets/blank/brand/`. Mẫu này chưa chạy trong CI: bài `setup.spec.ts` đi hết trang thiết lập trên bản cài trắng đã viết, chưa chạy trên
máy trắng nào.

Nâng cấp một bản cài đã dựng bằng mẫu: kéo code mới rồi chạy lại `make install PRESET=<mẫu>`. Lệnh chạy migration của
mọi gói đã cài trước seed, rồi cài lại từng gói. `make seed` chạy riêng không có bước này: sau khi kéo code mới thì chạy
`make app-install APP=<gói>` cho từng gói đã cài trước. Cấu hình gắn vào container (APISIX, nginx) chỉ có hiệu lực khi
container được tạo lại: chạy thêm `docker compose up -d --force-recreate --wait apisix web`.

Mẫu cài cũng mang cấu hình giao diện của org: phần chỉnh nhãn, cột, khối (`overrides`), định nghĩa trường tùy chỉnh
(`custom_fields`) và gói bật tắt (`apps`), theo tenant gốc. `make install` áp chúng sau dữ liệu demo qua trigger kiểm
của CSDL, dòng sai thì dừng và chỉ đúng dòng. `make preset-export TENANT=<tenant gốc> OUT=presets/<mẫu>` ghi lại phần
quản trị org đã chỉnh trên bản cài đang chạy vào mẫu, giữ nguyên khóa khác của tệp. Không xuất dữ liệu, giá trị của
trường tùy chỉnh hay tài khoản ([ADR 0075](adr/0075-preset-carries-org-ui-config.md)).

Hai bản cài chạy cạnh nhau từ hai checkout, mỗi checkout một `.env` với tên dự án, cổng và tên máy riêng. Tên
`*.localhost` trỏ về máy mình, và hai tên máy khác nhau giữ cookie đăng nhập của hai bản tách nhau:

```bash
# Checkout thứ nhất: bản cài chính quyền ở http://tinh.localhost:9080. Chưa có .env thì tạo bằng lệnh dưới; đã có thì
# sửa MORTISE_PUBLIC_URL trong .env (seed trong `make install` đặt lại địa chỉ đăng nhập của Keycloak theo URL mới).
MORTISE_PUBLIC_URL=http://tinh.localhost:9080 make env
make install PRESET=chinh-quyen

# Checkout thứ hai, thư mục khác: bản cài công ty ở http://dmt.localhost:9180, mọi cổng khác bản thứ nhất
git clone https://github.com/clauki-org/mortise-dx.git mortise-dmt && cd mortise-dmt
COMPOSE_PROJECT_NAME=dmt MORTISE_PORT=9180 MORTISE_PUBLIC_URL=http://dmt.localhost:9180 PG_PORT=55433 \
  KEYCLOAK_ADMIN_PORT=8181 HASURA_PORT=8182 FLOWABLE_PORT=8183 S3_PORT=8334 SCORPIO_PORT=9190 GRAFANA_PORT=3001 \
  make env
make install PRESET=dien-mat-troi
make smoke
```

Biến đặt trước `make env` chỉ có tác dụng khi `.env` chưa có; sau đó sửa thẳng trong `.env`. `MORTISE_PORT` phải trùng
cổng trong `MORTISE_PUBLIC_URL`. `make install` dừng khi dự án compose cùng tên đang chạy từ thư mục khác. Hai checkout
ở hai commit khác nhau thì đặt `MORTISE_VERSION` khác nhau (ví dụ `dev-dmt`) để mỗi bản dựng image riêng. RAM đo ngày
2026-11-27 bằng tổng cột bộ nhớ của `docker stats --no-stream` theo từng dự án, hai bản chạy cùng lúc, không bật
profile `ai` hay `observability`: bản `mortise` (Tỉnh Thanh Lam, hai gói) 2,5 GiB, bản `dmt` (một gói, vừa khởi động)
3,8 GiB; bản vừa dựng chưa ổn định bộ đệm nên số của nó còn đổi. Lúc đo, hai mẫu cài chưa có ba gói văn phòng; chưa
đo lại với danh sách gói hiện tại.
