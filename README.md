<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Mortise DX

Nền tảng chuyển đổi số nguồn mở theo kiến trúc DX-OS Open-Core, giấy phép Apache-2.0. Mỗi tổ chức tự cài trên máy chủ
của mình, dùng chung một mã nguồn, chọn gói nghiệp vụ và thương hiệu riêng.

Bản phát hành mới nhất: [`v1.2.1`](https://github.com/clauki-org/mortise-dx/releases/tag/v1.2.1). Trạng thái từng năng
lực kèm lệnh kiểm chứng: [docs/status.md](docs/status.md). Kịch bản demo 15 phút: [docs/demo.md](docs/demo.md).

## Trong một phút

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

![Kiến trúc Mortise DX: ba tầng trên máy chủ của tổ chức, mọi yêu cầu qua cổng APISIX](docs/assets/architecture.png)

- Mọi yêu cầu của người dùng và gói đi qua APISIX. Mã truy cập do Keycloak cấp ghi đơn vị của người dùng; Hasura,
  workflow-api, files-api, context-api và lake-api chỉ trả dữ liệu của đơn vị đó.
- Số đo thiết bị đi qua Mosquitto (mạng thiết bị riêng) tới iot-bridge, ghi theo chuẩn NGSI-LD vào Scorpio; số đo
  vượt ngưỡng tự khởi tạo hồ sơ BPMN cho đúng đơn vị.
- Trợ lý chạy bằng quyền người hỏi: hỏi văn bản thì trích nguyên văn và nêu nguồn, hỏi dữ liệu thì chỉ chạy câu đọc
  đã qua kiểm duyệt. Mô hình chạy tại chỗ bằng Ollama hoặc qua API bên ngoài như Gemini.
- Ollama, Tesseract, Grafana và Mailpit là thành phần tùy chọn, bật bằng một lệnh `make`.

Lý do chọn từng thành phần: [ADR 0002](docs/adr/0002-core-components.md). Bố cục ba tầng:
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

Giao diện ở `http://localhost:9080/`. Tài khoản demo: `user.a`, `manager.a`, `admin.a` (Xã Thanh Đông), tương tự `.b`,
`.c` cho hai xã khác, `admin.tinh` là quản trị tổ chức; mật khẩu là `DEMO_USER_PASSWORD` trong `.env`. Người duyệt nhập
thêm mã OTP, `make otp` in mã hiện tại. Danh sách đủ, các địa chỉ API và trang quản trị chỉ mở trong máy chủ:
[docs/operations.md](docs/operations.md).

### Mẫu cài và hai bản cài trên một máy

`make install PRESET=<mẫu>` dựng cả một tổ chức bằng một lệnh: tạo `.env`, dựng lõi, cài gói, nạp dữ liệu demo, đặt
thương hiệu theo `presets/<mẫu>/preset.yaml` ([ADR 0058](docs/adr/0058-two-installs-and-install-presets.md)).

| Mẫu | Tổ chức | Gói |
|---|---|---|
| `chinh-quyen` | Tỉnh Thanh Lam và ba xã (hư cấu) | Cơ sở vật chất xã, Kho, Công văn, ba gói văn phòng |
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
icon: building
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
| Tùy chọn | `make ai-up` | Chạy Ollama, tải mô hình đã ghim |
| | `make ocr-up` | Nhận dạng chữ ảnh và PDF scan (Tesseract tiếng Việt) |
| | `make obs-up`, `make obs-down` | Giám sát vận hành: Prometheus, Grafana, Loki |
| | `make mail-up` | Hộp thư thử nghiệm Mailpit |
| | `make basemap` | Cắt nền bản đồ OpenStreetMap cho vùng đã ghim |
| Kiểm tra | `make check-fast` | Giấy phép, cú pháp, hợp đồng API, mọi gói; không cần dựng lõi |
| | `make test`, `make web-check` | Kiểm thử đơn vị dịch vụ; kiểm và dựng giao diện |
| | `make smoke`, `make e2e` | Kiểm tra đầu cuối qua cổng; kịch bản trên trình duyệt |
| | `make heal-check` | Kiểm dịch vụ tự khởi động lại khi tiến trình thoát |
| | `make secrets-scan`, `make vuln-scan`, `make deps-check` | Quét bí mật, lỗ hổng image, phiên bản và giấy phép phụ thuộc |

## Đề yêu cầu và bằng chứng

Yêu cầu lấy từ đề thi Phần mềm nguồn mở OLP 2026 (kiến trúc DX-OS Open-Core). Đề bắt buộc lõi Tầng 1, ít nhất một ứng
dụng có giao diện ở Tầng 2 và bốn nguyên lý thiết kế; bốn không gian [H] Con người số, [P] Quy trình số, [D] Dữ liệu số,
[I] Trí tuệ số là khung tham chiếu, không bắt buộc làm hết.

Nhãn trạng thái, dùng chung với [docs/status.md](docs/status.md):

- **Đã chạy**: kiểm tra ở cột bằng chứng đã qua trong CI. Kiểm nhanh chạy trên mỗi pull request; bài trên máy trắng
  (`make smoke`, `make e2e`, kiểm tra từng gói, cài mẫu, diễn tập khôi phục) chạy trước mỗi bản phát hành.
- **Một phần**: phần kể trong dòng đã chạy; phần sau "Chưa có" chưa làm, hướng làm ở [docs/roadmap.md](docs/roadmap.md).
- **Chưa có**: hướng làm ở [docs/roadmap.md](docs/roadmap.md).

Bài `*.spec.ts` nằm ở `platform/web/e2e/`; kiểm tra từng gói là `make app-smoke APP=<gói>`.

### Yêu cầu bắt buộc

| Yêu cầu | Trạng thái | Bằng chứng |
|---|---|---|
| Lõi Tầng 1 chạy ngầm, không giao diện nghiệp vụ; console quản trị không lộ qua cổng | Đã chạy | `make smoke` |
| Định danh, đăng nhập một lần (Keycloak, OIDC), OTP cho người duyệt, Passkey theo tenant | Đã chạy | `make smoke`, `make e2e` (`passkey.spec.ts`) |
| Cổng API duy nhất (APISIX): yêu cầu thiếu hoặc sai mã truy cập bị chặn, giới hạn tần suất | Đã chạy | `make smoke` |
| Dữ liệu có cấu trúc: PostgreSQL, API GraphQL tự sinh (Hasura CE), quyền theo dòng lọc theo tenant | Đã chạy | `make smoke`, `make check-fast` (mọi quyền lọc theo tenant) |
| Dữ liệu phi cấu trúc: tệp qua `/v1/files` (SeaweedFS), quét mã độc trước khi lưu (ClamAV) | Đã chạy | `make smoke` (tệp thử EICAR bị từ chối), `make e2e` (`documents.spec.ts`) |
| Động cơ quy trình: BPMN (Flowable sau workflow-api), cách ly tenant, vai trò, người lập không tự duyệt, bảng phân cấp thẩm quyền | Đã chạy | `make smoke`, `make test`, `make e2e` (`tasks.spec.ts`) |
| Ít nhất một ứng dụng có giao diện ở Tầng 2, trong không gian H-P-D-I: các dòng [H], [P], [D], [I] ở bảng dưới | Đã chạy | `make e2e`, `make web-check` |
| Nguyên lý (i) tách dữ liệu theo vòng đời: mỗi đêm nhật ký cũ, bản ghi đã đóng theo khai báo của gói và số đo thiết bị cũ xuất sang Parquet (kho lạnh) có kiểm băm, truy vấn gộp nóng và lạnh bằng DuckDB ([ADR 0087](docs/adr/0087-scheduled-cold-archive.md)). Nhật ký bị xóa khỏi CSDL sau khi kiểm; bản ghi đã đóng chỉ khi gói khai. Chưa có: xóa số đo cũ khỏi Scorpio sau khi xuất | Một phần | `make smoke` (kho lạnh theo lịch), `make test`, `make cold-run`, `make cold-verify`, `make cold-query` |
| Nguyên lý (ii) hội tụ IT/OT: số đo qua MQTT → NGSI-LD → luật ngưỡng của gói mở hồ sơ BPMN cho đúng đơn vị; cả hai gói ngành dùng (độ ẩm kho lưu trữ, sản lượng thấp). Chạy với thiết bị giả lập. Bản sao số ở mức thiết bị: mỗi thiết bị là một thực thể NGSI-LD giữ số đo mới nhất, màn hình "Số đo thiết bị" và trang phòng hiện số đo | Đã chạy | `make smoke` (bộ giả lập, luật mẫu), smoke gói `facilities-commune` và `field-ops`, `make e2e` (`devices.spec.ts`, `room-device.spec.ts`) |
| Nguyên lý (iii) quản trị dữ liệu: số trên bảng điều hành kèm cách tính và câu truy vấn, bấm số mở dòng nguồn, nguồn dữ liệu từ view tới bảng gốc đọc từ catalog của PostgreSQL, chỉ số chất lượng dữ liệu của gói, tệp xuất ghi nguồn, nhật ký có chuỗi băm. Chưa có: nguồn dữ liệu theo cột, qua hàm SQL và trước khi vào bảng của gói (biểu mẫu, bộ nạp) | Một phần | `make e2e` (`drilldown.spec.ts`, `lineage.spec.ts`, `catalog.spec.ts`, `audit.spec.ts`), `make smoke` (`lineage.sql`, `audit_reader.sql`), smoke gói (`tests/data-quality.sh`, `tests/lineage.sh`), `make audit-verify` |
| Nguyên lý (iv) zero-trust gắn GitOps: mọi yêu cầu qua cổng kiểm mã truy cập, quét mã độc mọi tệp tải lên trước khi lưu, tự dựng lại dịch vụ khi tiến trình thoát, diễn tập khôi phục trên máy trắng, phát hành theo tag. Máy chủ tự kéo tag mới đã viết, chưa cài trên máy chủ nào | Một phần | `make smoke`, CI: `make heal-check`, `make restore-drill`; `.github/workflows/release.yml` |

### Năng lực khác đề nêu

<details>
<summary>Năng lực của Tầng 1, bốn không gian H-P-D-I và Tầng 3 (tham chiếu, không bắt buộc)</summary>

| Năng lực | Trạng thái | Bằng chứng |
|---|---|---|
| Tầng 1, tìm toàn văn: chỉ mục toàn văn của PostgreSQL trên bảng gói khai, gõ không dấu vẫn khớp; ô tìm chung chỉ trả dòng, hồ sơ, tệp người hỏi được xem ([ADR 0093](docs/adr/0093-full-text-search.md)). Chưa có: tìm trong bảng con, tệp văn phòng chưa qua nhận dạng chữ | Một phần | `make check-fast`, `make test` (`test_case_search.py`), `make e2e` (`search.spec.ts`, `search-cases.spec.ts`), smoke gói `drive` |
| Tầng 1, che dữ liệu cá nhân: gói khai cột và vai trò được đọc bản gốc, vai trò khác nhận bản che ở danh mục, tệp xuất, API và trợ lý; kiểm nhanh chặn cột lộ ([ADR 0094](docs/adr/0094-personal-data-masking.md)). Chưa có: tự dò cột có dạng dữ liệu cá nhân | Một phần | `make check-fast` (`check-personal-data.py`), `make e2e` (`personal-data.spec.ts`) |
| Tầng 1, có một phần: đóng băng số liệu theo chuỗi thời gian (số tổng hợp dựng lại mỗi đêm, chưa chốt theo kỳ), nạp dữ liệu theo lô (nạp từ tệp trên giao diện, chưa có API), hàng đợi (thông báo đi qua hàng đợi trong CSDL, chưa có hàng đợi chung chống chối bỏ), sinh báo cáo từ mẫu (PDF, chưa có Word) | Một phần | [docs/roadmap.md](docs/roadmap.md) |
| Tầng 1, chưa có: két sắt khóa và bí mật, chữ ký số (PKI, HSM), tường lửa ứng dụng web (WAF) tại cổng, đa ngôn ngữ, kịch bản tự động hóa ngầm (serverless), trục truyền phát sự kiện | Chưa có | [docs/roadmap.md](docs/roadmap.md) |
| [H] Con người số: "Việc của tôi", Kanban và Lịch, chuông thông báo; email và thông báo đẩy của trình duyệt theo lựa chọn từng người (gửi thư vào Mailpit chỉ kiểm khi chạy `make mail-up`, chưa chạy trong CI); ba gói văn phòng "Giao việc", "Bảng tin nội bộ", "Ổ đĩa đơn vị"; giao diện dùng được trên điện thoại, cài được lên màn hình chính khi có HTTPS, chưa kiểm trên điện thoại thật ([ADR 0090](docs/adr/0090-installable-web-app.md)). Chưa có: trao đổi hai chiều, làm việc ngoại tuyến | Một phần | `make e2e` (`catalog-views.spec.ts`, `notifications.spec.ts`, `notification-settings.spec.ts`, `tasks-app.spec.ts`, `bulletin.spec.ts`, `drive.spec.ts`, `field-ops.spec.ts` ở cỡ điện thoại, `pwa.spec.ts`), smoke ba gói |
| [H] Kho tri thức: loại tin "Sổ tay" của gói Bảng tin nội bộ; văn bản pháp quy gói đưa cho trợ lý (`apps/<gói>/knowledge/`). Chưa có: trang tri thức có mục lục, liên kết giữa các trang và lịch sử sửa | Một phần | `make e2e` (`bulletin.spec.ts`), `make smoke` (văn bản của trợ lý đọc theo tenant) |
| [P] Quy trình số: lập hồ sơ từ một dòng danh mục, người lập không tự duyệt, bảng phân cấp, tin công khai và đăng ký nhận, theo dõi hồ sơ, niêm phong bằng băm; trình thiết kế biểu mẫu kéo thả ([ADR 0096](docs/adr/0096-form-designer.md)) và trình thiết kế quy trình dạng danh sách bước kèm sơ đồ chỉ xem ([ADR 0102](docs/adr/0102-process-designer.md)) cho quản trị org. Chưa có: thanh toán, hóa đơn, nhân sự và KPI, giải mã tài liệu chỉ trên RAM; quản lý dự án mới có bảng việc của gói "Giao việc" | Một phần | `make e2e` (`record.spec.ts`, `notices.spec.ts`, `cases.spec.ts`, `edit-mode.spec.ts`, `form-designer.spec.ts`, `process-designer.spec.ts`), `make smoke` (`core-sealed`), `make test` (`test_design_bpmn.py`) |
| [P] Văn phòng điện tử (e-Office): ba gói văn phòng (giao việc, bảng tin có xác nhận đã đọc, ổ đĩa giữ một bản hiệu lực cho mỗi số văn bản), quy trình duyệt có quy tắc người lập không tự duyệt và OTP; gói "Công văn": sổ văn bản đến, đi, lãnh đạo bút phê giao xử lý kèm hạn, người lập không tự phát hành ([ADR 0106](docs/adr/0106-correspondence-package.md)). Giao việc của quy trình cho một người cụ thể trong đơn vị viết xong, bài e2e chưa chạy trong CI ([ADR 0111](docs/adr/0111-task-record-and-person-assignment.md)). Chưa có: trình ký số, cấp số tự động, chọn người xử lý ngay trong biểu mẫu bút phê | Một phần | smoke gói `tasks`, `bulletin`, `drive`, `correspondence`, `make e2e` (`tasks-app.spec.ts`, `bulletin.spec.ts`, `drive.spec.ts`, `correspondence.spec.ts`) |
| [D] Dữ liệu số: dữ liệu thiết bị theo NGSI-LD, bản đồ WebGIS (MapLibre, nền OpenStreetMap tự lưu trữ, nền kiểm tay), bảng điều hành có "Xem cách tính", bấm số mở đúng các dòng nguồn; trang "Kho dữ liệu": số tổng hợp theo ngày, tháng dựng mỗi đêm ([ADR 0095](docs/adr/0095-lakehouse-aggregates-and-cold-reader.md)); báo cáo theo mẫu của gói điền số bằng quyền người xuất, tải PDF để trình ký ([ADR 0103](docs/adr/0103-report-templates.md)). Chưa có: bảng tổng hợp do gói khai, xuất báo cáo ra Word, cổng dịch vụ dữ liệu (DaaS) cho ứng dụng bên ngoài | Một phần | `make smoke`, `make e2e` (`map.spec.ts`, `dashboard.spec.ts`, `drilldown.spec.ts`, `lake.spec.ts`, `report.spec.ts`), `make check-fast` (`check-report-config.py`), `make test` (`test_lake.py`, `test_api.py` của cold-archive) |
| [D] Phòng đọc ảo chống sửa xóa: quản trị đơn vị đọc dòng gốc đã lưu trữ trong kho lạnh qua `/v1/lake`, chỉ đọc, kèm kiểm băm của tệp. Chưa có: xem tài liệu lưu trữ trên trình duyệt mà không tải về, khóa chống xóa trên kho lạnh (sửa tệp chỉ bị phát hiện khi kiểm băm) | Một phần | `make e2e` (`lake.spec.ts`), `make test` (`test_api.py` của cold-archive) |
| [D] Cổng đối soát sổ cái bất biến: nhật ký thay đổi nối chuỗi băm, hồ sơ niêm phong bằng băm, tệp kho lạnh kiểm băm; quản trị đơn vị tự kiểm chuỗi băm và hồ sơ đã niêm phong trên giao diện ([ADR 0089](docs/adr/0089-audit-log-screen-and-verification.md)). Chưa có: sổ cái tách khỏi CSDL, cổng cho bên ngoài đối soát | Một phần | `make smoke` (`audit_reader.sql`, `core-sealed`), `make audit-verify`, `make e2e` (`audit.spec.ts`) |
| [D] Bản sao số: mỗi thiết bị là một thực thể NGSI-LD giữ số đo mới nhất, màn hình "Số đo thiết bị" và trang phòng hiện số đo. Chưa có: thực thể cho phòng, trạm hay tài sản, lịch sử số đo trên giao diện | Một phần | `make e2e` (`devices.spec.ts`, `room-device.spec.ts`) |
| [I] Trí tuệ số: trợ lý hỏi văn bản trả lời bằng câu trích nguyên văn đã kiểm, từ chối khi không đủ căn cứ; trợ lý hỏi dữ liệu chạy câu GraphQL chỉ đọc qua bộ kiểm duyệt truy vấn, bằng quyền người hỏi; có lượt đo. Hỏi dữ liệu theo ý định viết xong, bật bằng `ASSISTANT_DATA_MODE=intents`: mô hình chỉ dịch câu hỏi, bộ luật trong mã trả lời kèm dòng phạm vi hay từ chối câu ngoài quyền kèm mã luật; đo ngày 2026-12-02: Gemini từ chối 63/63 câu ngoài quyền, đúng số 40/45 câu trong quyền, qwen3.5:4b tại chỗ không trả dòng ngoài quyền nhưng dịch sai nhiều ([ADR 0084](docs/adr/0084-data-assistant-intents.md)). Tìm kết hợp từ khóa và véc-tơ (pgvector, bge-m3) trong quyền người hỏi viết xong, bật bằng `.env`; đo bước tìm ngày 2026-11-29, mặc định vẫn là từ khóa ([ADR 0080](docs/adr/0080-semantic-retrieval-pgvector.md)). Nhận dạng chữ (OCR) ảnh và PDF scan tải lên bằng Tesseract tiếng Việt tại chỗ, profile `ocr`: nhãn "Đã nhận dạng chữ" trên tệp, trợ lý trích nguyên văn từ chữ nhận dạng và ghi rõ nguồn đó ([ADR 0092](docs/adr/0092-ocr-for-scanned-uploads.md)); chưa đo trên văn bản scan thật. Trang "Giám sát trợ lý" cho quản trị đơn vị: số lượt theo ngày và kết quả, lý do, mô hình, thời gian, không có câu hỏi ([ADR 0091](docs/adr/0091-assistant-monitoring-screen.md)) | Một phần | `make e2e` (`assistant-routed.spec.ts`, `assistant-runs.spec.ts`), `make test` (bộ luật ý định trên bộ câu theo vai trò; Tesseract thật trên ảnh và PDF vẽ lúc kiểm), `make smoke` (tìm theo nghĩa không trả đoạn của tenant khác; nhận dạng chữ khi chạy `make ocr-up`); lượt đo ngày 2026-11-28 và 2026-12-02: [docs/assistant-eval.md](docs/assistant-eval.md) |
| [I] Quản trị và giám sát tác tử AI: trang "Giám sát trợ lý" (số lượt theo ngày và kết quả, lý do, mô hình, thời gian); trợ lý chạy bằng quyền người hỏi; gói giữ dữ liệu cần bảo vệ không gửi dòng ra API mô hình ngoài. Chưa có: tác tử tự làm việc thay người, trang bật tắt và đặt quyền, hạn mức cho từng tác tử | Một phần | `make e2e` (`assistant-runs.spec.ts`), `make test` (`test_runs.py`) |
| Tầng 3 cắm vào, rút ra | Đã chạy | CI: cài bảy gói; gỡ gói Công văn và ba gói văn phòng rồi `make smoke`; gỡ từng gói còn lại, `make smoke` sau mỗi lần gỡ |

</details>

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
| Chạy mô hình ngôn ngữ tại chỗ, tùy chọn: profile `ai` ([ADR 0021](docs/adr/0021-document-assistant.md)) | Ollama | 0.40.16 | MIT |
| Mô hình ngôn ngữ, tải khi `make ai-up` | Qwen3.5 4B | digest trọng số ghim trong `core/ollama/models.txt` | Apache-2.0 |
| Mô hình embedding cho tìm theo nghĩa, tải khi `make ai-up` ([ADR 0080](docs/adr/0080-semantic-retrieval-pgvector.md)) | BGE-M3 (`bge-m3:567m`) | digest trọng số ghim trong `core/ollama/models.txt` | MIT |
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
| Phục vụ giao diện; dựng manifest bằng module njs có sẵn trong image ([ADR 0090](docs/adr/0090-installable-web-app.md)) | nginx | 1.30.6 | BSD-2-Clause |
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

</details>

Từng thành phần làm gì, cấu hình ở đâu: [docs/tools.md](docs/tools.md). Bố cục thư mục: [AGENTS.md](AGENTS.md#2-bố-cục).

## Đóng góp

Xem [CONTRIBUTING.md](CONTRIBUTING.md), [quy tắc ứng xử](CODE_OF_CONDUCT.md) và quy tắc làm việc ở
[AGENTS.md](AGENTS.md). Báo lỗi tại mục Issues, lỗ hổng bảo mật theo [SECURITY.md](SECURITY.md).
