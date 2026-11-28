<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Trạng thái từng năng lực

Bảng chỉ ghi điều đã chạy thật. Cột "Kiểm chứng" nêu lệnh hay bài kiểm tự động chứng minh dòng đó; dòng không có
kiểm tra tự động thì ghi rõ là kiểm tay. Lệnh `make smoke`, `make e2e` và smoke của từng gói chạy trong CI
(`.github/workflows/ci.yml`) trên mỗi commit vào `main`. Tên bài `*.spec.ts` nằm ở `platform/web/e2e/`, tên
`tests/*.sh` nằm ở `apps/<gói>/tests/`.

Mục "Bản chưa phát hành" ứng với mục `Unreleased` của [CHANGELOG](../CHANGELOG.md): đã ở `main`, chưa ở tag nào.

## Lõi (Tầng 1)

| Năng lực | Trạng thái | Kiểm chứng |
|---|---|---|
| Định danh, SSO (Keycloak, OIDC) | Đã chạy | `make smoke` |
| Cổng API duy nhất (APISIX), chặn yêu cầu không token hoặc token giả | Đã chạy | `make smoke` |
| Console quản trị không lộ qua cổng | Đã chạy | `make smoke` |
| API dữ liệu tự sinh (Hasura CE), cách ly dữ liệu theo tenant | Đã chạy | `make smoke` |
| Workflow BPMN (Flowable sau lớp workflow-api): cách ly tenant, phân quyền theo vai trò, quy tắc bốn mắt | Đã chạy | `make smoke`, `make test` |
| Bảng phân cấp thẩm quyền theo tenant: vai trò của một bước chọn lúc lập hồ sơ theo ngưỡng; quản trị tenant cha sửa bảng của tenant con; bước đọc bảng cần OTP ([ADR 0028](adr/0028-step-authority-table.md)) | Đã chạy | `make smoke` (quy trình mẫu `core-authority`), `make test`, `make check-fast` |
| Tệp qua cổng (`/v1/files`, SeaweedFS): tải lên, tải xuống theo tenant, giới hạn cỡ, quét mã độc trước khi lưu (ClamAV) | Đã chạy | `make smoke` (tệp thử EICAR), `make test` |
| OTP cho người có quyền duyệt; workflow-api từ chối duyệt khi token không có bước OTP | Đã chạy | `make smoke`, `make test`, `make e2e` |
| Chính sách đăng nhập theo tenant: bắt mọi tài khoản của một tenant nhập OTP (`make tenant-login`), tenant khác không đổi ([ADR 0040](adr/0040-tenant-login-policy.md)) | Đã chạy | `make smoke` (tenant thử `tinh-khac`) |
| Đăng nhập bằng Passkey theo tenant; người phải nhập OTP vẫn nhập OTP sau Passkey ([ADR 0042](adr/0042-passkey-login.md)) | Đã chạy | `make e2e` (`passkey.spec.ts`, bộ xác thực ảo), `make smoke` (cấu hình realm) |
| Phân quyền theo vai trò và đơn vị. Có: vai trò `user`, `manager`, `tenant_admin`, `rollup_reader` trong token; quyền Hasura theo dòng lọc theo tenant; cán bộ chỉ thấy và sửa cơ sở được phân công ([ADR 0015](adr/0015-assignment-as-data.md)); bảng phân cấp thẩm quyền cho bước duyệt; `roles` trên mục menu và khối. Chưa có: quản trị org tạo vai trò mới hay đổi quyền dữ liệu trên giao diện (vai trò gán trong Keycloak, quyền dữ liệu chỉ sửa trong tệp khai báo); quyền theo cột khác nhau giữa các vai trò do org tự đặt | Một phần | `make smoke`, smoke từng gói, `make check-fast` (mọi quyền phải lọc theo tenant) |
| Dữ liệu thiết bị: số đo qua MQTT trong mạng riêng (mỗi thiết bị một tài khoản), giữ theo NGSI-LD (Scorpio), đọc qua `/v1/context` theo tenant; bộ giả lập (`make simulate`); số đo vượt ngưỡng đủ lâu thì mở hồ sơ trên bảng việc của đúng đơn vị theo luật khai báo, không mở trùng | Đã chạy | `make smoke` (gồm bộ giả lập, luật mẫu), `make test` |
| Nhật ký thay đổi: ai sửa gì, lúc nào, trước và sau; chuỗi băm phát hiện sửa lén, đối chiếu băm trong bản sao lưu. Chưa có màn hình xem | Đã chạy | `make smoke`, `make audit-verify` |
| Kho lạnh cho nhật ký: xuất dòng cũ sang Parquet trên SeaweedFS có kiểm băm, xóa khỏi CSDL trong cùng giao dịch, truy vấn gộp bằng DuckDB. Chạy theo lịch là kế hoạch | Đã chạy, chạy tay | `make smoke`, `make archive`, `make cold-verify`, `make cold-query` |
| Niêm phong hồ sơ: quy trình khai niêm phong được băm khi kết thúc; `/instances/{id}`, `/cases/{id}` trả mã băm; `make seal-verify` báo hồ sơ bị sửa lén. Là băm, không phải chữ ký số; giao diện chưa hiện ([ADR 0053](adr/0053-case-seals-and-timer-deadlines.md)) | Đã chạy | `make smoke` (quy trình mẫu `core-sealed`), `make test` |
| Sao lưu và khôi phục toàn bộ lõi; diễn tập trên máy trắng có đo thời gian ([restore-drill.md](restore-drill.md)) | Đã chạy | CI: `make restore-drill` |
| Tự phục hồi: tiến trình chính thoát thì Docker dựng lại container (`restart: unless-stopped`); container unhealthy hay bị dừng tay thì không | Đã chạy | CI: `make heal-check SERVICE=workflow-api` |
| Giám sát cho người vận hành (profile `observability`, [ADR 0037](adr/0037-observability-profile.md)): Grafana chỉ ở 127.0.0.1, dashboard yêu cầu, lỗi 5xx, độ trễ p95 theo route, sức khỏe dịch vụ, log | Đã chạy | CI: `make obs-up`, `make obs-check` |
| Truy vết phân tán, mặc định tắt (`MORTISE_TRACING=on`, [ADR 0038](adr/0038-distributed-tracing.md)): chặng cổng → dịch vụ tự viết → Flowable, Scorpio, CSDL trong Grafana; không lưu chuỗi truy vấn, header | Đã chạy | CI: `make obs-check` khi bật truy vết |

