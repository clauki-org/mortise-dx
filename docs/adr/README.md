<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Bản ghi quyết định kiến trúc

Mỗi quyết định quan trọng là một tệp đánh số ở đây, theo định dạng của Michael Nygard trong
[Documenting Architecture Decisions](https://cognitect.com/blog/2011/11/15/documenting-architecture-decisions):
Trạng thái, Bối cảnh, Quyết định, Hệ quả. Chúng giải thích vì sao dự án như hiện nay, để không ai phải đoán lại.

## Quy tắc

- Mỗi tệp một quyết định, tên `NNNN-short-title.md`, đánh số theo thứ tự. Sao chép từ [template.md](template.md).
- Quyết định thay đổi kiến trúc, phạm vi, thành phần hay quy ước có bản ghi trong cùng pull request.
- Bản ghi đã chấp nhận không sửa, trừ lỗi chính tả hoặc thêm liên kết. Quyết định thay đổi là một bản ghi mới thay
  thế bản cũ; trạng thái bản cũ đổi thành `Bị thay thế bởi NNNN`.
- Bản ghi mới chỉ sửa hay thêm vào một phần của bản cũ thì bản cũ thêm dòng `- Sửa đổi bởi:` hay `- Bổ sung bởi:` kèm
  liên kết dưới dòng Ngày và giữ trạng thái; bản mới có thể ghi dòng ngược lại `- Sửa đổi:` hay `- Bổ sung:`.
- Bản ghi ở trạng thái `Đề xuất` chuyển sang `Chấp nhận` khi mã của quyết định đã vào main.
- Câu hỏi còn mở là issue gắn nhãn `needs-decision`. Khi chốt, kết quả thành một bản ghi ở đây và issue trỏ tới nó.

## Danh sách

| Số | Quyết định | Trạng thái |
|---|---|---|
| [0001](0001-project-conventions.md) | Tiếng Việt, Apache-2.0 và quy ước làm việc | Chấp nhận |
| [0002](0002-core-components.md) | Chọn thành phần lõi và kiểm tra giấy phép | Chấp nhận |
| [0003](0003-three-tier-layout.md) | Bố cục ba tầng: thành phần dùng chung và gói nghiệp vụ khai báo | Chấp nhận |
| [0004](0004-workflow-access-control.md) | Workflow: Flowable REST đứng sau lớp kiểm soát quyền workflow-api | Chấp nhận |
| [0005](0005-schema-migrations.md) | Thay đổi lược đồ CSDL bằng migration dbmate, mỗi gói một lịch sử riêng | Chấp nhận |
| [0006](0006-frontend-stack.md) | Giao diện Tầng 2: React, Mantine và component đọc cấu hình gói | Chấp nhận |
| [0007](0007-login-page-exception.md) | Trang đăng nhập là bề mặt giao diện duy nhất của lõi | Chấp nhận |
| [0008](0008-shared-api-contracts.md) | Hợp đồng API giữa các tầng nằm trong contracts/, CI kiểm cả ví dụ đúng và ví dụ sai | Chấp nhận |
| [0009](0009-tamper-evident-audit-log.md) | Nhật ký thay đổi ghi bằng trigger, chuỗi băm để phát hiện sửa, đối chiếu băm cuối trong bản sao lưu | Chấp nhận |
| [0010](0010-upload-malware-scan.md) | Quét mã độc tệp tải lên bằng ClamAV, trước khi lưu, từ chối khi chưa quét được | Chấp nhận |
| [0011](0011-approver-mfa.md) | Người duyệt đăng nhập hai bước bằng OTP; workflow-api kiểm lại bằng claim `amr` | Chấp nhận |
| [0012](0012-device-context-ngsi-ld.md) | Dữ liệu thiết bị: nhận qua MQTT, giữ theo NGSI-LD trong Scorpio, đọc qua context-api | Chấp nhận |
| [0013](0013-component-config-contracts.md) | Thành phần Tầng 2 chỉ biết cấu hình của nó; schema cấu hình và bản mô tả nằm trong contracts/ | Chấp nhận |
| [0014](0014-cold-audit-archive.md) | Kho lạnh cho nhật ký thay đổi: Parquet trên SeaweedFS, truy vấn bằng DuckDB, chuỗi băm nối qua đoạn | Chấp nhận |
| [0015](0015-assignment-as-data.md) | Luật quyền là khai báo, phân công là dữ liệu | Chấp nhận |
| [0016](0016-parent-tenant-rollup.md) | Tenant cha đọc tổng hợp của tenant con qua view và vai trò rollup_reader | Chấp nhận |
| [0017](0017-service-account-for-tenant.md) | Tài khoản dịch vụ mở quy trình thay cho một tenant | Chấp nhận |
| [0018](0018-threshold-rules-in-bridge.md) | Luật ngưỡng xét trong iot-bridge, mở hồ sơ qua workflow-api | Chấp nhận |
| [0019](0019-workflow-settings-at-deploy.md) | Ngưỡng và thời hạn của quy trình gói là settings, thay vào BPMN lúc deploy | Chấp nhận |
| [0020](0020-facility-locations.md) | Tọa độ cơ sở là hai cột số; tenant cha thấy vị trí trụ sở đang dùng của tenant con qua view | Chấp nhận |
| [0021](0021-document-assistant.md) | Trợ lý hỏi văn bản: mô hình tại chỗ, tìm bằng token người hỏi, câu trích do hệ thống chép | Chấp nhận |
| [0022](0022-declarative-packages.md) | Gói chỉ gồm tệp khai báo: danh sách tệp được phép, dữ liệu demo nạp bằng bộ nạp chung | Chấp nhận |
| [0023](0023-package-pages-in-the-web-shell.md) | Trang của gói trong khung giao diện: đường dẫn, bảng tra thành phần, menu theo vai trò | Chấp nhận |
| [0024](0024-map-component.md) | Thành phần bản đồ: nền trơn, điểm là nút HTML, vai trò Hasura khai theo lớp | Chấp nhận |
| [0025](0025-decision-variables.md) | Người lập không đặt sẵn được biến quyết định: workflow-api đọc tên từ BPMN đã deploy | Chấp nhận |
| [0026](0026-start-process-from-catalog-row.md) | Nút của danh mục khởi tạo quy trình của gói, biến lấy từ dòng đang xem | Chấp nhận |
| [0027](0027-data-assistant-guarded-graphql.md) | Trợ lý hỏi dữ liệu: câu GraphQL chỉ đọc qua guard, chạy bằng token người hỏi | Chấp nhận |
| [0028](0028-step-authority-table.md) | Vai trò của một bước lấy từ bảng phân cấp theo tenant, workflow-api đọc lúc khởi tạo | Chấp nhận |
| [0029](0029-parent-completes-delegated-step.md) | Tenant cha hoàn thành bước thuộc thẩm quyền của mình trong hồ sơ tenant con; mọi bước khác vẫn 404 | Chấp nhận |
| [0030](0030-form-component.md) | Thành phần biểu mẫu: cấu hình riêng dịch sang rjsf, hai đích gửi, kiểm theo gói lúc check-fast | Chấp nhận |
| [0031](0031-step-fields.md) | Trường của một bước chỉ do người làm bước đó ghi: userTask khai trường bằng `flowable:formProperty` | Chấp nhận |
| [0032](0032-case-tracking-for-initiators.md) | Người lập theo dõi hồ sơ của mình: route riêng chỉ trả hồ sơ do người gọi lập, không trả trường của bước | Chấp nhận |
| [0033](0033-dashboard-component.md) | Thành phần bảng điều hành: số do gói tính sẵn, mỗi số kèm cách tính và câu truy vấn | Chấp nhận |
| [0034](0034-model-written-guarded-graphql.md) | Câu hỏi dữ liệu gõ tự do: mô hình viết một câu GraphQL, guard kiểm, sửa tối đa một lần | Chấp nhận |
| [0035](0035-case-counts-and-device-readings-on-dashboards.md) | Số hồ sơ và số đo thiết bị trên bảng điều hành: workflow-api đếm, chỉ người làm được một bước xem được | Chấp nhận |
| [0036](0036-pull-based-gitops-with-compose.md) | Phát hành theo tag, máy chủ tự kéo bản mới về chạy bằng Docker Compose, smoke lỗi thì quay về tag trước | Chấp nhận |
| [0037](0037-observability-profile.md) | Giám sát trong profile `observability`: Prometheus, Loki, Grafana chỉ ở 127.0.0.1, log container đọc qua proxy chỉ đọc | Chấp nhận |
| [0038](0038-distributed-tracing.md) | Truy vết phân tán bằng OpenTelemetry, lưu trong Jaeger của profile `observability`, mặc định tắt | Chấp nhận |
| [0039](0039-dependency-check-script.md) | Kiểm ghim phiên bản, giấy phép và bản mới của phụ thuộc bằng script trong repo | Chấp nhận |
| [0040](0040-tenant-login-policy.md) | Chính sách đăng nhập theo tenant: gán vai trò `otp_required` cho group của tenant, không đổi luồng | Chấp nhận |
| [0041](0041-documents-on-catalog-records.md) | Tài liệu đính kèm: phần của màn hình chi tiết danh mục, bảng nối của gói, tải tệp qua API tệp của lõi | Chấp nhận |
| [0042](0042-passkey-login.md) | Đăng nhập bằng Passkey theo tenant: bước WebAuthn riêng ghi amr `hwk`, chặn bằng vai trò `passkey_allowed` | Chấp nhận |
| [0043](0043-design-tokens-and-install-branding.md) | Bộ quy ước giao diện đạt tương phản AA và thương hiệu theo bản cài trong `/branding.json` | Chấp nhận |
| [0044](0044-menu-groups-and-icons.md) | Menu chia nhóm theo gói, biểu tượng theo ý nghĩa, tên gói lưu cùng mục menu | Chấp nhận |
| [0045](0045-readable-dashboard.md) | Bảng điều hành dễ đọc: số chính nổi bật, cách tính và nguồn thu gọn, biểu đồ có nhãn số | Chấp nhận |
| [0046](0046-shared-ui-states.md) | Trạng thái đang tải, rỗng, lỗi dùng chung; lỗi đổi sang lời tiếng Việt theo mã | Chấp nhận |
| [0047](0047-page-header-status-badge-formatting.md) | Đầu trang, nhãn trạng thái và định dạng ngày giờ, số dùng chung cho các trang | Chấp nhận |
| [0048](0048-bento-tokens-status-tones-font.md) | Kiểu "Bento dịu", bộ nghĩa màu chung cho nhãn trạng thái và phông Be Vietnam Pro đóng gói cùng giao diện | Chấp nhận |
| [0049](0049-bento-dashboard.md) | Bảng điều hành dạng lưới Bento: mức độ của thẻ theo hằng số, vòng đo từ cột phần trăm, biểu đồ có trần | Chấp nhận |
| [0050](0050-catalog-tones-cards-form-help.md) | Nghĩa màu cho giá trị của danh mục, dạng thẻ, chi tiết dạng lưới ô và dòng gợi ý của biểu mẫu | Chấp nhận |
| [0051](0051-home-page.md) | Trang chủ: việc đang chờ và một ô lối tắt cho mỗi gói | Chấp nhận |
| [0052](0052-catalog-export.md) | Xuất danh sách của danh mục ra CSV, Excel và PDF ngay trong trình duyệt, bằng quyền của người xuất | Chấp nhận |
| [0053](0053-case-seals-and-timer-deadlines.md) | Niêm phong hồ sơ đã kết thúc bằng băm nối vào nhật ký, và ghi hạn của bước chờ hẹn giờ | Chấp nhận |
| [0054](0054-edit-and-add-child-from-catalog.md) | Sửa dòng và thêm dòng con từ màn hình danh mục, so cột version để không ghi đè | Chấp nhận |
| [0056](0056-self-hosted-osm-basemap.md) | Nền bản đồ OpenStreetMap tự lưu trữ dạng PMTiles, mặc định không chữ | Chấp nhận |
| [0058](0058-two-installs-and-install-presets.md) | Hai bản cài trên một máy và mẫu cài `make install PRESET=<mẫu>` | Chấp nhận |
| [0059](0059-custom-fields.md) | Trường tùy chỉnh: giá trị jsonb, định nghĩa theo tenant gốc, CSDL kiểm | Chấp nhận |
| [0060](0060-config-overrides.md) | Ghi đè cấu hình theo org: bảng riêng, đích theo tên, trộn và kiểm lại trên trình duyệt | Chấp nhận |
| [0061](0061-block-composition.md) | Nguyên tắc ghép: trang gồm khối, kiểu trình bày của thành phần, bài kiểm tổ hợp | Chấp nhận |
| [0062](0062-shared-warehouse-package.md) | Gói kho dùng chung: phiếu nhập, phiếu xuất, tồn kho là view, luật trên nhiều dòng qua hàm của nền tảng | Chấp nhận |
| [0063](0063-install-theme-tokens.md) | Bộ biến giao diện theo bản cài trong `/branding.json`: màu chính, màu phụ, bo góc, phông, nền trang | Chấp nhận |
| [0064](0064-import-child-rows-from-file.md) | Nạp dòng con từ tệp Excel hay CSV, xem trước lỗi theo dòng, thêm trong một lệnh | Chấp nhận |
| [0065](0065-package-on-off.md) | Bật, tắt gói theo org: ẩn qua quyền đọc menu, dữ liệu giữ nguyên | Chấp nhận |
| [0066](0066-catalog-kanban-and-calendar.md) | Kiểu Kanban và Lịch của danh mục, chuyển thẻ bằng lệnh sửa có so version | Chấp nhận |
| [0067](0067-field-operations-package.md) | Gói vận hành hiện trường: cột sửa cuối qua hàm của nền tảng, việc sửa chữa do luật mở là hồ sơ | Chấp nhận |
| [0068](0068-blocks-in-record-detail.md) | Khối trong chi tiết một dòng của danh mục, lọc theo dòng đang xem, và liên kết chung tới chi tiết dòng | Chấp nhận |
| [0069](0069-public-notices-and-receive-requests.md) | Tin công khai, đăng ký nhận và danh sách xếp theo thứ tự ưu tiên trong quy trình rà soát | Chấp nhận |
| [0070](0070-in-page-edit-mode.md) | Chế độ Chỉnh sửa trên trang: bản nháp trên trình duyệt, ghi từng thay đổi | Chấp nhận |
| [0071](0071-package-config-drafts.md) | Bản nháp cấu hình gói: mô hình soạn từ tài liệu nền tảng và contracts/, dịch vụ kiểm, không tự cài | Chấp nhận; đầu ra thay bởi 0115 |
| [0072](0072-drill-down-and-data-quality.md) | Con số trỏ về bản ghi nguồn và quy ước chỉ số chất lượng dữ liệu | Chấp nhận |
| [0073](0073-in-app-notifications.md) | Thông báo trong ứng dụng: workflow-api quét Flowable, ghi một dòng cho mỗi người nhận, giao diện nhận qua subscription | Chấp nhận |
| [0074](0074-general-office-packages.md) | Ba gói văn phòng dùng chung: luật nằm trong CSDL và quyền | Chấp nhận |
| [0075](0075-preset-carries-org-ui-config.md) | Công thức cài mang cấu hình giao diện của org | Chấp nhận |
| [0076](0076-branded-vietnamese-login-page.md) | Trang đăng nhập tiếng Việt mang thương hiệu của bản cài: theme Keycloak chỉ CSS, màu sinh khi seed | Chấp nhận |
| [0077](0077-public-welcome-page.md) | Trang chào công khai dựng từ thương hiệu của bản cài, danh sách ứng dụng là tệp tĩnh | Chấp nhận |
| [0078](0078-app-switcher-and-per-app-sidebar.md) | Ô chuyển app, thanh bên theo app đang mở và biểu mẫu tạo mới thành nút trên trang | Chấp nhận |
| [0079](0079-login-policy-page.md) | Quản trị org chọn cách đăng nhập của từng đơn vị trên giao diện: API trong workflow-api, tư vấn theo luật | Chấp nhận |
| [0080](0080-semantic-retrieval-pgvector.md) | Tìm đoạn theo nghĩa bằng pgvector, lọc quyền ngay trong câu tìm | Chấp nhận |
| [0081](0081-data-lineage-from-catalog.md) | Nguồn dữ liệu của con số đọc từ catalog của PostgreSQL | Chấp nhận |
| [0082](0082-legal-documents-from-official-sources.md) | Văn bản pháp luật cho trợ lý: tải từ nguồn chính thức thành bản nháp có người soát | Chấp nhận |
| [0083](0083-https-proxy-and-encryption-at-rest.md) | Chạy sau proxy HTTPS, mã hóa tệp và bản sao lưu lúc lưu | Chấp nhận |
| [0084](0084-data-assistant-intents.md) | Trợ lý hỏi dữ liệu theo ý định: lớp ngữ nghĩa của gói, quyết định bằng mã | Đề xuất |
| [0085](0085-email-and-web-push-notifications.md) | Thông báo qua email và Web Push: hàng đợi trong CSDL, luồng gửi trong workflow-api, mỗi người chọn kênh | Chấp nhận |
| [0086](0086-authority-table-page.md) | Trang "Phân cấp thẩm quyền": gói khai vai trò được chọn, CSDL giữ mặc định và từ chối vai trò ngoài danh sách | Chấp nhận |
| [0087](0087-scheduled-cold-archive.md) | Kho lạnh theo lịch: nhật ký, dữ liệu nghiệp vụ đã đóng và số đo thiết bị | Chấp nhận |
| [0088](0088-declarative-data-model.md) | Mô hình dữ liệu khai báo: bộ sinh ghi tệp của gói, quyền từ mẫu đã review | Chấp nhận |
| [0089](0089-audit-log-screen-and-verification.md) | Màn hình nhật ký thay đổi cho quản trị đơn vị, kiểm chuỗi băm và niêm phong qua workflow-api | Chấp nhận |
| [0090](0090-installable-web-app.md) | Cài giao diện lên màn hình chính (manifest theo thương hiệu, service worker tối thiểu) | Chấp nhận |
| [0091](0091-assistant-monitoring-screen.md) | Màn hình giám sát trợ lý: bảng lượt chạy không có nội dung | Chấp nhận |
| [0092](0092-ocr-for-scanned-uploads.md) | Nhận dạng chữ (OCR) ảnh và PDF scan tải lên, làm căn cứ cho trợ lý hỏi văn bản | Chấp nhận |
| [0093](0093-full-text-search.md) | Tìm toàn văn chung trong quyền của người hỏi | Chấp nhận |
| [0094](0094-personal-data-masking.md) | Che dữ liệu cá nhân theo vai trò ở CSDL | Chấp nhận |
| [0095](0095-lakehouse-aggregates-and-cold-reader.md) | Kho dữ liệu: bảng tổng hợp trên kho lạnh và đường đọc lake-api theo tenant | Chấp nhận |
| [0096](0096-form-designer.md) | Trình thiết kế biểu mẫu: lưu ở lớp ghi đè, thêm năm loại phần chỉnh trên trường | Chấp nhận |
| [0097](0097-unit-user-admin.md) | Quản trị đơn vị quản lý tài khoản của đơn vị mình; danh bạ người dùng core.users | Chấp nhận |
| [0098](0098-secret-and-vulnerability-scanning.md) | Quét bí mật bằng gitleaks và lỗ hổng bằng Trivy trong CI | Chấp nhận |
| [0099](0099-routed-assistant-screen.md) | Một màn hình trợ lý cho văn bản và dữ liệu, chọn đường theo ý định | Chấp nhận |
| [0100](0100-verified-data-explanation.md) | Lời giải thích của mô hình cho câu trả lời dữ liệu, kiểm trong mã trước khi hiện | Chấp nhận |
| [0101](0101-assistant-conversation-memory.md) | Trí nhớ hội thoại của trợ lý: câu hỏi tiếp viết lại thành câu đầy đủ, xét như câu mới | Chấp nhận |
| [0102](0102-process-designer.md) | Trình thiết kế quy trình: danh sách bước sinh BPMN trên máy chủ, sơ đồ chỉ xem | Chấp nhận |
| [0103](0103-report-templates.md) | Mẫu văn bản báo cáo do gói khai, số đọc bằng token người xuất, PDF dựng trên trình duyệt | Chấp nhận |
| [0104](0104-simulator-demo-controls.md) | Bộ giả lập có nhịp ngày đêm và nút điều khiển trên web cho bản demo | Chấp nhận |
| [0105](0105-devices-screen.md) | Số đo thiết bị trên web: màn hình "Thiết bị" của lõi và khối số đo trên chi tiết một dòng | Chấp nhận |
| [0106](0106-correspondence-package.md) | Gói Công văn: sổ văn bản đến, đi ghép từ thành phần đã có | Chấp nhận |
| [0107](0107-electrical-work-permits.md) | Phiếu công tác an toàn điện: phần cấp phiếu là dòng không sửa được, các phần sau là bước của hồ sơ niêm phong | Chấp nhận |
| [0108](0108-org-branding-page.md) | Quản trị org đổi thương hiệu trên giao diện: bản ghi trong CSDL thắng `branding.json`, đọc qua route công khai hẹp | Chấp nhận |
| [0109](0109-first-run-setup.md) | Bản cài trắng thiết lập lần đầu trên trang /setup bằng mã dùng một lần | Chấp nhận |
| [0110](0110-datetime-field-and-case-status-column.md) | Ô ngày giờ theo giờ Việt Nam cho biểu mẫu, cột tiến độ hồ sơ trên danh mục | Chấp nhận |
| [0111](0111-task-record-and-person-assignment.md) | Bản ghi của gói trên màn hình việc | Chấp nhận |
| [0111](0111-task-record-and-person-assignment.md) | Bản ghi của gói trên màn hình việc, giao việc cho một người cụ thể | Chấp nhận |
| [0112](0112-form-width-by-layout.md) | Bề rộng biểu mẫu theo bố cục, hai trường một dòng đo theo phần chứa | Chấp nhận |
| [0113](0113-demo-account-list-behind-pin.md) | Danh sách tài khoản demo trên trang đăng nhập, mở bằng mã PIN | Chấp nhận |
| [0114](0114-map-3d-blocks-from-package-points.md) | Chế độ 3D của bản đồ: khối dựng từ điểm của gói, không từ khối nhà của nền | Chấp nhận |
| [0115](0115-package-drafts-write-data-model.md) | Bản nháp gói của trợ lý là một model.yaml cài được | Chấp nhận |
| [0116](0116-demo-one-province-two-communes.md) | Bản demo chính quyền chỉ còn một tỉnh và hai xã | Chấp nhận |
| [0117](0117-role-labels-per-org.md) | Tên gọi vai trò theo org, và danh sách tài khoản demo chỉ có tài khoản của org | Chấp nhận |
| [0118](0118-facility-lifecycle.md) | Vòng đời cơ sở: quản trị xã thêm, sửa và thanh lý thay cho xóa | Chấp nhận |
| [0118](0118-unit-assistant-documents.md) | Quản trị đơn vị tải văn bản Word lên cho trợ lý | Chấp nhận |

## Quyết định còn mở

Hiện không có.
