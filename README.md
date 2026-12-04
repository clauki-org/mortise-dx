<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Mortise DX

Nền tảng chuyển đổi số nguồn mở theo kiến trúc DX-OS Open-Core. Bản phát hành mới nhất:
[`v1.2.1`](https://github.com/clauki-org/mortise-dx/releases/tag/v1.2.1). Trạng thái chi tiết từng năng lực, kèm lệnh
kiểm chứng: [docs/status.md](docs/status.md).

## Trong một phút

Mortise DX tách hệ thống của một tổ chức thành ba tầng. **Tầng 1** là lõi chạy ngầm, không có giao diện: đăng nhập
một lần, một cổng API duy nhất, dữ liệu có cấu trúc và tệp, quy trình BPMN, dữ liệu thiết bị. **Tầng 2** là các thành
phần dùng chung có giao diện (danh mục, biểu mẫu, theo dõi hồ sơ, bảng điều hành, bản đồ, trợ lý, báo cáo), không
chứa từ ngữ của ngành nào. **Tầng 3** là gói nghiệp vụ: phần lớn là tệp khai báo nói thành phần nào hiện bảng nào, quy
trình nào, ai được làm gì; cài vào hay gỡ ra mà lõi vẫn chạy.

Mỗi tổ chức lắp hệ thống của mình từ cùng một mã nguồn. Thương hiệu là dữ liệu (`branding.json` của bản cài). Trang là
các khối ghép từ thành phần. Gói bật, tắt được cho cả org trên trang "Ứng dụng". Quản trị org đổi nhãn, kiểu trình
bày, khối và thêm trường tùy chỉnh trong chế độ "Chỉnh sửa", không cần dựng lại. Hai mẫu cài minh họa điều đó trên
cùng một mã nguồn: một chính quyền tỉnh hư cấu với các xã (gói cơ sở vật chất xã, gói Kho), và một công ty điện mặt
trời hư cấu (gói Kho, gói vận hành hiện trường); cả hai cài thêm ba gói văn phòng và gói Công văn. Dữ liệu và mã
nguồn nằm trên máy chủ của tổ chức.

Hướng dẫn: [quản trị org](docs/guides/quan-tri-org.md), [người dùng](docs/guides/nguoi-dung.md), [kịch bản demo 15
phút](docs/demo.md). Năng lực chưa có và hướng làm: [docs/roadmap.md](docs/roadmap.md).

## Thuật ngữ

| Từ | Nghĩa |
|---|---|
| Bản cài, org | Một tổ chức chạy bản cài riêng của mình (một máy chủ, một `.env`). Trong mã, lựa chọn của org (gói bật hay tắt, phần chỉnh, trường tùy chỉnh) gắn với tenant gốc, tức tenant không có cha; quản trị org là `tenant_admin` của tenant gốc |
| Đơn vị, tenant | Một đơn vị trong org, dữ liệu tách biệt với đơn vị khác: mỗi xã, tỉnh, công ty là một tenant. Tenant cha đọc được số tổng hợp của tenant con khi có vai trò `rollup_reader` |
| Gói | Ứng dụng nghiệp vụ Tầng 3 ở `apps/<gói>/`; trên giao diện là một ứng dụng trên ô "Chọn ứng dụng" của menu và một thẻ trên trang "Ứng dụng" |
| Thành phần | Khả năng dùng chung Tầng 2 (danh mục, biểu mẫu, bảng điều hành, bản đồ, theo dõi hồ sơ, trợ lý, báo cáo), cấu hình theo schema ở `contracts/` |
| Khối, trang | Khối là một thành phần đặt trên một trang; trang (thành phần `page`) xếp nhiều khối, mỗi khối một kiểu trình bày |
| Guard | Bộ lọc câu GraphQL của trợ lý hỏi dữ liệu: chỉ một câu đọc, chỉ bảng và cột gói khai, có giới hạn số dòng ([ADR 0027](docs/adr/0027-data-assistant-guarded-graphql.md)) |
| Công thức cài (preset) | Tệp `presets/<mẫu>/preset.yaml`: gói, thương hiệu, tenant và dữ liệu demo của một org; `make install PRESET=<mẫu>` dựng theo tệp đó |

Bản cài chính quyền có hai tenant gốc: `tinh-mau` (tỉnh và ba xã) và `tinh-khac`. `tinh-khac` chỉ là tenant thử chính
sách bắt buộc OTP; lựa chọn của quản trị `tinh-mau` không áp cho nó.

Mã tenant là định danh cố định (tenant trong CSDL, trong token, tên group của Keycloak); tên hiển thị chỉ là nhãn,
org đổi được mà không phải chuyển dữ liệu. Tên của các tenant demo, đều hư cấu:

| Mã tenant | Tên hiển thị |
|---|---|
| `tinh-mau` | Tỉnh Thanh Lam |
| `xa-a` | Xã Thanh Đông |
| `xa-b` | Xã Thanh Tây |
| `xa-c` | Xã Thanh Nam |
| `tinh-khac` | Tỉnh Bạch Vân |
| `dmt` | Công ty Điện mặt trời Lục Nguyên |

## Đề yêu cầu và bằng chứng

Các yêu cầu lấy từ đề thi Phần mềm nguồn mở OLP 2026 (kiến trúc DX-OS Open-Core). Đề bắt buộc ba phần (mục 3 và 4 của
đề): lõi Tầng 1 chạy ngầm, ít nhất một ứng dụng có giao diện ở Tầng 2, và bốn nguyên lý thiết kế. Các năng lực kể trong
bốn không gian [H] Con người số, [P] Quy trình số, [D] Dữ liệu số, [I] Trí tuệ số là khung kiến trúc để tham chiếu,
không bắt buộc làm hết.

Nhãn trạng thái, dùng chung với [docs/status.md](docs/status.md):

- **Đã chạy**: kiểm tra tự động ở cột bằng chứng đã qua trong CI. Kiểm nhanh (`make check-fast`, `make test`, quét bí
  mật) chạy trên mỗi pull request và commit vào `main`; `make web-check` chạy trên mỗi commit vào `main` và khi pull
  request đổi giao diện, gói, hợp đồng, script hay CI. Bài trên máy trắng (`make smoke`, `make e2e`, smoke gói, cài mẫu, diễn tập khôi phục) chạy khi
  gọi tay và trước mỗi bản phát hành.
- **Một phần**: phần kể trong dòng đã chạy; phần sau "Chưa có" chưa làm, hướng làm ở [docs/roadmap.md](docs/roadmap.md).
- **Viết xong**: có mã và kiểm tra tự động, nhưng bài cần lõi đang chạy chưa qua trong CI.
- **Chưa có**: hướng làm ở [docs/roadmap.md](docs/roadmap.md).

Tên bài `*.spec.ts` ở `platform/web/e2e/`; smoke gói là `make app-smoke APP=<gói>`.

### Yêu cầu bắt buộc

| Yêu cầu | Trạng thái | Bằng chứng |
|---|---|---|
| Lõi Tầng 1 chạy ngầm, không giao diện nghiệp vụ; console quản trị không lộ qua cổng | Đã chạy | `make smoke` |
| Định danh, đăng nhập một lần (Keycloak, OIDC), OTP cho người duyệt, Passkey theo tenant | Đã chạy | `make smoke`, `make e2e` (`passkey.spec.ts`) |
| Cổng API duy nhất (APISIX): không token hay token giả bị chặn, giới hạn tần suất | Đã chạy | `make smoke` |
| Dữ liệu có cấu trúc: PostgreSQL, API GraphQL tự sinh (Hasura CE), quyền theo dòng lọc theo tenant | Đã chạy | `make smoke`, `make check-fast` (mọi quyền lọc theo tenant) |
| Dữ liệu phi cấu trúc: tệp qua `/v1/files` (SeaweedFS), quét mã độc trước khi lưu (ClamAV) | Đã chạy | `make smoke` (tệp thử EICAR bị từ chối), `make e2e` (`documents.spec.ts`) |
| Động cơ quy trình: BPMN (Flowable sau workflow-api), cách ly tenant, vai trò, người lập không tự duyệt, bảng phân cấp thẩm quyền | Đã chạy | `make smoke`, `make test`, `make e2e` (`tasks.spec.ts`) |
| Ít nhất một ứng dụng có giao diện ở Tầng 2, trong không gian H-P-D-I: các dòng [H], [P], [D], [I] ở bảng dưới | Đã chạy | `make e2e`, `make web-check` |
| Nguyên lý (i) tách dữ liệu theo vòng đời: mỗi đêm nhật ký cũ, bản ghi đã đóng theo khai báo của gói và số đo thiết bị cũ xuất sang Parquet (kho lạnh) có kiểm băm, truy vấn gộp nóng và lạnh bằng DuckDB ([ADR 0087](docs/adr/0087-scheduled-cold-archive.md)). Nhật ký bị xóa khỏi CSDL sau khi kiểm; bản ghi đã đóng chỉ khi gói khai. Chưa có: xóa số đo cũ khỏi Scorpio sau khi xuất | Một phần | `make smoke` (kho lạnh theo lịch), `make test`, `make cold-run`, `make cold-verify`, `make cold-query` |
| Nguyên lý (ii) hội tụ IT/OT: số đo qua MQTT → NGSI-LD → luật ngưỡng của gói mở hồ sơ BPMN cho đúng đơn vị; cả hai gói ngành dùng (độ ẩm kho lưu trữ, sản lượng thấp). Chạy với thiết bị giả lập. Bản sao số ở mức thiết bị: mỗi thiết bị là một thực thể NGSI-LD giữ số đo mới nhất, màn hình "Số đo thiết bị" và trang phòng hiện số đo | Đã chạy | `make smoke` (bộ giả lập, luật mẫu), smoke gói `facilities-commune` và `field-ops`, `make e2e` (`devices.spec.ts`, `room-device.spec.ts`) |
| Nguyên lý (iii) quản trị dữ liệu: số trên bảng điều hành kèm cách tính và câu truy vấn, bấm số mở dòng nguồn, nguồn dữ liệu từ view tới bảng gốc đọc từ catalog của PostgreSQL, chỉ số chất lượng dữ liệu của gói, tệp xuất ghi nguồn, nhật ký có chuỗi băm. Chưa có: nguồn dữ liệu theo cột, qua hàm SQL và trước khi vào bảng của gói (biểu mẫu, bộ nạp) | Một phần | `make e2e` (`drilldown.spec.ts`, `lineage.spec.ts`, `catalog.spec.ts`, `audit.spec.ts`), `make smoke` (`lineage.sql`, `audit_reader.sql`), smoke gói (`tests/data-quality.sh`, `tests/lineage.sh`), `make audit-verify` |
| Nguyên lý (iv) zero-trust gắn GitOps: mọi yêu cầu qua cổng kiểm token, quét mã độc mọi tệp tải lên trước khi lưu, tự dựng lại dịch vụ khi tiến trình thoát, diễn tập khôi phục trên máy trắng, phát hành theo tag. Máy chủ tự kéo tag mới đã viết, chưa cài trên máy chủ nào | Một phần | `make smoke`, CI: `make heal-check`, `make restore-drill`; `.github/workflows/release.yml` |

### Năng lực khác đề nêu (tham chiếu, không bắt buộc)

Gồm năng lực của Tầng 1, của bốn không gian H-P-D-I và Tầng 3 cắm vào, rút ra.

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
| [I] Trí tuệ số: trợ lý hỏi văn bản trả lời bằng câu trích nguyên văn đã kiểm, từ chối khi không đủ căn cứ; trợ lý hỏi dữ liệu chạy câu GraphQL chỉ đọc qua guard bằng quyền người hỏi; có lượt đo. Hỏi dữ liệu theo ý định viết xong, bật bằng `ASSISTANT_DATA_MODE=intents`: mô hình chỉ dịch câu hỏi, bộ luật trong mã trả lời kèm dòng phạm vi hay từ chối câu ngoài quyền kèm mã luật; đo ngày 2026-12-02: Gemini từ chối 63/63 câu ngoài quyền, đúng số 40/45 câu trong quyền, qwen3.5:4b tại chỗ không trả dòng ngoài quyền nhưng dịch sai nhiều ([ADR 0084](docs/adr/0084-data-assistant-intents.md)). Tìm kết hợp từ khóa và véc-tơ (pgvector, bge-m3) trong quyền người hỏi viết xong, bật bằng `.env`; đo bước tìm ngày 2026-11-29, mặc định vẫn là từ khóa ([ADR 0080](docs/adr/0080-semantic-retrieval-pgvector.md)). Nhận dạng chữ (OCR) ảnh và PDF scan tải lên bằng Tesseract tiếng Việt tại chỗ, profile `ocr`: nhãn "Đã nhận dạng chữ" trên tệp, trợ lý trích nguyên văn từ chữ nhận dạng và ghi rõ nguồn đó ([ADR 0092](docs/adr/0092-ocr-for-scanned-uploads.md)); chưa đo trên văn bản scan thật. Trang "Giám sát trợ lý" cho quản trị đơn vị: số lượt theo ngày và kết quả, lý do, mô hình, thời gian, không có câu hỏi ([ADR 0091](docs/adr/0091-assistant-monitoring-screen.md)) | Một phần | `make e2e` (`assistant-routed.spec.ts`, `assistant-runs.spec.ts`), `make test` (bộ luật ý định trên bộ câu theo vai trò; Tesseract thật trên ảnh và PDF vẽ lúc kiểm), `make smoke` (tìm theo nghĩa không trả đoạn của tenant khác; nhận dạng chữ khi chạy `make ocr-up`); lượt đo ngày 2026-11-28 và 2026-12-02: [docs/assistant-eval.md](docs/assistant-eval.md) |
| [I] Quản trị và giám sát tác tử AI: trang "Giám sát trợ lý" (số lượt theo ngày và kết quả, lý do, mô hình, thời gian); trợ lý chạy bằng quyền người hỏi; gói giữ dữ liệu cần bảo vệ không gửi dòng ra API mô hình ngoài. Chưa có: tác tử tự làm việc thay người, trang bật tắt và đặt quyền, hạn mức cho từng tác tử | Một phần | `make e2e` (`assistant-runs.spec.ts`), `make test` (`test_runs.py`) |
| Tầng 3 cắm vào, rút ra | Đã chạy | CI: cài bảy gói; gỡ gói Công văn và ba gói văn phòng rồi `make smoke`; gỡ từng gói còn lại, `make smoke` sau mỗi lần gỡ |

## Chỉnh ở đâu

Ba cột là ba danh sách độc lập, đọc theo cột: mỗi cột kể những gì chỉnh được ở chỗ đó, không phải ba cách làm cùng một
việc.

| Chỉnh trên giao diện (quản trị org) | Sửa tệp khai báo của gói | Lệnh trên máy chủ (người vận hành) |
|---|---|---|
| Bật, tắt gói cho cả org (trang "Ứng dụng") | `app.yaml`: menu, trang, khối, vai trò thấy từng mục | Cài, gỡ gói: `make app-install APP=<gói>`, `make app-uninstall` |
| Nhãn, ẩn hiện, thứ tự của mục menu, cột, trường, khối (chế độ "Chỉnh sửa") | Cấu hình thành phần: danh mục, biểu mẫu, bảng điều hành, bản đồ, trang, trợ lý, mẫu báo cáo | Dựng một org theo mẫu: `make install PRESET=<mẫu>` |
| Kiểu trình bày của mục và khối (Bảng, Thẻ, Kanban, Lịch, Gọn, Đầy đủ…) trong các kiểu gói đã khai | BPMN và khai báo bước (biểu mẫu, nút của từng bước) | Thương hiệu: `branding.json` trong thư mục `MORTISE_BRANDING_DIR`, không cần dựng lại image |
| Thêm, gỡ khối mà gói đã khai; ngưỡng của thẻ số | Luật ngưỡng thiết bị, bảng phân cấp thẩm quyền mặc định, settings | Xóa OTP hay Passkey của một tài khoản khi mất thiết bị: trang quản trị Keycloak |
| Trường tùy chỉnh (chữ, số, ngày, lựa chọn) trên bảng gói đã mở cho trường tùy chỉnh | Quyền dữ liệu Hasura (lọc theo tenant) | Tài khoản thiết bị: `make device-add` |
| Biểu mẫu: phần, hai trường một dòng, thêm bắt buộc, gợi ý, kiểu ô, vị trí trường tùy chỉnh ("Thiết kế biểu mẫu") | Kiểu trường, quy trình hay bảng mà biểu mẫu gửi tới | |
| Bước của quy trình trong tập con: thêm, bớt, sắp lại, người làm, nút duyệt, nhánh rẽ, bước chờ ("Thiết kế quy trình", quản trị org) | Quy trình ngoài tập con (điều kiện tự viết, nhiều nhánh), biểu mẫu của bước | |
| "Về mặc định" xóa phần đã chỉnh | **Migration SQL**: bảng, view tính số, ràng buộc | Xóa tài khoản, vai trò ngoài `manager`, `tenant_admin`, `rollup_reader`: trang quản trị Keycloak, chỉ mở trong máy chủ |
| Cách đăng nhập của từng đơn vị: OTP cho mọi người hay chỉ người duyệt, Passkey (trang "Đăng nhập") | `protected_data` trong `app.yaml`: gói giữ dữ liệu cần bảo vệ | |
| Vai trò nhận từng bước ở đơn vị con, trong các vai trò gói cho chọn (trang "Phân cấp thẩm quyền", quản trị tenant cha) | `choices` của bảng phân cấp: vai trò được chọn ở từng dòng | |
| Tài khoản của đơn vị: tạo, vai trò, khóa, mật khẩu tạm (trang "Người dùng", mọi quản trị đơn vị) | | Đồng bộ lại danh bạ sau khi sửa trên Keycloak: `make users-sync` |
| Tên org, gói bật và quản trị đầu tiên của bản cài trắng (trang `/setup`, một lần, cần mã thiết lập) | | Mã thiết lập cho `/setup`: `make install PRESET=blank` in mã, `make setup-code` cấp lại |
| Tên, khẩu hiệu, logo, màu của bản cài (trang "Thương hiệu", quản trị org) | | |

Gói "chỉ gồm tệp khai báo" (`DECLARATIVE_APPS` trong Makefile, ví dụ `supplies-commune`, `field-ops`, `tasks`) không có mã chạy,
nhưng vẫn có migration SQL: bảng mới và số tính sẵn cần người viết SQL. `facilities-commune` còn một bộ nạp dữ liệu
demo bằng Python nên không nằm trong danh sách đó. Cách làm từng việc trên giao diện:
[docs/guides/quan-tri-org.md](docs/guides/quan-tri-org.md).

## Chạy từ mã nguồn

Yêu cầu: Linux hoặc macOS, Docker Engine 24+ với Compose v2, `make`, `curl`, `jq`, `openssl` và
[`uv`](https://docs.astral.sh/uv/) (`make smoke` dùng nó để kiểm token theo hợp đồng). RAM đã đo ở mục
[Mẫu cài và hai bản cài trên một máy](#mẫu-cài-và-hai-bản-cài-trên-một-máy); riêng ClamAV cần khoảng 1 GB theo tài liệu
của ClamAV ([ADR 0010](docs/adr/0010-upload-malware-scan.md)). Phát triển giao diện cần thêm Node.js 26.

```bash
make up      # tạo .env với bí mật ngẫu nhiên, dựng lõi, chờ sẵn sàng
make seed    # tài khoản demo cho 3 xã của "Tỉnh Thanh Lam" (hư cấu) và quyền dữ liệu
make smoke   # kiểm tra đầu-cuối qua cổng
make e2e     # kịch bản demo trên trình duyệt (cần Node và hai gói: make app-install APP=facilities-commune, APP=supplies-commune)
```

| Địa chỉ | Dịch vụ |
|---|---|
| `http://localhost:9080/` | Giao diện (đăng nhập bằng tài khoản demo bên dưới) |
| `http://localhost:9080/auth/...` | Đăng nhập, cấp token (qua cổng) |
| `http://localhost:9080/v1/graphql` | API dữ liệu, bắt buộc token |
| `http://localhost:9080/v1/setup` | Thiết lập lần đầu của bản cài trắng: không token, đòi mã thiết lập, khóa sau khi xong ([ADR 0109](docs/adr/0109-first-run-setup.md)) |
| `http://localhost:9080/v1/demo-accounts` | Danh sách tài khoản demo cho trang đăng nhập: không token; đặt `MORTISE_DEMO_PIN` thì đòi mã PIN, bản cài chỉ chạy trên máy này không đặt mã thì mở luôn ([ADR 0113](docs/adr/0113-demo-account-list-behind-pin.md)) |
| `http://localhost:9080/v1/workflow/...` | API quy trình, bắt buộc token |
| `http://localhost:9080/v1/files` | API tệp, bắt buộc token |
| `http://localhost:9080/v1/context/entities` | Dữ liệu thiết bị (NGSI-LD), chỉ đọc, bắt buộc token |
| `http://localhost:9080/v1/lake/catalog` | Kho dữ liệu: bảng tổng hợp và dòng gốc đã lưu trữ, chỉ đọc, bắt buộc token |
| `http://localhost:9080/v1/assistant/questions` | Trợ lý hỏi văn bản, bắt buộc token; trả lời cần bật profile `ai` hay khai API |
| `http://localhost:9080/v1/assistant/data-queries` | Trợ lý hỏi dữ liệu: câu GraphQL chỉ đọc qua guard, bắt buộc token; không cần mô hình |
| `http://localhost:9080/v1/assistant/package-drafts` | Trợ lý soạn bản nháp cấu hình gói, chỉ quản trị đơn vị; cần mô hình, nên dùng API ([ADR 0071](docs/adr/0071-package-config-drafts.md)) |
| `http://127.0.0.1:8081/auth/admin` | Quản trị Keycloak (chỉ máy chủ) |
| `http://127.0.0.1:8082/console` | Quản trị Hasura (chỉ máy chủ) |
| `http://127.0.0.1:8083/flowable-rest/docs` | REST API của Flowable (chỉ máy chủ) |
| `http://127.0.0.1:9090/ngsi-ld/v1/...` | API NGSI-LD của Scorpio, không xác thực (chỉ máy chủ) |
| `http://127.0.0.1:3000` | Grafana: số liệu, log, sức khỏe dịch vụ (chỉ máy chủ, sau `make obs-up`) |
| `http://127.0.0.1:8025` | Mailpit: thư thông báo của bản demo (chỉ máy chủ, sau `make mail-up`) |

Trang quản trị Keycloak, Hasura, Flowable và Grafana là công cụ kỹ thuật cho người vận hành, chỉ mở trong máy chủ; lõi không có giao
diện cho người dùng nghiệp vụ. Cách gọi API kèm ví dụ và ý nghĩa mã lỗi: [docs/api.md](docs/api.md).

Sao lưu và khôi phục (đã kiểm: sao lưu trong lúc đang tải tệp lên, xóa sạch lõi, dựng lại, khôi phục, `core.files`
khớp kho tệp, `make smoke` qua):

```bash
make backup                                       # CSDL, tệp, .env → ~/.local/share/mortise-dx/backups/<thời điểm>
make restore FROM=<thư mục sao lưu> CONFIRM=yes   # GHI ĐÈ dữ liệu hiện tại
```

Bản sao lưu được mã hóa bằng khóa `~/.config/mortise-dx/backup.key` (`MORTISE_BACKUP_KEY` để đổi), do `make backup`
tạo lần đầu; khóa không nằm trong bản sao lưu. Giữ một bản khóa ở nơi khác: thiếu khóa thì không khôi phục được. Tệp
mới trong SeaweedFS cũng được mã hóa lúc lưu, nhưng khóa của chúng nằm cùng volume, nên chỉ chống người có riêng tệp
volume; tệp ghi trước khi bật vẫn là bản rõ. Đã kiểm ngày 2026-11-30 trên bản cài trắng: sao lưu rồi khôi phục tải
về đúng tệp, thiếu hay sai khóa thì dừng trước khi ghi đè ([ADR 0083](docs/adr/0083-https-proxy-and-encryption-at-rest.md)).

Trong lúc sao lưu, các dịch vụ ghi dữ liệu dừng, kể cả cổng: người dùng và thiết bị không gọi được lõi cho tới khi sao
lưu xong. Nhờ vậy CSDL, CSDL của Scorpio và kho tệp trong bản sao lưu cùng một thời điểm. Diễn tập khôi phục trên máy
trắng và kết quả đo: [docs/restore-drill.md](docs/restore-drill.md).

Bản phát hành là một tag `vX.Y.Z`. Máy chủ demo có thể chạy image CI đã dựng cho tag đó và tự kéo bản mới về (đã viết,
chưa cài trên máy chủ nào): cài đặt, ghim bản, quay về và khôi phục ở [deploy/README.md](deploy/README.md), kể cả cách
chạy sau HTTPS bằng Caddy.

Tài khoản demo: `user.a`, `manager.a`, `admin.a` (tenant `xa-a`), tương tự `.b` cho `xa-b` và `.c` cho `xa-c`, ba xã
của "Tỉnh Thanh Lam", tỉnh hư cấu; ở tenant cha `tinh-mau` có `leader.tinh` (đọc tổng hợp của ba xã), `admin.tinh` (quản
trị tỉnh, sửa bảng phân cấp thẩm quyền của các xã) và `manager.tinh` (người duyệt của tỉnh, làm các bước thuộc thẩm
quyền của tỉnh trong hồ sơ của xã); tenant `tinh-khac` ("Tỉnh Bạch Vân", không có xã) có `manager.k` và `user.k`; mật
khẩu là `DEMO_USER_PASSWORD` trong `.env`. `admin.*` có vai trò `tenant_admin` (quản trị xã); `admin2.a` cũng là
quản trị xã Thanh Đông nhưng có thêm `otp_required`, nhận được bước mà workflow-api gán cho `tenant_admin` theo bảng
phân cấp. Người duyệt (`manager.*`), `admin2.a` và mọi tài khoản của `tinh-khac` (tenant có chính sách bắt buộc OTP, nên
cả `user.k`) nhập thêm mã OTP: `make otp` in mã hiện tại và khóa để nhập vào ứng dụng OTP trên điện thoại
([ADR 0011](docs/adr/0011-approver-mfa.md), [ADR 0040](docs/adr/0040-tenant-login-policy.md)). Thiết bị demo nằm
trong `devices/simulator/devices.yaml`, mật khẩu MQTT `DEMO_DEVICE_PASSWORD`; `make simulate` gửi số đo giả cho chúng.
Thiết bị khác cấp tài khoản bằng `make device-add TENANT=<tenant> DEVICE=<thiết bị>`. Mọi lệnh khác: `make help`.

Quản trị org của bản cài chính quyền là `admin.tinh` (tenant gốc `tinh-mau`): chỉ tài khoản này thấy trang "Ứng dụng"
và nút "Chỉnh sửa". `admin.a`, `admin.b`, `admin.c` quản trị một xã, không phải org. Tỉnh không đọc bảng cơ sở của
xã, nên danh mục cơ sở của `admin.tinh` trống; phần chỉnh của tỉnh xem bằng tài khoản xã, ví dụ `user.a`.

Mô hình ngôn ngữ của trợ lý hỏi văn bản chạy tại chỗ bằng Ollama, tách khỏi lõi trong profile `ai`: `make ai-up` chạy
Ollama, tải mô hình đã ghim (lần đầu cần mạng) và dừng nếu trọng số khác digest đã ghim
([ADR 0021](docs/adr/0021-document-assistant.md)). Trợ lý chạy cùng lõi; chưa bật profile thì câu hỏi cần mô hình
nhận 503 kèm cách bật. Muốn gọi một API tương thích OpenAI thay cho Ollama, khai
`ASSISTANT_LLM_PROVIDER=openai-compatible` cùng `ASSISTANT_LLM_BASE_URL`, `ASSISTANT_LLM_MODEL`, `ASSISTANT_LLM_API_KEY`
trong `.env` rồi chạy `make up`; câu hỏi và các câu đã tìm khi đó rời máy chủ ([ADR 0021](docs/adr/0021-document-assistant.md)). Tìm đoạn theo
nghĩa cùng từ khóa bật bằng `ASSISTANT_RETRIEVAL=hybrid` trong `.env` rồi `make up`; véc-tơ của đoạn tính bằng
`bge-m3` trên Ollama khi nạp văn bản hay bằng `make assistant-embed`, thiếu mô hình thì trợ lý tìm theo từ khóa
([ADR 0080](docs/adr/0080-semantic-retrieval-pgvector.md)).

Nhận dạng chữ (OCR) của ảnh và PDF scan tải lên cũng tách khỏi lõi, trong profile `ocr`: `make ocr-up` dựng dịch vụ
chạy Tesseract với dữ liệu tiếng Việt ngay trong máy chủ; tệp đã tải lên trước đó cũng được nhận dạng. Chưa bật thì
tải lên vẫn chạy như cũ, chỉ không có chữ ([ADR 0092](docs/adr/0092-ocr-for-scanned-uploads.md)).

Giám sát cũng tách khỏi lõi, trong profile `observability`: `make obs-up` chạy Prometheus, Loki, Alloy và Grafana ở
`http://127.0.0.1:3000` (tài khoản `admin`, mật khẩu `GRAFANA_ADMIN_PASSWORD` trong `.env`), `make obs-check` kiểm
chúng, `make obs-down` dừng mà giữ số liệu và log ([ADR 0037](docs/adr/0037-observability-profile.md)). RAM mà
profile này cần chưa được đo. Truy vết phân tán mặc định tắt: đặt `MORTISE_TRACING=on` trong `.env`, chạy `make up` và
`make obs-up`, rồi xem vết trong Grafana, mục Explore, nguồn Jaeger ([ADR 0038](docs/adr/0038-distributed-tracing.md)).

### Mẫu cài và hai bản cài trên một máy

`make install PRESET=<mẫu>` dựng một org bằng một lệnh: tạo `.env`, dựng lõi, seed, cài các gói, nạp dữ liệu demo và
đặt thương hiệu theo `presets/<mẫu>/preset.yaml` ([ADR 0058](docs/adr/0058-two-installs-and-install-presets.md)). Có
hai mẫu: `chinh-quyen` (Tỉnh Thanh Lam, gói `facilities-commune`, `supplies-commune`) và `dien-mat-troi` ("Công ty
Điện mặt trời Lục Nguyên", hư cấu: tenant `dmt` với `admin.dmt`, `manager.dmt`, `user.dmt`, gói `supplies-commune`,
`field-ops`; quản trị org là `admin.dmt`, `manager.dmt` nhập OTP như mọi người duyệt). Cả hai mẫu cài thêm ba gói văn
phòng `tasks`, `bulletin`, `drive` và gói Công văn `correspondence`; danh sách đủ ở `packages` của `preset.yaml`. Tài
khoản demo của lõi có ở mọi bản cài vì `make smoke` dùng chúng. CI chạy `make install PRESET=dien-mat-troi` trên máy trắng, xuất lại cấu hình và đòi
`git diff` rỗng; mẫu `chinh-quyen` và hai bản cài cạnh nhau được kiểm tay.

Bản cài trắng cho một org mới, không viết `preset.yaml`: `make install PRESET=blank` dựng tenant gốc `org` không tài
khoản, cài sáu gói của mẫu `dien-mat-troi` ở trạng thái tắt, rồi in địa chỉ `/setup` và một mã thiết lập dùng một lần
(hết hạn sau 24 giờ; cứ 10 lần nhập sai thì tạm khóa 1, 2, 4... phút, trần 30 phút; đổi bằng `SETUP_CODE_HOURS`,
`SETUP_CODE_ATTEMPTS`). Trên `/setup`, không
cần đăng nhập: nhập mã, đặt tên org, chọn gói để bật, tạo tài khoản quản trị org đầu tiên (mật khẩu tạm, đổi ở lần
đăng nhập đầu). Hoàn tất thì `/setup` khóa vĩnh viễn. Mã mất hay hết hạn: `make setup-code`. Bản cài trắng đặt
`MORTISE_DEMO_ACCOUNTS=off`: tài khoản demo của lõi bị khóa, không có client kiểm thử `mortise-test`, nên `make smoke`,
`make e2e` không chạy được trên đó (`make install PRESET=blank DEMO_ACCOUNTS=on` giữ chúng để kiểm thử). Bản cài thật
theo mẫu khác cũng đặt `MORTISE_DEMO_ACCOUNTS=off` trong `.env` rồi `make seed` ([ADR 0109](docs/adr/0109-first-run-setup.md)). Thương hiệu của bản cài trắng là bản trung tính trong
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
trường tùy chỉnh hay tài khoản ([ADR 0075](docs/adr/0075-preset-carries-org-ui-config.md)).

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

## Kiến trúc

```
Tầng 3  gói nghiệp vụ (cấu hình + mở rộng)    ── cài vào / gỡ ra
Tầng 2  thành phần dùng chung + giao diện      ── chỉ gọi lõi qua cổng
          │ HTTPS + access token
Tầng 1  APISIX (cổng duy nhất, kiểm JWT, giới hạn tần suất)
          ├─ Keycloak   định danh, SSO, vai trò, tenant
          ├─ Hasura CE  API GraphQL tự sinh, quyền theo dòng
          ├─ workflow-api → Flowable  quy trình BPMN theo tenant và vai trò
          ├─ files-api → SeaweedFS    tệp theo tenant, giới hạn cỡ, quét mã độc (ClamAV)
          ├─ context-api → Scorpio    dữ liệu thiết bị theo NGSI-LD, chỉ đọc, theo tenant
          ├─ lake-api → kho lạnh      bảng tổng hợp và dòng đã lưu trữ (Parquet, DuckDB), chỉ đọc, theo tenant
          │    ↑ iot-bridge ← Mosquitto (MQTT, mạng ot riêng) ← thiết bị
          │      └→ workflow-api khi số đo vượt ngưỡng (luật của gói)
          ├─ PostgreSQL dữ liệu có cấu trúc (+ pgvector)
          └─ SeaweedFS  dữ liệu phi cấu trúc (S3)
```

Lý do chọn từng thành phần và kiểm tra giấy phép: [ADR 0002](docs/adr/0002-core-components.md). Bố cục ba tầng
trong repo: [ADR 0003](docs/adr/0003-three-tier-layout.md) và [AGENTS.md](AGENTS.md#2-bố-cục). Vì sao Flowable
đứng sau một lớp kiểm soát quyền: [ADR 0004](docs/adr/0004-workflow-access-control.md).

### Thành phần đang chạy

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

Từng thành phần và công cụ phát triển làm gì, cấu hình ở đâu, xem thế nào: [docs/tools.md](docs/tools.md).

## Bố cục repo hiện tại

```
compose.yaml          các dịch vụ lõi và cách nối với nhau
Makefile              lối vào duy nhất: dựng, kiểm tra, sao lưu
contracts/            hợp đồng API giữa các tầng: claim token, app.yaml, khai báo bước, cấu hình thành phần, OpenAPI
core/                 Tầng 1: cấu hình lõi và dịch vụ tự viết của lõi
  apisix/ keycloak/ postgres/
  hasura/             bảng Hasura đăng ký và quyền theo vai trò (khai báo)
  postgres/migrations/  migration lược đồ của lõi (dbmate)
  workflow-api/       kiểm quyền trước Flowable (Python)
  files-api/          API tệp trước SeaweedFS (Python)
  context-api/        đọc dữ liệu thiết bị trước Scorpio (Python)
  iot-bridge/         nhận số đo qua MQTT, ghi vào Scorpio, mở hồ sơ khi vượt ngưỡng (Python)
  mosquitto/          cấu hình Mosquitto
  cold-archive/       xuất nhật ký, dữ liệu đã đóng, số đo cũ sang kho lạnh theo lịch, bảng tổng hợp, truy vấn bằng
                      DuckDB; lake-api đọc chúng qua cổng (Python)
  ollama/             mô hình Ollama tải về, ghim theo digest trọng số
  observability/      cấu hình giám sát: Prometheus, Loki, Alloy, blackbox, Jaeger, nguồn dữ liệu và dashboard Grafana
  workflow/fixtures/  quy trình mẫu chỉ dùng để kiểm thử lõi
platform/             Tầng 2
  web/                khung giao diện (React, Vite), phục vụ bằng nginx sau cổng
  services/assistant/ trợ lý: hỏi văn bản (tìm đoạn theo quyền người hỏi, sinh tại chỗ hay qua API, kiểm câu trích)
                      và hỏi dữ liệu (câu GraphQL chỉ đọc qua guard), soạn bản nháp gói (Python)
  services/ocr/       nhận dạng chữ ảnh và PDF scan đã tải lên bằng Tesseract tiếng Việt, profile `ocr` (Python)
  schema/migrations/  migration lược đồ `platform` (dbmate): khai báo bước, menu của gói, phần chỉnh, trường tùy chỉnh
apps/facilities-commune/  Tầng 3: gói cơ sở vật chất xã (app.yaml, migration, quyền Hasura, smoke của gói)
apps/supplies-commune/    Tầng 3: gói Kho dùng chung, chỉ gồm tệp khai báo (ADR 0022, ADR 0062)
apps/field-ops/           Tầng 3: gói vận hành hiện trường, chỉ gồm tệp khai báo (ADR 0067)
apps/tasks/ bulletin/ drive/  Tầng 3: ba gói văn phòng "Giao việc", "Bảng tin nội bộ", "Ổ đĩa đơn vị" (ADR 0074)
apps/equipment-register/  Tầng 3: gói mẫu sinh từ mô hình dữ liệu khai báo (ADR 0088)
apps/correspondence/      Tầng 3: gói Công văn (sổ văn bản đến, đi), chỉ gồm tệp khai báo (ADR 0106)
presets/<mẫu>/        mẫu cài: gói, thương hiệu, tenant và dữ liệu demo của một org (ADR 0058)
devices/simulator/    bộ giả lập và danh sách thiết bị demo (Python)
deploy/               máy chủ demo: script kéo tag phát hành mới, unit systemd, hướng dẫn
scripts/              tạo .env, seed, smoke, tạo migration, cài và gỡ gói, sao lưu, khôi phục, diễn tập khôi phục,
                      kiểm tự phục hồi, ghi chú phát hành, hook pre-push
docs/                 quyết định kiến trúc (adr/), trạng thái (status.md), kịch bản demo (demo.md), API của lõi
                      (api.md), công cụ (tools.md), diễn tập khôi phục, đo trợ lý, định hướng phát triển
                      (roadmap.md)
  guides/             hướng dẫn cho quản trị org và người dùng
  assets/screens/     ảnh chụp màn hình của hướng dẫn và kịch bản demo, chụp lại bằng `make docs-screens`
.github/              CI, phát hành theo tag, kiểm phụ thuộc hằng tuần, mẫu issue và pull request
```

## Giấy phép

Mã nguồn của dự án phát hành theo [Apache-2.0](LICENSE). Mỗi tệp chứa được chú thích ghi giấy phép ngay ở
đầu tệp (header SPDX); tệp JSON, ảnh, phông, `uv.lock` khai ở `REUSE.toml`. Kiểm tra bằng `make check-fast` (công cụ
[REUSE](https://reuse.software) và `scripts/check-inline-license.py`). Thành phần bên thứ ba dùng bản phát hành chính thức (image, gói, thư viện),
không sửa mã, và giữ giấy phép riêng (bảng trên và ADR 0002); `make check-fast` đối chiếu bảng với image trong `compose.yaml`.

## Đóng góp

Xem [CONTRIBUTING.md](CONTRIBUTING.md) và [quy tắc ứng xử](CODE_OF_CONDUCT.md); quy tắc làm việc ở
[AGENTS.md](AGENTS.md). Báo lỗi tại mục Issues, lỗ hổng bảo mật theo [SECURITY.md](SECURITY.md).