## Vận hành, phát hành, chuỗi cung ứng

| Năng lực | Trạng thái | Kiểm chứng |
|---|---|---|
| Giấy phép từng tệp, kiểm tra shell và YAML | Đã chạy | `make check-fast`, CI |
| Kiểm phụ thuộc: image, thư viện, mô hình ghim đúng phiên bản; giấy phép theo danh sách cho phép và bảng [Thành phần đang chạy](../README.md#thành-phần-đang-chạy); báo bản mới, không tự nâng cấp ([ADR 0039](adr/0039-dependency-check-script.md)) | Đã chạy ở máy; báo cáo hằng tuần vào issue theo dõi đã cấu hình, chưa chạy | `make check-fast` (ghim, giấy phép), `make deps-check` (thêm bản mới) |
| Phát hành theo tag: CI kiểm, dựng image lên GitHub Container Registry, kéo lại không đăng nhập để smoke, tạo GitHub Release từ mục CHANGELOG kèm gói mã nguồn tar.gz và `SHA256SUMS` ([ADR 0036](adr/0036-pull-based-gitops-with-compose.md)) | Đã chạy: [`v1.0.0`](https://github.com/clauki-org/mortise-dx/releases/tag/v1.0.0) (trước đó `v0.1.0`) | `.github/workflows/release.yml` trên tag `v1.0.0`: CI, e2e, diễn tập khôi phục, kéo image về máy trắng, `make smoke`, `make heal-check` |
| Máy chủ demo tự kéo tag phát hành mới về (systemd timer), dựng, smoke, lỗi thì quay về tag trước ([deploy/README.md](../deploy/README.md)) | Chưa cài trên máy chủ | `deploy/pull-deploy.sh` đã thử trên bản sao với tag giả |
| Mẫu cài và hai bản cài trên một máy: `make install PRESET=chinh-quyen` hay `PRESET=dien-mat-troi` dựng một org (gói, thương hiệu, tenant, dữ liệu demo); hai bản chạy cạnh nhau với tên dự án, cổng, tên máy riêng ([ADR 0058](adr/0058-two-installs-and-install-presets.md)) | Đã chạy, kiểm tay | Chưa có workflow CI gọi `make install`; `make check-fast` kiểm tệp `preset.yaml` theo `contracts/preset.schema.json` |
| Thương hiệu theo bản cài: tên, màu chính, màu phụ, bo góc, nền trang trong `branding.json`; tệp khai bộ màu dưới tương phản AA bị bỏ toàn bộ, giao diện về thương hiệu mặc định ([ADR 0043](adr/0043-design-tokens-and-install-branding.md), [ADR 0063](adr/0063-install-theme-tokens.md)). Mỗi preset khai logo (thanh trên, biểu tượng tab) và tên org hiện trên trang đăng nhập; bản cài công ty ẩn nhóm "Mẫu thử" | Đã chạy | `make web-check` |

## Thành phần dùng chung (Tầng 2)

| Năng lực | Trạng thái | Kiểm chứng |
|---|---|---|
| Khung giao diện: đăng nhập Authorization Code + PKCE, gọi API bằng token, header bảo mật | Đã chạy | `make smoke` (cổng, CSP, PKCE), `make web-check`, `make e2e` |
| Trang chủ: một ô lối tắt cho mỗi gói và việc đang chờ ([ADR 0051](adr/0051-home-page.md)) | Đã chạy | `make web-check`, `make e2e` (`apps-page.spec.ts` đọc trang chủ) |
| Bảng việc ("Việc của tôi"): việc đang chờ theo hạn; màn hình xử lý với biểu mẫu và nút theo khai báo của bước | Đã chạy | `make e2e` (`tasks.spec.ts`: duyệt, bốn mắt, cách ly đơn vị), `make web-check` |
| Thông báo trong ứng dụng: chuông báo việc mới cho người giữ vai trò của bước, việc sắp quá hạn, hồ sơ của người lập sang bước mới hay kết thúc; nhận qua GraphQL subscription, không tải lại trang. Email, đẩy lên điện thoại là kế hoạch ([ADR 0073](adr/0073-in-app-notifications.md)). Bản chưa phát hành | Đã chạy | `make smoke` (người duyệt nhận đúng một dòng, người khác cùng xã và xã Thanh Tây không đọc được), `make e2e` (`notifications.spec.ts`: chuông lên số không tải lại trang, bấm mở đúng việc; websocket không token bị từ chối), `make test`, `make web-check` |
| Trang "Ứng dụng": quản trị org bật, tắt từng gói cho cả org; tắt thì menu, trang chủ, khối của gói ẩn ở mọi đơn vị, dữ liệu giữ nguyên; gói đang được gói khác cần thì không tắt được ([ADR 0065](adr/0065-package-on-off.md)) | Đã chạy | `make e2e` (`apps-page.spec.ts`), `make smoke` (`scripts/app-states-smoke.sh`) |
| Chế độ "Chỉnh sửa" và lớp ghi đè: quản trị org đổi nhãn, ẩn hiện, thứ tự, kiểu trình bày, thêm gỡ khối gói đã khai, ngưỡng thẻ số; hoàn tác trước khi lưu; "Về mặc định" xóa phần chỉnh; cài lại gói vẫn giữ. Bản nháp không xem trước, lưu xong trang mới đổi; thương hiệu không sửa ở đây ([ADR 0060](adr/0060-config-overrides.md), [ADR 0070](adr/0070-in-page-edit-mode.md)) | Đã chạy | `make e2e` (`edit-mode.spec.ts`: quản trị tỉnh đổi khối sang Kanban, đổi nhãn cột, cán bộ xã Thanh Đông thấy, "Về mặc định" trả lại), `make overrides-check` (CI), `make smoke` (`scripts/config-overrides-smoke.sh`) |
| Trường tùy chỉnh: quản trị org thêm, sửa, xóa trường chữ, số, ngày, lựa chọn cho bảng mà gói mở cho trường tùy chỉnh; danh mục, chi tiết, biểu mẫu sửa và tệp xuất đọc, ghi giá trị; CSDL từ chối giá trị sai kiểu. Chưa tìm, lọc, sắp xếp theo trường tùy chỉnh; Kanban, Lịch, nạp từ tệp chưa có chúng ([ADR 0059](adr/0059-custom-fields.md)) | Đã chạy | `make e2e` (`custom-fields.spec.ts`), smoke gói (`tests/custom-fields.sh`) |
| Trang gồm khối: gói khai trang và khối trong `app.yaml`, mỗi thành phần có kiểu trình bày; khối trong chi tiết một dòng chỉ hiện dữ liệu của dòng đó. Khối xếp một cột ([ADR 0061](adr/0061-block-composition.md), [ADR 0068](adr/0068-blocks-in-record-detail.md)) | Đã chạy | `make check-fast` (cấu hình trang, khối), `make web-check` (`blocks.test.tsx`), `make e2e` (`record-blocks.spec.ts`) |
| Danh mục: danh sách, tìm, lọc, chi tiết cha–con theo cấu hình của gói, không mã giao diện riêng của gói; kiểu Bảng, Thẻ | Đã chạy | `make e2e` (`catalog.spec.ts`, `package-menu.spec.ts`), `make web-check` |
| Danh mục: Kanban (cột theo trường trạng thái, kéo thả hay nút "Chuyển sang", có so phiên bản) và Lịch (tháng, tuần theo trường ngày) ([ADR 0066](adr/0066-catalog-kanban-and-calendar.md)) | Đã chạy | `make e2e` (`catalog-views.spec.ts`: chuyển thẻ bằng bàn phím và kéo thả, lần chuyển trùng bị báo) |
| Danh mục: sửa dòng và thêm dòng con ngay trên màn hình; hai người sửa cùng lúc thì người lưu sau được báo ([ADR 0054](adr/0054-edit-and-add-child-from-catalog.md)) | Đã chạy | `make e2e` (`catalog-edit.spec.ts`) |
| Danh mục: nạp dòng con từ tệp Excel hay CSV, tải tệp mẫu, xem trước lỗi theo dòng và cột, nạp cả tệp hoặc không dòng nào ([ADR 0064](adr/0064-import-child-rows-from-file.md)) | Đã chạy | `make e2e` (`catalog-import.spec.ts`), `make web-check` |
| Xuất danh sách ra CSV, Excel (.xlsx), PDF: mọi dòng khớp tìm, lọc, bằng quyền người xuất, đầu tệp ghi nguồn, đơn vị, thời điểm, người xuất ([ADR 0052](adr/0052-catalog-export.md)). Mở tệp bằng Excel, LibreOffice chưa kiểm | Đã chạy | `make e2e` (`catalog.spec.ts`) |
| Giấy tờ đính kèm trên chi tiết của danh mục: tải xuống, đính kèm qua `/v1/files`, tệp nhiễm mã độc bị từ chối bằng lời tiếng Việt ([ADR 0041](adr/0041-documents-on-catalog-records.md)) | Đã chạy | `make e2e` (`documents.spec.ts`), smoke gói (`tests/documents.sh`) |
| Biểu mẫu: trường theo cấu hình của gói, khởi tạo quy trình (Idempotency-Key) hay thêm một dòng vào bảng của gói; `make check-fast` kiểm biểu mẫu với quy trình và quyền Hasura | Đã chạy | `make check-fast`, `make e2e` (`form.spec.ts`) |
| Theo dõi hồ sơ cho người lập: bước đang chờ, các bước đã qua và kết quả; không thấy ý kiến hay danh tính người xử lý ([ADR 0032](adr/0032-case-tracking-for-initiators.md)) | Đã chạy | `make smoke`, `make e2e` (`cases.spec.ts`) |
| Bảng điều hành: thẻ số và biểu đồ theo cấu hình của gói, số là cột do gói tính sẵn, "Xem cách tính" kèm câu truy vấn, bảng số liệu; số hồ sơ từ workflow-api, số đo thiết bị từ context-api ([ADR 0033](adr/0033-dashboard-component.md), [ADR 0035](adr/0035-case-counts-and-device-readings-on-dashboards.md)) | Đã chạy | `make check-fast`, `make web-check`, `make e2e` (`dashboard.spec.ts`) |
| Bấm số trên bảng điều hành thì mở danh mục với đúng các dòng tạo nên số đó, bằng cùng vai trò với khối; gói khai chỉ số chất lượng dữ liệu ([ADR 0072](adr/0072-drill-down-and-data-quality.md)). Bản chưa phát hành | Đã chạy | `make check-fast`, smoke gói (`tests/data-quality.sh`), `make e2e` (`drilldown.spec.ts`) |
| Bản đồ: lớp điểm theo cấu hình của gói, tô theo giá trị, chú giải, danh sách điểm; lớp khai vai trò chỉ truy vấn khi token có vai trò đó. Nền OpenStreetMap tự lưu trữ sau `make basemap`, ghi nguồn ODbL; chưa có tệp nền thì nền trơn ([ADR 0024](adr/0024-map-component.md), [ADR 0056](adr/0056-self-hosted-osm-basemap.md)) | Đã chạy; nền OSM kiểm tay | `make web-check`, `make e2e` (`map.spec.ts`); `make basemap` chưa chạy trong CI |
| Trợ lý hỏi văn bản: tìm đoạn theo quyền người hỏi (xếp theo từ khóa), mô hình tại chỗ (Ollama, profile `ai`) trả lời bằng câu trích nguyên văn, câu trích được kiểm trước khi trả; không đủ căn cứ thì từ chối kèm lý do ([ADR 0021](adr/0021-document-assistant.md)) | Đã chạy; trả lời bằng mô hình kiểm tay (lượt đo 2026-11-28) | `make smoke` (khi chưa bật mô hình: 503 kèm cách bật), `make e2e` (`assistant.spec.ts`: câu ngoài văn bản bị từ chối ở bước tìm); CI không có mô hình |
| Đo trợ lý hỏi văn bản: `make assistant-eval` chấm trích đúng, từ chối đúng, độ trễ trên bộ câu có đáp án của gói; lượt đo ngày 2026-11-28 ở [assistant-eval.md](assistant-eval.md) | Đã chạy, chạy tay | `make check-fast` (bộ câu hợp lệ); lượt đo: [2026-11-28](assistant-eval/2026-11-28-qwen3.5-4b.md) |
| Trợ lý hỏi dữ liệu, câu mẫu: câu GraphQL chỉ đọc qua guard (một thao tác query, chỉ bảng, cột gói khai, có limit, không introspection), chạy bằng token người hỏi; kết quả là bảng kèm câu truy vấn đã chạy; mỗi câu một dòng nhật ký ([ADR 0027](adr/0027-data-assistant-guarded-graphql.md)) | Đã chạy | `make test` (ca của guard), `make check-fast`, `make smoke`, `make e2e` (`assistant-data.spec.ts`), smoke gói xã |
| Trợ lý hỏi dữ liệu, câu gõ tự do: mô hình viết câu GraphQL từ mô tả bảng, cột, qua cùng guard, bị từ chối thì viết lại một lần ([ADR 0034](adr/0034-model-written-guarded-graphql.md)). Độ đúng chưa đo | Một phần | `make smoke` (khi bật mô hình: kết quả hay lời từ chối; khi chưa bật: 503); CI chỉ chạy nhánh chưa bật mô hình |

## Gói nghiệp vụ (Tầng 3)

| Năng lực | Trạng thái | Kiểm chứng |
|---|---|---|
| Cài, gỡ gói: `make app-install`, `make app-uninstall`; gỡ một gói thì lõi và gói khác vẫn chạy; trình cài dùng chung bộ kiểm với `make check-fast` | Đã chạy | CI: cài ba gói → smoke từng gói → `make e2e` → gỡ lần lượt, `make smoke` sau mỗi lần gỡ |
| Gói `apps/facilities-commune` (cơ sở vật chất xã): cơ sở, tòa, phòng theo tenant; cán bộ chỉ thấy và sửa cơ sở được phân công; dữ liệu demo ba xã của "Tỉnh Thanh Lam" (hư cấu) | Đã chạy | Smoke gói, `make seed-demo` |
| Gói xã: diện tích được phép và phần vượt tiêu chuẩn, định mức của từng xã theo NĐ 155/2025 sửa bởi NĐ 369/2026, mức m² có trích dẫn | Đã chạy | Smoke gói kiểm kết quả ba xã |
| Gói xã: tỉnh xem tổng hợp diện tích của các xã (tenant cha, vai trò `rollup_reader`) và trụ sở đang dùng trên bản đồ; không đọc được bảng cơ sở, tòa, phòng của xã | Đã chạy | Smoke gói, `make e2e` (`map.spec.ts`, `dashboard.spec.ts`) |
| Gói xã: quy trình rà soát hồ sơ: lập từ chi tiết cơ sở, bốn mắt, phần vượt trên ngưỡng thì công khai có hẹn giờ rồi trình người có thẩm quyền theo bảng phân cấp; tỉnh làm bước được phân cấp; ngưỡng, thời hạn là settings của gói | Đã chạy | Smoke gói (thời hạn công khai 20 giây), `make e2e` (`record.spec.ts`, `keyboard.spec.ts`) |
| Gói xã: tin công khai của hồ sơ rà soát; xã cùng tỉnh đăng ký nhận phần diện tích vượt trong hạn (sau hạn CSDL từ chối); bước trình chọn đơn vị nhận từ danh sách xếp theo thứ tự ưu tiên ([ADR 0069](adr/0069-public-notices-and-receive-requests.md)) | Đã chạy | Smoke gói (`tests/notices.sh`), `make e2e` (`notices.spec.ts`) |
| Gói xã: độ ẩm kho lưu trữ vượt ngưỡng minh họa liên tục 5 phút thì người duyệt của xã có việc "Kiểm tra kho lưu trữ" | Đã chạy | Smoke gói (gửi số đo qua MQTT, không mở trùng) |
| Gói xã: bảng điều hành của xã (diện tích, phần vượt, cơ sở theo trạng thái, số hồ sơ rà soát, việc đang chờ, độ ẩm thiết bị), khối "Dữ liệu cơ sở còn thiếu"; tỉnh thấy số của từng xã con | Đã chạy | Smoke gói, `make e2e` (`dashboard.spec.ts`, `drilldown.spec.ts`) |
| Gói `apps/supplies-commune` (Kho dùng chung, chỉ gồm tệp khai báo): kho, mặt hàng, phiếu nhập, phiếu xuất, tồn kho tính trong CSDL, CSDL chặn xuất quá tồn; cán bộ và người duyệt chỉ đọc, quản trị đơn vị ghi; đề nghị cấp vật tư tới người duyệt, bốn mắt; cùng gói cài cho bản cài chính quyền và bản cài doanh nghiệp ([ADR 0062](adr/0062-shared-warehouse-package.md)) | Đã chạy | `make check-fast` (gói không có tệp mã), smoke gói, `make e2e` (`form.spec.ts`) |
| Gói `apps/field-ops` (vận hành hiện trường, chỉ gồm tệp khai báo): khách hàng, điểm lắp đặt trên bản đồ, thiết bị, phiếu công việc có ảnh, nghiệm thu bốn mắt, sản lượng thấp đủ lâu mở hồ sơ sửa chữa, bảng điều hành ([ADR 0067](adr/0067-field-operations-package.md)) | Đã chạy | `make check-fast`, smoke gói (gồm luật sản lượng thấp), `make e2e` (`field-ops.spec.ts`, cỡ màn hình điện thoại) |
| Gói `apps/tasks` "Giao việc" (chỉ gồm tệp khai báo, dùng cho mọi org): Kanban theo trạng thái, kéo thẻ là nhận việc, người khác không sửa được việc đã có người nhận, chỉ lãnh đạo đặt "Xong", số việc quá hạn do CSDL tính và bấm vào ra đúng các việc ([ADR 0074](adr/0074-general-office-packages.md)) | Đã chạy, bản chưa phát hành | smoke gói, `make e2e` (`tasks-app.spec.ts`), CI cài và gỡ |
| Gói `apps/bulletin` "Bảng tin nội bộ": thông báo, lịch công tác, sổ tay; tin phải đọc thì mỗi người xác nhận đúng một lần, CSDL chặn xác nhận hai lần hay xác nhận tin không cần đọc; "Tin cần đọc" của riêng từng người. Chưa có "ai chưa đọc" (chưa có danh bạ người dùng) ([ADR 0074](adr/0074-general-office-packages.md)) | Đã chạy, bản chưa phát hành | smoke gói, `make e2e` (`bulletin.spec.ts`), CI cài và gỡ |
| Gói `apps/drive` "Ổ đĩa đơn vị": thư mục dùng chung, mở, riêng; mỗi số văn bản một bản hiệu lực, bản cũ không xóa được; tệp qua quét mã độc. Ai cùng đơn vị biết mã tệp vẫn tải được (ADR 0041) ([ADR 0074](adr/0074-general-office-packages.md)) | Đã chạy, bản chưa phát hành | smoke gói (gồm EICAR), `make e2e` (`drive.spec.ts`), CI cài và gỡ |
