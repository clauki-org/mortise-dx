<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Mortise DX

Nền tảng chuyển đổi số nguồn mở theo kiến trúc DX-OS Open-Core, giấy phép Apache-2.0. Mỗi tổ chức tự cài trên máy chủ
của mình, dùng chung một mã nguồn, chọn gói nghiệp vụ và thương hiệu riêng.

Bản phát hành mới nhất: [`v1.3.0`](https://github.com/clauki-org/mortise-dx/releases/tag/v1.3.0). Đối chiếu yêu cầu
của đề thi: [docs/requirements.md](docs/requirements.md). Trạng thái từng năng lực kèm lệnh kiểm chứng:
[docs/status.md](docs/status.md).

## Tổng quan

- **Tầng 1, lõi hạ tầng**: chạy ngầm, không có giao diện nghiệp vụ. Đăng nhập một lần, một cổng API duy nhất, dữ liệu
  có cấu trúc và tệp, quy trình BPMN, dữ liệu thiết bị.
- **Tầng 2, thành phần dùng chung**: danh mục, biểu mẫu, theo dõi hồ sơ, bảng điều hành, bản đồ, báo cáo, trợ lý.
  Không chứa từ ngữ của ngành nào, cấu hình bằng tệp khai báo.
- **Tầng 3, gói nghiệp vụ**: phần lớn là tệp khai báo nói thành phần nào hiện bảng nào, quy trình nào, ai được làm gì.
  Cài đặt và gỡ bỏ độc lập, lõi vẫn chạy.

Thương hiệu là dữ liệu của bản cài. Quản trị tổ chức bật, tắt gói, đổi nhãn, kiểu trình bày và thêm trường tùy chỉnh
ngay trên giao diện, không cần dựng lại. Hai mẫu cài minh họa điều đó trên cùng mã nguồn: một chính quyền tỉnh hư cấu
với các xã, và một công ty điện mặt trời hư cấu.

Hướng dẫn: [quản trị tổ chức](docs/guides/quan-tri-org.md), [người dùng](docs/guides/nguoi-dung.md), [chỉnh ở
đâu](docs/customization.md), [vận hành bản cài](docs/operations.md). Năng lực chưa có: [docs/roadmap.md](docs/roadmap.md).

## Kiến trúc

![Kiến trúc Mortise DX: ba tầng trên máy chủ của tổ chức, mọi yêu cầu qua cổng APISIX, thành phần tùy chọn ở bên phải](docs/assets/architecture.png)

- Mọi yêu cầu của người dùng và gói đi qua APISIX. Mã truy cập do Keycloak cấp ghi đơn vị của người dùng; Hasura,
  workflow-api, files-api, context-api và lake-api chỉ trả dữ liệu của đơn vị đó.
- Số đo thiết bị đi qua Mosquitto (mạng thiết bị riêng) tới iot-bridge, ghi theo chuẩn NGSI-LD vào Scorpio; số đo
  vượt ngưỡng tự khởi tạo hồ sơ BPMN cho đúng đơn vị.
- Trợ lý chạy bằng quyền người hỏi: hỏi văn bản thì trích nguyên văn và nêu nguồn, hỏi dữ liệu thì chỉ chạy câu đọc
  đã qua kiểm duyệt. Mô hình chạy tại chỗ bằng Ollama hoặc qua API bên ngoài như Gemini.
- `make install` chạy Ollama mặc định (`AI=off` bỏ qua); Tesseract, Grafana và Mailpit là thành phần tùy chọn, bật
  bằng một lệnh `make`.

### Luồng xử lý

Bốn luồng chính: số đo thiết bị khởi tạo hồ sơ BPMN, trợ lý trả lời câu hỏi, tệp tải lên được quét và lưu, dữ liệu được
ghi nhật ký và chuyển sang kho lạnh. Mọi yêu cầu đi qua một cổng; mỗi dịch vụ chỉ trả dữ liệu của đơn vị người gọi.

![Luồng xử lý: số đo thiết bị, trợ lý, tệp tải lên, dữ liệu và kho lạnh](docs/assets/flows.png)

### Trợ lý hỏi dữ liệu

Mô hình chỉ chuyển câu hỏi thành ý định: hỏi bảng nào, đếm hay liệt kê, lọc theo điều kiện gì. Mô hình không đọc dòng
dữ liệu và không viết truy vấn. Bộ quy tắc viết bằng mã xét ý định theo thứ tự cố định, dừng ở quy tắc đầu tiên khớp,
và cho một trong bốn kết quả: hỏi lại, từ chối vì ngoài quyền, từ chối vì chưa hỗ trợ, hoặc trả lời. Chỉ khi trả lời,
mã mới dựng câu GraphQL chỉ đọc và chạy bằng token của người hỏi ([ADR 0084](docs/adr/0084-data-assistant-intents.md)).

![Trợ lý hỏi dữ liệu: mô hình chuyển câu hỏi thành ý định, bộ quy tắc quyết định, mã chạy truy vấn bằng quyền người hỏi](docs/assets/assistant-intents.png)

### Cấu trúc thư mục

| Thư mục | Nội dung |
|---|---|
| **Tầng 1: lõi hạ tầng** | **Chạy ngầm, không giao diện, không chứa nghiệp vụ** |
| `core/apisix/` | Cổng API duy nhất: tuyến, kiểm mã truy cập, giới hạn tần suất |
| `core/keycloak/` | Realm đăng nhập, theme đăng nhập tiếng Việt |
| `core/postgres/` | Khởi tạo CSDL, vai trò, migration lược đồ của lõi |
| `core/hasura/` | Bảng đăng ký và quyền theo vai trò của lõi |
| `core/workflow-api/` | Kiểm quyền trước Flowable, gửi thông báo |
| `core/files-api/` | Tải lên, tải xuống tệp theo đơn vị, quét mã độc |
| `core/context-api/` | Đọc dữ liệu thiết bị NGSI-LD theo đơn vị |
| `core/iot-bridge/` | Nhận số đo MQTT, ghi vào Scorpio, xét luật ngưỡng |
| `core/cold-archive/` | Kho lạnh Parquet, lake-api, truy vấn DuckDB |
| `core/mosquitto/`, `core/ollama/` | MQTT trong mạng thiết bị riêng; mô hình ngôn ngữ ghim theo digest |
| `core/observability/` | Prometheus, Grafana, Loki, Jaeger (tùy chọn) |
| **Tầng 2: thành phần dùng chung** | **Không chứa từ ngữ của ngành nào, cấu hình bằng tệp khai báo** |
| `platform/web/` | Giao diện React: danh mục, biểu mẫu, hồ sơ, bản đồ, bảng điều hành, báo cáo |
| `platform/services/assistant/` | Trợ lý hỏi văn bản, hỏi dữ liệu, soạn bản nháp gói |
| `platform/services/ocr/` | Nhận dạng chữ ảnh và PDF quét (tùy chọn) |
| `platform/schema/` | Lược đồ CSDL và quyền Hasura của Tầng 2 |
| **Tầng 3: gói nghiệp vụ** | **Cài và gỡ độc lập, mỗi thư mục một gói** |
| `apps/facilities-commune/` | Cơ sở vật chất xã |
| `apps/supplies-commune/` | Kho |
| `apps/equipment-register/` | Sổ thiết bị, chỉ viết `model.yaml` |
| `apps/field-ops/` | Vận hành hiện trường |
| `apps/correspondence/` | Công văn |
| `apps/tasks/`, `apps/bulletin/`, `apps/drive/` | Giao việc, Bảng tin nội bộ, Ổ đĩa đơn vị |
| **Cài đặt và vận hành** |  |
| `presets/` | Mẫu cài: `chinh-quyen`, `dien-mat-troi`, `blank` |
| `contracts/` | JSON Schema của cấu hình, OpenAPI của dịch vụ; CI kiểm tra |
| `devices/simulator/` | Bộ giả lập thiết bị và danh sách thiết bị demo |
| `deploy/` | Triển khai lên máy chủ: kéo bản phát hành, unit systemd, cấu hình Caddy mẫu |
| `scripts/` | Lệnh hỗ trợ, gọi từ `Makefile` |
| `docs/` | ADR, API, vận hành, hướng dẫn sử dụng, đối chiếu yêu cầu của đề |
| `compose.yaml`, `Makefile` | Khai báo mọi dịch vụ; lối vào duy nhất cho mọi lệnh |

Bên trong một gói (`apps/<gói>/`), ví dụ `apps/facilities-commune/`:

| Thư mục | Nội dung |
|---|---|
| `app.yaml` | Khai báo gói: menu, thành phần dùng, luật, văn bản, lớp ngữ nghĩa |
| `model.yaml` | Mô hình dữ liệu; gói đơn giản chỉ cần tệp này, bộ sinh tạo phần còn lại |
| `schema/migrations/` | Lược đồ CSDL của gói |
| `hasura/` | Quyền đọc, ghi theo vai trò, lọc theo đơn vị |
| `bpmn/`, `workflows/` | Quy trình BPMN và khai báo từng bước |
| `catalog/`, `forms/`, `cases/` | Danh mục, biểu mẫu, theo dõi hồ sơ |
| `dashboards/`, `reports/`, `map-layers/`, `pages/` | Bảng điều hành, mẫu báo cáo, lớp bản đồ, trang tổng quan |
| `rules/`, `authorities/` | Luật ngưỡng cho số đo thiết bị; bảng phân cấp người duyệt |
| `assistant/`, `knowledge/` | Cấu hình trợ lý; văn bản để trợ lý trích dẫn |
| `seed/`, `tests/` | Dữ liệu demo; kiểm thử của gói |

Chi tiết từng thư mục và ranh giới giữa các tầng: [AGENTS.md](AGENTS.md#2-bố-cục).

Công nghệ theo 7 lớp chức năng của đề: [docs/technology.md](docs/technology.md). Lý do chọn từng thành phần:
[ADR 0002](docs/adr/0002-core-components.md). Bố cục ba tầng:
[ADR 0003](docs/adr/0003-three-tier-layout.md). Phiên bản và giấy phép: [Thành phần đang chạy](#thành-phần-đang-chạy).

## Chạy từ mã nguồn

Yêu cầu: Linux hoặc macOS, Docker Engine 24+ với Compose v2, `make`, `curl`, `jq`, `openssl` và
[`uv`](https://docs.astral.sh/uv/). Phát triển giao diện cần thêm Node.js 26. ClamAV cần khoảng 1 GB RAM theo tài liệu
của ClamAV; số RAM đã đo của cả bản cài ở [docs/operations.md](docs/operations.md#mẫu-cài-và-hai-bản-cài-trên-một-máy).

```bash
make up      # tạo .env với bí mật ngẫu nhiên, dựng lõi, chờ mọi dịch vụ sẵn sàng
make seed    # tài khoản demo và quyền dữ liệu
make smoke   # kiểm tra đầu cuối qua cổng
```

`make up` dựng 12 image tự viết (dịch vụ Python, giao diện React) từ Dockerfile trong repo; thành phần bên thứ ba
(Keycloak, PostgreSQL, Flowable...) kéo image chính thức theo phiên bản đã ghim trong `compose.yaml`. Không cần git:
gói mã nguồn `mortise-dx-<tag>.tar.gz` của mỗi [bản phát hành](https://github.com/clauki-org/mortise-dx/releases)
chạy được bằng đúng các lệnh trên sau khi kiểm `sha256sum -c SHA256SUMS` và giải nén. Máy chủ chỉ kéo image đã dựng
sẵn của một bản phát hành, không dựng tại chỗ: [deploy/README.md](deploy/README.md).

Giao diện ở `http://localhost:9080/`. Tài khoản demo: `user.a`, `manager.a`, `admin.a` (Xã Thanh Đông), tương tự `.b`,
`.c` cho hai xã khác, `admin.tinh` là quản trị tổ chức; mật khẩu là `DEMO_USER_PASSWORD` trong `.env`. Người duyệt nhập
thêm mã OTP, `make otp` in mã hiện tại. Danh sách đủ, các địa chỉ API và trang quản trị chỉ mở trong máy chủ:
[docs/operations.md](docs/operations.md).

### Xem và thao tác trên từng thành phần

Các lệnh chạy trong thư mục của bản cài; `docker compose` đọc tên dự án từ `.env`.

| Việc | Lệnh |
|---|---|
| Trạng thái các dịch vụ | `make ps` |
| Nhật ký của mọi dịch vụ, của một dịch vụ | `make logs`, `docker compose logs -f <dịch vụ>` |
| Mở dòng lệnh trong container | `docker compose exec <dịch vụ> sh` |
| Khởi động lại một dịch vụ | `docker compose restart <dịch vụ>` |
| Dựng lại dịch vụ tự viết sau khi sửa mã | `scripts/compose.sh up -d --build --no-deps <dịch vụ>` |

Tên dịch vụ: `apisix`, `keycloak`, `postgres`, `hasura`, `flowable`, `seaweedfs`, `clamav`, `scorpio`, `mosquitto`,
`iot-bridge`, `workflow-api`, `files-api`, `context-api`, `lake-api`, `assistant`, `ollama`, `ocr`, `web`; danh sách đủ
trong `compose.yaml`.

| Thành phần | Cách truy cập |
|---|---|
| PostgreSQL | `docker compose exec postgres psql -U postgres -d mortise`; `\dn` liệt kê lược đồ |
| Hasura | `http://127.0.0.1:8082/console`, mã quản trị là `HASURA_ADMIN_SECRET` trong `.env` |
| Keycloak | `http://127.0.0.1:8081/auth/admin`, tài khoản `admin`, mật khẩu là `KEYCLOAK_ADMIN_PASSWORD` trong `.env` |
| Flowable | Tài liệu REST API tại `http://127.0.0.1:8083/flowable-rest/docs` |
| Scorpio | API NGSI-LD tại `http://127.0.0.1:9090/ngsi-ld/v1/`, không xác thực |
| Ollama | `docker compose exec ollama ollama list` liệt kê mô hình đã tải |
| Kho lạnh | `make cold-query SQL="SELECT count(*) FROM audit_all"` |
| Thiết bị giả lập | `make simulate` |
| Mailpit, Grafana | `make mail-up`, `make obs-up`, rồi mở `http://127.0.0.1:8025`, `http://127.0.0.1:3000` |

Trang quản trị chỉ mở trên máy chủ (cổng gắn vào `127.0.0.1`); cổng ở trên là mặc định, bản cài thứ hai dùng cổng khai
trong `.env` của nó. Địa chỉ API qua cổng: [docs/operations.md](docs/operations.md#địa-chỉ-dịch-vụ).

### Cài đặt cho một tổ chức mới

Bản cài thật không dùng dữ liệu demo: cài theo mẫu `blank`, chưa có dữ liệu và tài khoản, rồi thiết lập trên trình duyệt
([ADR 0109](docs/adr/0109-first-run-setup.md)).

```bash
git clone https://github.com/clauki-org/mortise-dx.git && cd mortise-dx
# Máy chủ trong mạng nội bộ: đặt địa chỉ và mở cổng ra ngoài. Chạy thử trên máy mình (localhost:9080) thì bỏ dòng này.
MORTISE_PUBLIC_URL=http://<địa chỉ máy chủ>:9080 MORTISE_BIND=0.0.0.0 make env
make install PRESET=blank   # in địa chỉ /setup và mã thiết lập dùng một lần
```

1. Mở địa chỉ `/setup` mà lệnh in ra, nhập mã thiết lập. Mã hết hạn sau 24 giờ; mất mã thì `make setup-code`.
2. Đặt tên tổ chức, chọn gói cần bật. Gói không chọn vẫn được cài, bật sau trên trang "Ứng dụng".
3. Tạo tài khoản quản trị tổ chức đầu tiên, bấm "Hoàn tất". Trang hiện mật khẩu tạm một lần; lần đăng nhập đầu phải đặt
   mật khẩu mới. Từ đó `/setup` khóa hẳn.
4. Đăng nhập, tạo tài khoản cho người khác trên trang "Người dùng", đổi tên, logo, màu trên trang "Thương hiệu".

Sau đó: chạy sau HTTPS (giữ `MORTISE_BIND=127.0.0.1`, mở ra ngoài qua Caddy) và tự cập nhật theo bản phát hành ở
[deploy/README.md](deploy/README.md); sao lưu định kỳ bằng `make backup`; thêm gói bằng `make app-install APP=<gói>`.
Chi tiết từng bước trên `/setup`: [hướng dẫn quản trị tổ chức](docs/guides/quan-tri-org.md#thiết-lập-bản-cài-trắng).

### Mẫu cài và hai bản cài trên một máy

`make install PRESET=<mẫu>` dựng cả một tổ chức bằng một lệnh: tạo `.env`, dựng lõi, chạy Ollama và tải mô hình của
trợ lý (khoảng 4,6 GB lần đầu; `AI=off` bỏ qua), cài gói, nạp dữ liệu demo, đặt thương hiệu theo
`presets/<mẫu>/preset.yaml` ([ADR 0058](docs/adr/0058-two-installs-and-install-presets.md)).

| Mẫu | Tổ chức | Gói |
|---|---|---|
| `chinh-quyen` | Tỉnh Thanh Lam và hai xã (hư cấu) | Cơ sở vật chất xã, Kho, Công văn, ba gói văn phòng |
| `dien-mat-troi` | Công ty Điện mặt trời Lục Nguyên (hư cấu) | Kho, Vận hành hiện trường, Công văn, ba gói văn phòng |
| `blank` | Tổ chức mới, chưa có tài khoản | Sáu gói ở trạng thái tắt; trang `/setup` đặt tên, chọn gói, tạo quản trị đầu tiên |

Hai bản cài chạy cạnh nhau từ hai checkout, mỗi checkout một `.env` với tên dự án, cổng và tên máy riêng:

```bash
# Checkout thứ nhất: http://tinh.localhost:9080
MORTISE_PUBLIC_URL=http://tinh.localhost:9080 make env
make install PRESET=chinh-quyen

# Checkout thứ hai, thư mục khác: http://dmt.localhost:9180, mọi cổng khác bản thứ nhất
git clone https://github.com/clauki-org/mortise-dx.git mortise-dmt && cd mortise-dmt
COMPOSE_PROJECT_NAME=dmt MORTISE_PORT=9180 MORTISE_PUBLIC_URL=http://dmt.localhost:9180 PG_PORT=55433 \
  KEYCLOAK_ADMIN_PORT=8181 HASURA_PORT=8182 FLOWABLE_PORT=8183 S3_PORT=8334 SCORPIO_PORT=9190 GRAFANA_PORT=3001 \
  make env
make install PRESET=dien-mat-troi
```

Bản cài trắng, nâng cấp, xuất cấu hình của tổ chức ra mẫu cài và số RAM đã đo:
[docs/operations.md](docs/operations.md#mẫu-cài-và-hai-bản-cài-trên-một-máy). Triển khai lên máy chủ, chạy sau HTTPS:
[deploy/README.md](deploy/README.md).

## Viết một gói mới

Gói đơn giản nhất chỉ cần một tệp `model.yaml`: khai thực thể, trường, quan hệ, quyền đọc và ghi theo vai trò, số đo
cho bảng điều hành. Bộ sinh tạo migration, quyền dữ liệu, danh mục, biểu mẫu và bảng điều hành; không viết SQL hay mã
giao diện ([ADR 0088](docs/adr/0088-declarative-data-model.md)). Ví dụ gói "Đặt phòng họp",
[docs/examples/meeting-rooms/model.yaml](docs/examples/meeting-rooms/model.yaml):

```yaml
id: meeting-rooms
name: Đặt phòng họp
icon: calendar                                # mỗi gói một biểu tượng, không trùng gói khác
description: Phòng họp của đơn vị và các lượt đặt phòng.
model_version: 1
entities:
  - id: phong
    label: Phòng họp
    access:
      user: { read: unit, write: none }       # cán bộ xem phòng của đơn vị mình
      manager: { read: unit, write: unit }    # lãnh đạo thêm, sửa phòng
    fields:
      - { id: ten, label: Tên phòng, type: text, required: true }
      - { id: suc_chua, label: Sức chứa (người), type: integer }

  - id: luot_dat
    label: Lượt đặt phòng
    title: noi_dung
    access:
      user: { read: own, write: own }         # cán bộ chỉ thấy, sửa lượt mình đặt
      manager: { read: unit, write: unit }
    relations:
      - { id: phong, label: Phòng, kind: belongs_to, entity: phong, required: true }
    fields:
      - { id: noi_dung, label: Nội dung cuộc họp, type: text, required: true }
      - { id: ngay, label: Ngày họp, type: date, required: true }
      - id: trang_thai
        label: Trạng thái
        type: choice
        required: true
        default: cho_duyet
        write: [manager]                      # chỉ lãnh đạo duyệt; lượt mới lấy default
        choices:
          - { id: cho_duyet, label: Chờ duyệt }
          - { id: da_duyet, label: Đã duyệt }

measures:
  - { id: luot_theo_thang, label: Lượt đặt theo tháng, entity: luot_dat, kind: count, group_by: { month: ngay } }
```

Cài lên bản cài đang chạy:

```bash
cp -r docs/examples/meeting-rooms apps/
make model-gen APP=meeting-rooms      # sinh 11 tệp của gói từ model.yaml
make app-check APP=meeting-rooms      # kiểm gói, không đụng CSDL
make app-install APP=meeting-rooms    # chạy migration, nạp quyền và menu
```

Tải lại trang: "Đặt phòng họp" hiện trong ô "Chọn ứng dụng" của mọi đơn vị, gói mới cài ở trạng thái bật. Gỡ bằng
`make app-uninstall APP=meeting-rooms CONFIRM=yes` (xóa dữ liệu của gói). Gói cần quy trình BPMN, bản đồ, luật ngưỡng
thiết bị hay mẫu báo cáo thì viết `app.yaml` và các tệp khai báo: [docs/packages.md](docs/packages.md).

## Các lệnh make

Mọi việc đều chạy qua `make`. Danh sách đủ kèm tham số: `make help`.

| Nhóm | Lệnh | Việc |
|---|---|---|
| Dựng | `make up`, `make down` | Dựng lõi và chờ sẵn sàng; dừng lõi, giữ dữ liệu |
| | `make install PRESET=<mẫu>` | Dựng cả một tổ chức theo mẫu cài |
| | `make seed`, `make seed-demo` | Nạp tài khoản demo; nạp dữ liệu demo của các gói |
| | `make ps`, `make logs` | Trạng thái và nhật ký của các dịch vụ |
| | `make reset` | Dừng lõi và **xóa toàn bộ dữ liệu** |
| Gói | `make model-gen APP=<gói>` | Sinh tệp của gói từ `model.yaml` |
| | `make app-check APP=<gói>` | Kiểm một gói, không đụng CSDL |
| | `make app-install APP=<gói>` | Cài hoặc nâng cấp một gói |
| | `make app-uninstall APP=<gói> CONFIRM=yes` | Gỡ gói và xóa dữ liệu của gói |
| | `make app-status`, `make app-smoke` | Migration đã áp; kiểm tra một gói đã cài qua cổng |
| Tổ chức | `make setup-code` | Cấp lại mã thiết lập cho trang `/setup` |
| | `make preset-export TENANT=<đơn vị gốc> OUT=presets/<mẫu>` | Ghi cấu hình giao diện đang chạy vào mẫu cài |
| | `make tenant-login TENANT=<đơn vị> POLICY=<chính sách>` | Đặt chính sách đăng nhập (OTP, Passkey) của một đơn vị |
| | `make otp`, `make users-sync` | In mã OTP của tài khoản demo; đồng bộ danh bạ từ Keycloak |
| Thiết bị | `make simulate` | Chạy bộ giả lập thiết bị, gửi số đo mỗi 5 giây |
| | `make device-add`, `make device-remove` | Cấp, thu hồi tài khoản MQTT của một thiết bị |
| Sao lưu | `make backup` | Sao lưu CSDL, tệp và `.env`, có mã hóa |
| | `make restore FROM=<thư mục> CONFIRM=yes` | Khôi phục, **ghi đè** dữ liệu hiện tại |
| | `make restore-drill CONFIRM=yes` | Diễn tập khôi phục trên máy trắng, đo thời gian |
| Dữ liệu | `make archive`, `make cold-run` | Xuất dữ liệu cũ sang kho lạnh (Parquet) |
| | `make cold-query SQL="..."` | Truy vấn gộp kho lạnh và CSDL bằng DuckDB |
| | `make audit-verify`, `make seal-verify`, `make cold-verify` | Kiểm nhật ký, hồ sơ niêm phong và kho lạnh không bị sửa |
| Tùy chọn | `make ai-up` | Chạy Ollama, tải mô hình đã ghim; `make install` đã chạy sẵn, trừ khi `AI=off` |
| | `make ocr-up` | Nhận dạng chữ ảnh và PDF scan (Tesseract tiếng Việt) |
| | `make obs-up`, `make obs-down` | Giám sát vận hành: Prometheus, Grafana, Loki |
| | `make mail-up` | Hộp thư thử nghiệm Mailpit |
| | `make basemap` | Cắt nền bản đồ OpenStreetMap cho vùng đã ghim |
| Kiểm tra | `make check-fast` | Giấy phép, cú pháp, hợp đồng API, mọi gói; không cần dựng lõi |
| | `make test`, `make web-check` | Kiểm thử đơn vị dịch vụ; kiểm và dựng giao diện |
| | `make smoke`, `make e2e` | Kiểm tra đầu cuối qua cổng; kịch bản trên trình duyệt |
| | `make heal-check` | Kiểm dịch vụ tự khởi động lại khi tiến trình thoát |
| | `make secrets-scan`, `make vuln-scan`, `make deps-check` | Quét bí mật, lỗ hổng image, phiên bản và giấy phép phụ thuộc |

## Thuật ngữ

| Từ | Nghĩa |
|---|---|
| Tổ chức, bản cài | Một tổ chức chạy bản cài riêng (một máy chủ, một `.env`); trong mã gọi là org |
| Đơn vị | Một đơn vị trong tổ chức (xã, tỉnh, công ty), dữ liệu tách biệt với đơn vị khác; trong mã gọi là tenant |
| Gói | Ứng dụng nghiệp vụ Tầng 3 ở `apps/<gói>/` |
| Thành phần | Khả năng dùng chung Tầng 2, cấu hình theo schema ở `contracts/` |
| Mẫu cài | `presets/<mẫu>/preset.yaml`: gói, thương hiệu, đơn vị và dữ liệu demo của một tổ chức |

## Giấy phép

Mã nguồn phát hành theo [Apache-2.0](LICENSE). Mỗi tệp ghi giấy phép ngay ở đầu tệp (header SPDX); tệp không chứa được
chú thích khai ở `REUSE.toml`. `make check-fast` kiểm bằng [REUSE](https://reuse.software) và đối chiếu bảng dưới với
image trong `compose.yaml`. Thành phần bên thứ ba dùng bản phát hành chính thức, không sửa mã, giữ giấy phép riêng.
Giao diện đã dựng kèm giấy phép và lời ghi bản quyền của từng thư viện nằm trong nó, ở `/licenses/third-party.txt` của
bản cài.

| Lệnh | Kiểm gì |
|---|---|
| `make lint` | Mọi tệp có bản quyền và giấy phép theo REUSE; tệp chứa được chú thích phải ghi ngay trong tệp |
| `make check-fast` | Chạy `make lint`, rồi kiểm giấy phép của image và thư viện Python theo danh sách cho phép và bảng dưới |
| `make deps-check` | Phần phụ thuộc của `make check-fast`, thêm báo bản mới của image, thư viện, mô hình |
| `make web-check` | Giấy phép thư viện npm của giao diện theo danh sách cho phép trong `Makefile` (cần Node) |

### Thành phần đang chạy

<details>
<summary>Vai trò, phiên bản và giấy phép của từng thành phần</summary>

| Vai trò | Thành phần | Phiên bản | Giấy phép |
|---|---|---|---|
| Định danh, SSO | Keycloak | 26.7.5 | Apache-2.0 |
| Cổng API | Apache APISIX (standalone) | 3.19.0 | Apache-2.0 |
| CSDL | PostgreSQL + pgvector | 17 + 0.8.7 | PostgreSQL License |
| API dữ liệu tự sinh | Hasura GraphQL Engine CE | 2.51.4 | Apache-2.0 |
| Lưu trữ đối tượng | SeaweedFS | 4.52 | Apache-2.0 |
| Migration lược đồ CSDL | dbmate | 2.37.0 | MIT |
| Động cơ quy trình | Flowable REST | 7.2.0 | Apache-2.0 |
| Quét mã độc ([ADR 0010](docs/adr/0010-upload-malware-scan.md)) | ClamAV | 1.5.4 | GPL-2.0 (tiến trình riêng, không liên kết mã) |
| Broker NGSI-LD, dữ liệu thiết bị ([ADR 0012](docs/adr/0012-device-context-ngsi-ld.md)) | Scorpio (bản native) | 6.0.2 | BSD-3-Clause |
| CSDL của Scorpio | PostgreSQL + PostGIS | 17 + 3.6 | PostgreSQL License / GPL-2.0 (tiến trình riêng) |
| Nhận số đo thiết bị (MQTT) | Eclipse Mosquitto | 2.1.2 | EPL-2.0 / EDL-1.0 |
| Lớp kiểm quyền quy trình (tự viết) | Python 3.13, FastAPI, HTTPX, PyJWT, pg8000, OpenTelemetry, http-ece | khóa trong `core/workflow-api/uv.lock` | Python-2.0.1 / MIT / BSD-3-Clause / Apache-2.0 / MIT-0 / MPL-2.0 (certifi) |
| API tệp (tự viết) | Python 3.13, FastAPI, boto3, pg8000, PyJWT, OpenTelemetry | khóa trong `core/files-api/uv.lock` | Python-2.0.1 / MIT / BSD-3-Clause / Apache-2.0 / MIT-0 |
| Lớp đọc dữ liệu thiết bị (tự viết) | Python 3.13, FastAPI, HTTPX, PyJWT, OpenTelemetry | khóa trong `core/context-api/uv.lock` | Python-2.0.1 / MIT / BSD-3-Clause / Apache-2.0 / MIT-0 / MPL-2.0 (certifi) |
| Cầu nối MQTT sang NGSI-LD (tự viết) | Python 3.13, paho-mqtt, HTTPX, pg8000 | khóa trong `core/iot-bridge/uv.lock` | Python-2.0.1 / EPL-2.0 / EDL-1.0 (paho-mqtt) / BSD-3-Clause / MIT / MIT-0 / Apache-2.0 / MPL-2.0 (certifi) |
| Truy vấn kho lạnh ([ADR 0014](docs/adr/0014-cold-audit-archive.md)) | DuckDB | 2.0.0 | MIT |
| Công cụ kho lạnh và lake-api (tự viết) | Python 3.13, DuckDB, pg8000, boto3, FastAPI, PyJWT | khóa trong `core/cold-archive/uv.lock` | Python-2.0.1 / MIT / BSD-3-Clause / Apache-2.0 / MIT-0 |
| Chạy mô hình ngôn ngữ tại chỗ: profile `ai`, `make install` bật mặc định ([ADR 0021](docs/adr/0021-document-assistant.md)) | Ollama | 0.40.16 | MIT |
| Mô hình ngôn ngữ, tải khi `make install` hay `make ai-up` | Qwen3.5 4B | digest trọng số ghim trong `core/ollama/models.txt` | Apache-2.0 |
| Mô hình embedding cho tìm theo nghĩa, tải khi `make install` hay `make ai-up` ([ADR 0080](docs/adr/0080-semantic-retrieval-pgvector.md)) | BGE-M3 (`bge-m3:567m`) | digest trọng số ghim trong `core/ollama/models.txt` | MIT |
| Lấy và lưu số liệu, tùy chọn: profile `observability` ([ADR 0037](docs/adr/0037-observability-profile.md)) | Prometheus | 3.16.0 | Apache-2.0 |
| Trang xem số liệu và log, profile `observability` | Grafana | 13.3.1 | AGPL-3.0 (image chính thức, không sửa, tiến trình riêng) |
| Lưu log, profile `observability` | Grafana Loki | 3.7.10 | AGPL-3.0 (image chính thức, không sửa, tiến trình riêng) |
| Thu log container, profile `observability` | Grafana Alloy | 1.22.0 | Apache-2.0 |
| Hỏi sức khỏe dịch vụ, profile `observability` | Blackbox exporter | 0.29.1 | Apache-2.0 |
| Lưu vết phân tán, profile `observability` ([ADR 0038](docs/adr/0038-distributed-tracing.md)) | Jaeger | 2.20.0 | Apache-2.0 |
| Cho Alloy đọc Docker, chặn lệnh ghi, profile `observability` | docker-socket-proxy (Tecnativa) | 0.5.0 | Apache-2.0 (HAProxy bên trong: GPL-2.0-or-later) |
| Trợ lý hỏi văn bản và dữ liệu (tự viết) | Python 3.13, FastAPI, HTTPX, PyJWT, pg8000, OpenTelemetry, jsonschema, PyYAML | khóa trong `platform/services/assistant/uv.lock` | Python-2.0.1 / MIT / BSD-3-Clause / Apache-2.0 / MIT-0 / MPL-2.0 (certifi) |
| Phân tích câu GraphQL cho guard của trợ lý dữ liệu ([ADR 0027](docs/adr/0027-data-assistant-guarded-graphql.md)) | graphql-core | 3.3.2 | MIT |
| Mã hóa nội dung Web Push trong workflow-api ([ADR 0085](docs/adr/0085-email-and-web-push-notifications.md)) | http-ece | 1.2.1 | MIT |
| Nhận dạng chữ (OCR), tùy chọn: profile `ocr` ([ADR 0092](docs/adr/0092-ocr-for-scanned-uploads.md)) | Tesseract (gói Debian `tesseract-ocr`) | 5.5.0-1+b1 | Apache-2.0 |
| Dữ liệu nhận dạng tiếng Việt, profile `ocr` | `tessdata_fast` `vie` (gói Debian `tesseract-ocr-vie`) | 1:4.1.0-2 | Apache-2.0 |
| Chuyển trang PDF thành ảnh cho OCR, profile `ocr` | Poppler (`pdftoppm`, `pdfinfo`, gói Debian `poppler-utils`) | 25.03.0-5+deb13u4 | GPL-2.0 / GPL-3.0 (chương trình riêng gọi bằng lệnh, không liên kết mã) |
| Phông chữ vẽ ảnh mẫu cho bước smoke của OCR, profile `ocr` | Liberation Sans (gói Debian `fonts-liberation`) | 1:2.1.5-3 | OFL-1.1 |
| Dịch vụ nhận dạng chữ (tự viết), profile `ocr` | Python 3.13, boto3, pg8000 | khóa trong `platform/services/ocr/uv.lock` | Python-2.0.1 / MIT / BSD-3-Clause / Apache-2.0 / MIT-0 |
| Hộp thư giả cho demo, tùy chọn: profile `mail` ([ADR 0085](docs/adr/0085-email-and-web-push-notifications.md)) | Mailpit | 1.33.1 | MIT |
| Phục vụ giao diện; dựng manifest bằng module njs có sẵn trong image ([ADR 0090](docs/adr/0090-installable-web-app.md)) | nginx | 1.30.8 | BSD-2-Clause |
| Giao diện Tầng 2 (tự viết) | React, Mantine, oidc-client-ts, urql, React Router, TanStack Query, rjsf, Tabler Icons (`@tabler/icons-react`) ([ADR 0006](docs/adr/0006-frontend-stack.md)) | khóa trong `platform/web/package-lock.json` | MIT / Apache-2.0 |
| Vẽ bản đồ trong giao diện ([ADR 0024](docs/adr/0024-map-component.md)) | MapLibre GL JS | 6.18.0 | BSD-3-Clause |
| Đọc nền bản đồ PMTiles trong giao diện ([ADR 0056](docs/adr/0056-self-hosted-osm-basemap.md)) | pmtiles | 4.5.0 | BSD-3-Clause |
| Kiểu vẽ nền bản đồ (bỏ chữ, khối nhà, ranh giới) | `@protomaps/basemaps` | 5.7.2 | BSD-3-Clause |
| Cắt nền bản đồ lúc cài, chỉ chạy khi `make basemap` | go-pmtiles | 1.31.2 | BSD-3-Clause |
| Dữ liệu nền bản đồ, tải khi `make basemap`, không nằm trong repo | OpenStreetMap qua bản dựng Protomaps | bản dựng ghim trong `platform/web/basemap.pins` | ODbL-1.0 (ghi nguồn trên bản đồ; tệp cắt ra là cơ sở dữ liệu phái sinh, chia sẻ lại thì theo ODbL) |
| Phông chữ nền bản đồ, chỉ khi `make basemap LABELS=on` | Noto Sans (glyph PBF của basemaps-assets) | commit ghim trong `platform/web/basemap.pins` | OFL-1.1 |
| Phông chữ của giao diện, đóng gói cùng tệp tĩnh ([ADR 0048](docs/adr/0048-bento-tokens-status-tones-font.md)) và chép vào theme đăng nhập Keycloak ([ADR 0076](docs/adr/0076-branded-vietnamese-login-page.md)) | Be Vietnam Pro (`@fontsource/be-vietnam-pro`) | 5.3.0 | OFL-1.1 |
| Ghi tệp Excel khi xuất danh sách ([ADR 0052](docs/adr/0052-catalog-export.md)) và tệp mẫu khi nạp từ tệp ([ADR 0064](docs/adr/0064-import-child-rows-from-file.md)) | write-excel-file | 4.1.1 | MIT |
| Đọc tệp Excel khi nạp dòng con từ tệp ([ADR 0064](docs/adr/0064-import-child-rows-from-file.md)) | read-excel-file | 9.3.14 | MIT (fflate, saxen, unzipper-esm, worker-f: MIT; graceful-fs: BlueOak-1.0.0, chỉ ở bản Node) |
| Kéo thả trong trình thiết kế biểu mẫu, bằng chuột, cảm ứng và bàn phím ([ADR 0096](docs/adr/0096-form-designer.md)) | `@dnd-kit/core`, `@dnd-kit/sortable`, `@dnd-kit/utilities` | 6.3.1, 10.0.0, 3.2.2 | MIT (`@dnd-kit/accessibility`: MIT) |
| Vẽ sơ đồ chỉ xem trong trình thiết kế quy trình ([ADR 0102](docs/adr/0102-process-designer.md)) | `@xyflow/react` | 12.12.1 | MIT (`@xyflow/system`, `classcat`, `zustand`: MIT; `d3-*`: ISC, riêng `d3-ease`: BSD-3-Clause) |
| Đọc, ghi tệp YAML khi xuất, nhập cấu hình giao diện của org ([ADR 0075](docs/adr/0075-preset-carries-org-ui-config.md)) | yaml | 2.8.4 | ISC |
| Dựng tệp PDF khi xuất danh sách, kèm font Roboto ([ADR 0052](docs/adr/0052-catalog-export.md)) | pdfmake | 0.3.14 | MIT (font Roboto: Apache-2.0; sax: BlueOak-1.0.0) |
| Xem bản gốc tệp Word trong trang "Văn bản của trợ lý" ([ADR 0119](docs/adr/0119-unit-assistant-documents.md)) | docx-preview | 0.4.1 | Apache-2.0 (jszip: MIT hay GPL-3.0-or-later, dùng theo MIT; pako: MIT và Zlib; lie, immediate, setimmediate, readable-stream và phụ thuộc: MIT, ISC) |

</details>

Từng thành phần làm gì, cấu hình ở đâu: [docs/tools.md](docs/tools.md). Bố cục thư mục: [AGENTS.md](AGENTS.md#2-bố-cục).

## Đóng góp

Xem [CONTRIBUTING.md](CONTRIBUTING.md), [quy tắc ứng xử](CODE_OF_CONDUCT.md) và quy tắc làm việc ở
[AGENTS.md](AGENTS.md). Báo lỗi tại mục Issues, lỗ hổng bảo mật theo [SECURITY.md](SECURITY.md).
