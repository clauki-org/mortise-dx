<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# API của lõi

Mọi API đi qua cổng APISIX tại `http://localhost:9080` (đổi bằng `MORTISE_PUBLIC_URL`). Trừ đăng nhập, mọi lời gọi
phải có access token của Keycloak; không có hoặc sai token thì cổng trả `401` với thân JSON `{"error": "..."}`,
cùng dạng lỗi của API quy trình. Gửi quá giới hạn tần suất của một API (đếm theo token, mỗi phút) thì cổng trả `429`
cùng dạng JSON; header `X-RateLimit-Reset` cho biết còn bao nhiêu giây tới khi được gửi tiếp. Các ví dụ dưới đây
chạy được sau `make up && make seed`, và cũng là những gì `make smoke` kiểm tra.

## Lấy token

Trên bản cài phát triển, lấy token bằng lệnh qua client `mortise-test` do `make seed` tạo. Ứng dụng web dùng client
`mortise-web` với Authorization Code + PKCE; client này không nhận mật khẩu trực tiếp.

```bash
set -a; . ./.env; set +a
TOKEN=$(curl -fsS http://localhost:9080/auth/realms/mortise/protocol/openid-connect/token \
  -d grant_type=password -d client_id=mortise-test \
  -d username=user.a -d "password=$DEMO_USER_PASSWORD" | jq -r .access_token)
```

Người duyệt (vai trò `manager`), người có vai trò `otp_required` của client `mortise-web` (tài khoản demo
`admin2.a`) và mọi người của tenant có chính sách bắt buộc OTP ([ADR 0040](adr/0040-tenant-login-policy.md)) gửi kèm
mã OTP, ví dụ `-d username=manager.a -d totp=<mã>`; `make otp` in mã của tài khoản demo. Thiếu mã thì Keycloak trả `invalid_grant`. Mỗi mã chỉ dùng được một lần.

Token mang các claim lõi dùng để phân quyền (hợp đồng: [`contracts/token-claims.schema.json`](../contracts/token-claims.schema.json)):

| Claim | Ý nghĩa |
|---|---|
| `sub` | Mã người dùng |
| `tenant` | Đơn vị (tenant) của người dùng, đúng một giá trị |
| `realm_access.roles` | Vai trò, ví dụ `user`, `manager` |
| `amr` | Cách đã đăng nhập: `pwd` (mật khẩu), `hwk` (Passkey, [ADR 0042](adr/0042-passkey-login.md)), `otp` (mã OTP) |

## Dữ liệu: `POST /v1/graphql`

API GraphQL do Hasura tự sinh từ CSDL. Mỗi truy vấn chỉ thấy các dòng thuộc tenant trong token; gói có thể giới hạn
thêm, ví dụ gói xã chỉ cho cán bộ thấy cơ sở mình được phân công. Truy vấn chạy với vai trò `user`; muốn dùng vai trò
khác có trong token (`manager`, `tenant_admin`) thì gửi kèm header `X-Hasura-Role: <vai trò>`.

```bash
curl -fsS -X POST http://localhost:9080/v1/graphql \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"query":"{ core_tenants { id name } }"}'
```

Khai báo bước của quy trình (`contracts/workflow.schema.json`) nằm ở `platform_workflow_steps`, một dòng mỗi bước:
`process` và `step` khớp với hai trường cùng tên của task trong API quy trình, `config` là phần khai báo của bước
(biểu mẫu, nút, hồ sơ). `make seed` nạp khai báo của quy trình mẫu `core-approval`; `make app-install` nạp khai
báo của gói từ `apps/<gói>/workflows/*.yaml`, cùng BPMN mà `app.yaml` khai ở `workflows`.

Menu của các gói đã cài nằm ở `platform_menu_items`, một dòng mỗi mục của `menu` trong `app.yaml`: `app` là gói,
`app_name` là tên hiển thị của gói (`name`, tên trên ô "Chọn ứng dụng"; `null` thì giao diện hiện mã gói), `item` là
id của mục, `position` là thứ tự gói khai, `config` là nội dung tệp cấu hình của thành phần (không phải đường dẫn),
`roles` là vai trò thấy mục (`null` là mọi người), `icon` là ý nghĩa biểu tượng của mục (`null` là không khai,
[ADR 0044](adr/0044-menu-groups-and-icons.md)).

```bash
curl -fsS -X POST http://localhost:9080/v1/graphql \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"query":"{ platform_menu_items(order_by: {position: asc}) { app app_name item label component config roles icon } }"}'
```

Phần chỉnh cấu hình của org ([ADR 0060](adr/0060-config-overrides.md)) đọc ở `platform_config_overrides_by_tenant`:
mọi tenant thấy phần chỉnh của tenant gốc của mình; giao diện trộn vào `config` của mục rồi kiểm lại. Chỉ
`tenant_admin` của tenant không có cha ghi (`insert_platform_config_overrides_one`, kèm `on_conflict` để sửa giá trị)
và xóa (`delete_platform_config_overrides`, "Về mặc định"); CSDL từ chối đích không có trong cấu hình gốc.

```bash
curl -fsS -X POST http://localhost:9080/v1/graphql \
  -H "Authorization: Bearer $ADMIN_TOKEN" -H 'X-Hasura-Role: tenant_admin' -H 'Content-Type: application/json' \
  -d '{"query":"mutation { insert_platform_config_overrides_one(object: {app: \"core\", item: \"ask-routed-example\", kind: \"label\", target: \"\", value: \"Hỏi thử\"}, on_conflict: {constraint: config_overrides_pkey, update_columns: [value]}) { value } }"}'
```

Bật, tắt gói theo org ([ADR 0065](adr/0065-package-on-off.md)): `platform_apps_by_tenant` liệt kê gói đã cài (tên, mô
tả, `requires`, `enabled`), chỉ `tenant_admin` của tenant không có cha đọc được. Người đó ghi
`insert_platform_app_states_one` kèm `on_conflict` để đổi `enabled`; CSDL từ chối tắt gói mà gói đang bật khác cần,
và bật gói khi gói nó cần đang tắt. Gói tắt thì `platform_menu_items` không trả mục của gói cho tenant nào trong org.

```bash
curl -fsS -X POST http://localhost:9080/v1/graphql \
  -H "Authorization: Bearer $ADMIN_TOKEN" -H 'X-Hasura-Role: tenant_admin' -H 'Content-Type: application/json' \
  -d '{"query":"mutation { insert_platform_app_states_one(object: {app: \"supplies-commune\", enabled: false}, on_conflict: {constraint: app_states_pkey, update_columns: [enabled]}) { enabled } }"}'
```

```bash
curl -fsS -X POST http://localhost:9080/v1/graphql \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"query":"{ platform_workflow_steps { process step config } }"}'
```

Trợ lý hỏi văn bản (`contracts/assistant.openapi.json`, [ADR 0021](adr/0021-document-assistant.md)) nhận câu hỏi tại
`POST /v1/assistant/questions`. Câu hỏi cần mô hình mà chưa bật profile `ai` thì nhận 503 kèm cách bật. Câu trả lời có
`outcome` `answered` kèm `citations` (văn bản, nhãn vị trí, câu nguyên văn), hoặc `refused` kèm `reason`: không có
đoạn nào đủ gần câu hỏi, mô hình nói không đủ căn cứ, hay câu trả lời không qua bước kiểm. Trợ lý chỉ đọc được đoạn
của tenant trong token. Mỗi lúc chỉ trả lời một câu (đang bận thì 503); mô hình quá thời gian thì 504. Quá 20 yêu
cầu mỗi phút cho mỗi token, tính chung mọi API dưới `/v1/assistant`, thì cổng trả 429. `model` ghi
mô hình đã được hỏi (`name`, `provider`, `location` là `local` hay `api`, `host` là tên máy của API), null khi từ chối
mà không gọi mô hình. Trợ lý cấu hình gọi API mà thiếu biến hay khóa bị từ chối thì 503 chỉ biến cần sửa; API giới
hạn tần suất thì 503 kèm lời thử lại sau ít phút; API quá tải (503) thì trợ lý tự hỏi lại tối đa hai lần, cách 2 rồi
4 giây, trong hạn chờ, vẫn quá tải mới trả 503 như trên. `documents` là danh sách mã văn bản của gói `app`, hay
`unit`: mọi văn bản đã nạp cho đơn vị của người hỏi, của các gói đang bật, trừ văn bản mẫu của lõi khi `app` không
phải `core` (kho tài liệu chung, ADR 0021).

Câu hỏi về ảnh hay PDF scan đã tải lên ([ADR 0092](adr/0092-ocr-for-scanned-uploads.md)) gửi `app` là `files` và
`documents` là mã tệp của `/v1/files`, kèm `source` là bảng nối của gói chứa tệp (`source` của phần tài liệu đính kèm,
ví dụ `app_drive_document_files`); trợ lý tìm trong chữ đã nhận dạng của các tệp đó (cần bật profile `ocr`). Câu trích
lấy từ chữ nhận dạng có `ocr: true`; mã khác UUID, thiếu `source` hay bảng không có chữ nhận dạng thì 400. Chữ nhận
dạng không đọc thẳng được ở `platform_file_texts`: chỉ qua quan hệ `file_text` của dòng nối (`status`, `pages`,
`reason`, `snippet(args: {q})`) và hàm tìm `<bảng nối>_file_search(args: {q})` trả dòng nối, nên ai đọc được dòng
nối mới đọc được chữ ([ADR 0092](adr/0092-ocr-for-scanned-uploads.md), bổ sung).

```bash
curl -fsS -X POST http://localhost:9080/v1/assistant/questions \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"question":"Phòng họp được đặt trước tối đa bao nhiêu ngày?","app":"core","documents":["example-rules","example-rules-amendment"]}'
```

Mỗi câu hỏi đã qua bước kiểm đầu vào có một dòng ở `platform_assistant_questions` (người hỏi, câu hỏi, kết quả, câu
trả lời, lý do, câu trích, mô hình, nhà cung cấp mô hình `model_provider` và tên máy của API `model_host`, thời
gian xử lý), kể cả câu không trả lời được vì lỗi (`outcome` là `failed`).
Chỉ vai trò `tenant_admin` đọc được, và chỉ dòng của tenant mình; không ai sửa hay xóa được qua API.

```bash
curl -fsS -X POST http://localhost:9080/v1/graphql \
  -H "Authorization: Bearer $TOKEN" -H 'X-Hasura-Role: tenant_admin' -H 'Content-Type: application/json' \
  -d '{"query":"{ platform_assistant_questions(order_by: {asked_at: desc}, limit: 20) { asked_at asked_by question outcome reason } }"}'
```

Trợ lý hỏi dữ liệu (`contracts/assistant.openapi.json`, [ADR 0027](adr/0027-data-assistant-guarded-graphql.md))
chạy một câu GraphQL chỉ đọc tại `POST /v1/assistant/data-queries`, không cần mô hình. Thân yêu cầu gồm câu hỏi, gói
(`app`) và mục menu (`item`) có khối `data`, và câu truy vấn (`query`); bảng, cột được phép do dịch vụ đọc từ mục menu
bằng token người hỏi, không nhận từ thân yêu cầu. Câu qua bộ kiểm câu truy vấn (guard: một thao tác `query`, chỉ bảng, cột mục khai, mỗi danh
sách có `limit` không quá `max_rows`, không introspection, biến, bí danh, fragment hay directive) được chạy đúng chữ qua
Hasura bằng token người hỏi với vai trò `user`. Phản hồi có `outcome` `data` kèm `tables` (tiêu đề, cột kèm nhãn của gói,
dòng), hoặc `refused` kèm `reason`; cả hai kèm `query` là câu đã chạy hay bị từ chối. Cột chọn từ danh sách giá trị
của lớp ngữ nghĩa hiện nhãn ("Sẵn sàng"), không hiện mã đã lưu. Gửi kèm `conversation_id` thì câu mẫu được nhớ trong
cuộc hội thoại như một câu đã hỏi (ADR 0101). Mục menu không có trong tenant
của token, hay khai `roles` mà token không có vai trò nào trong đó, là 404.

```bash
curl -fsS -X POST http://localhost:9080/v1/assistant/data-queries \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"question":"Có những văn bản mẫu nào?","app":"core","item":"ask-routed-example","query":"{ platform_knowledge_documents(order_by: {document_id: asc}, limit: 20) { document_id title } }"}'
```

Câu hỏi gõ tự do ([ADR 0034](adr/0034-model-written-guarded-graphql.md)) đi qua `POST /v1/assistant/data-questions` với
thân chỉ gồm câu hỏi, `app` và `item`: mô hình viết một câu GraphQL từ câu hỏi và mô tả bảng, cột của mục (không thấy
dòng dữ liệu nào), câu đó qua cùng bộ kiểm rồi chạy như trên. Bộ kiểm từ chối thì mô hình được viết lại một lần theo lý do
của bộ kiểm, trong cùng hạn `ASSISTANT_TIMEOUT_SECONDS`. Phản hồi cùng dạng như trên, thêm `model` (mô hình đã viết câu),
`attempts` (1 hay 2) và `refused_by` khi từ chối: `model` (mô hình nói không trả lời được; `query` rỗng, không chạy gì),
`guard` (câu cuối vẫn không qua bộ kiểm, kèm lý do của bộ kiểm), `hasura` (lý do chung). `/data-queries` trả ba trường đó là
null. Mô hình chưa chạy, cấu hình sai hay đang bận là 503, lời gọi đầu quá giờ là 504, mô hình trả sai dạng hay dừng vì
hết `ASSISTANT_NUM_PREDICT` token là 502.

```bash
curl -fsS -X POST http://localhost:9080/v1/assistant/data-questions \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"question":"Đơn vị mình có bao nhiêu văn bản mẫu?","app":"core","item":"ask-routed-example"}'
```

Câu hỏi dữ liệu cũng có một dòng ở `platform_assistant_questions`: `documents` rỗng, `item` là mục menu, `query` là câu
đã chạy hay bị từ chối, `row_count` là số dòng trả về; dòng kết quả không được lưu. Câu mẫu chạy không qua mô hình nên `model` và
`attempts` trống. Câu gõ tự do ghi mô hình theo cấu hình và `attempts`; `query` trống khi mô hình không viết câu nào.

Điều người hỏi được hỏi về dữ liệu ([ADR 0084](adr/0084-data-assistant-intents.md)) đọc tại
`POST /v1/assistant/semantics`, thân `{}` hay `{"app": "<gói>"}`, không cần mô hình. Kết quả lấy từ lớp ngữ nghĩa của
các gói đang bật ở đơn vị của token, chỉ gồm thực thể mà vai trò trong token được khai hỏi, kèm tập dòng nó nhận
(`assigned_to_me`, `whole_unit`, `child_units`, `shared_with_unit`) và nhãn của số đo, chiều lọc; không có tên bảng,
cột hay vai trò.

Đặt `ASSISTANT_DATA_MODE=intents` trong `.env` rồi `make up` thì `/data-questions` trả lời theo lớp này: mô hình chỉ dịch
câu hỏi thành ý định, bộ luật trong mã quyết định và mã dựng câu truy vấn, chạy bằng token người hỏi với vai trò luật
đã chọn. Mặc định (`graphql`) vẫn như trên. Ở chế độ này phản hồi thêm `answer` (câu theo mẫu, dòng phạm vi đứng đầu),
`scope`, `decision` (`kind`: `answer`, `K1` hỏi lại, `K2` ngoài phạm vi tài khoản, `K3` chưa hỗ trợ; `codes`: mã luật
của ADR 0084; `choices`: nút hỏi lại, mỗi nút một `pin`; `askable` với K3) và `evidence` (thực thể, tập dòng, số đo,
điều kiện lọc). Từ chối của bộ luật có `refused_by` là `rules` và `reason` là một trong ba lời cố định; lời K1 kèm
cách hỏi lại với câu ví dụ dựng từ nhãn của lớp ngữ nghĩa. Gửi lại câu hỏi
kèm `pin` của nút đã bấm là hỏi lại với lựa chọn đó; bộ luật vẫn xét quyền. Mô hình trả sai dạng là K3, không phải 502.
Dòng trả về lệch tenant của token, hay Hasura từ chối câu đã dựng, là 502 và không hiện dòng nào. Dòng nhật ký ghi
thêm `intent`, `rule_codes` và `decision`, kể cả khi từ chối vì quyền.

Câu trả lời có dữ liệu ở chế độ này có thể kèm `explanation` ([ADR 0100](adr/0100-verified-data-explanation.md)): một
đoạn mô hình viết từ câu hỏi, câu theo mẫu và các dòng đã hiện (`text`), cùng số và tên đoạn nhắc tới (`numbers`,
`names`). Đoạn chỉ có khi qua năm luật kiểm trong mã: số, tên, đơn vị và tập dòng phải có trong câu trả lời, không nhận
định cần dòng không trả về, một đoạn ngắn không liên kết hay lời bảo làm gì. Qua thì `decision.codes` thêm `X`; trượt
thì `explanation` là null và `decision.codes` thêm mã đã chặn (`X1` tới `X5`, `X0` khi mô hình lỗi, bận hay hết thời
gian). Không có `explanation` khi `ASSISTANT_EXPLAIN=off`, khi câu trả lời không nói số, và khi gói khai `protected_data`
mà mô hình là API ngoài. Chữ của đoạn không vào nhật ký; mã thì vào `rule_codes`.

```bash
curl -fsS -X POST http://localhost:9080/v1/assistant/semantics \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{"app":"facilities-commune"}'
```

Câu hỏi tiếp ([ADR 0101](adr/0101-assistant-conversation-memory.md)): `/questions` và `/data-questions` nhận thêm
`conversation_id`, một UUID do bên gọi sinh cho mỗi cuộc hội thoại. Cuộc hội thoại đã có câu trước thì mô hình viết lại
câu vừa gõ thành câu đầy đủ từ các câu hỏi trước của chính người hỏi, rồi câu đó đi đúng đường của một câu mới, kể cả
bộ luật và quyền; phản hồi có `understood_as` là câu đầy đủ đó, null khi câu được hỏi nguyên văn (không có câu trước,
không cần viết lại, hay câu viết lại không qua bước kiểm). Dịch vụ chỉ nhớ chữ câu hỏi, không nhớ câu trả lời, giữ
`ASSISTANT_MEMORY_DAYS` ngày (mặc định 7, 0 là tắt). Nhật ký câu hỏi ghi câu đầy đủ.

`POST /v1/assistant/conversations` với thân `{}` trả các cuộc hội thoại còn hạn của chính người gọi (câu đã gõ và câu
đầy đủ, không có câu trả lời). `POST /v1/assistant/conversations/forget` xóa một cuộc (`{"conversation_id": "..."}`)
hay mọi cuộc (`{}`), trả số câu đã xóa; mã của người khác hay mã không có đều trả `{"removed": 0}`. Xóa không đụng tới
nhật ký câu hỏi.

```bash
curl -fsS -X POST http://localhost:9080/v1/assistant/conversations \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{}'
```

Mục trợ lý khai cả `documents` lẫn `data` hỏi qua `POST /v1/assistant/routed-questions`
([ADR 0099](adr/0099-routed-assistant-screen.md)), thân `{"question": "...", "app": "<gói>", "item": "<mục>"}`, tùy
chọn `route` (`documents`, `data`, `both`) và `pin` (nút hỏi lại K1). Văn bản được hỏi đọc từ mục menu, không từ thân
yêu cầu. Không gửi `route` thì dịch vụ chọn: theo `kind` của ý định khi `ASSISTANT_DATA_MODE=intents` và gói có lớp ngữ
nghĩa, không thì văn bản trước. Phản hồi có `route` (`documents`, `data`, `both`, `unclear`), `routed_by` (`intent`,
`fallback`, `user`, `item`), `documents` (cùng dạng phản hồi của `/questions`) và `data` (cùng dạng của
`/data-questions`, kể cả `explanation`), null khi đường không gồm phần đó. Đường ý định chọn không có căn cứ thì dịch
vụ hỏi thêm đường kia một lần: phản hồi có cả hai phần, `fallback_from` là đường đã thử trước. `route` mà mục không
có là 400; mục không có hay không phải trợ lý là 404. Mỗi phần ghi nhật ký câu hỏi và dòng giám sát như khi hỏi ở đường dẫn riêng. Đường dẫn này
cũng nhận `conversation_id` như `/data-questions`: câu hỏi tiếp được viết lại thành câu đầy đủ trước khi chọn đường, cả
hai phần hỏi bằng câu đó, phản hồi có `understood_as`; lịch sử nằm ở loại `data` của gói. Câu kèm `pin` (nút hỏi lại)
không được viết lại hay nhớ thêm; giao diện gửi lại câu đầy đủ của lượt trước.

```bash
curl -fsS -X POST http://localhost:9080/v1/assistant/routed-questions \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"question":"Lương cơ sở hiện nay là bao nhiêu?","app":"core","item":"ask-routed-example"}'
```

Bản nháp cấu hình gói ([ADR 0071](adr/0071-package-config-drafts.md)) đi qua `POST /v1/assistant/package-drafts`
với thân `{"need": "..."}`; chỉ token có vai trò `tenant_admin` gọi được, người khác nhận 403. Mô hình soạn một
`model.yaml` ([ADR 0115](adr/0115-package-drafts-write-data-model.md)) từ [docs/packages.md](packages.md),
`contracts/model.schema.json` và mẫu `docs/examples/meeting-rooms/model.yaml`; dịch vụ kiểm như `make model-gen`
(schema, rồi luật chéo của bộ sinh, thêm `model_version` là 1), có lỗi thì mô hình sửa một lần trong cùng hạn
`ASSISTANT_TIMEOUT_SECONDS`. Phản hồi có `outcome` (`drafted`: qua bước kiểm; `invalid`: còn lỗi sau lượt sửa;
`refused`: mô hình nói không soạn được), `reason` (câu tiếng Việt do dịch vụ viết khi `invalid` hay `refused`),
`package` (mã gói khi `drafted`), `files` (một tệp `model.yaml` có header SPDX và lệnh cài; với `invalid` là bản nháp
cuối để sửa tay), `problems`, `concerns` (chỗ mô hình thấy nhu cầu chưa rõ hay mâu thuẫn, chỉ khi có đoạn chép đúng
từ nhu cầu), `to_write` (phần nhu cầu ngoài `model.yaml`: `kind` là `map`, `workflow`, `device`, `report` hay
`other`, `quotes` là đoạn nhu cầu đã kiểm, `explanation` là câu dịch vụ viết), `reply`, `model`, `attempts`. Bản nháp
`drafted` cài bằng `make model-gen APP=<package>` rồi `make app-install APP=<package>` sau khi chép vào
`apps/<package>/model.yaml`; dịch vụ không ghi gì vào `apps/`. Lỗi của mô hình theo cùng mã như câu gõ tự do;
`contracts/model.schema.json`, `docs/packages.md` hay mẫu không đọc được là 503; trần token sinh là
`ASSISTANT_DRAFT_NUM_PREDICT`.

Mỗi lần soạn sau bước kiểm đầu vào có một dòng ở `platform_assistant_package_drafts`: người gọi, nhu cầu, `outcome`
(thêm `failed` khi lỗi chặn trả lời), lý do, đường dẫn các tệp, số lỗi, mô hình theo cấu hình, số lượt, thời gian;
không lưu nội dung tệp. Không ghi được dòng thì không trả bản nháp (503). Chỉ `tenant_admin` đọc được, chỉ dòng của
tenant mình. Kết quả demo trên gói thứ hai: [docs/assistant-eval/](assistant-eval/2026-11-28-package-draft-gemini-3.5-flash-lite.md).

Thân yêu cầu có thêm `conversation_id` (mã do giao diện sinh) thì tin vừa gõ và nguyên bản nháp được giữ trong lịch
sử của người gửi tới hết `ASSISTANT_MEMORY_DAYS`. `POST /v1/assistant/package-drafts/history` trả các cuộc trò chuyện
còn hạn của chính người gọi (tin đầu, số lần soạn, mã gói gần nhất), `POST
/v1/assistant/package-drafts/history/{conversation_id}` trả các lần soạn của một cuộc kèm bản nháp; mã không có hay
của người khác là 404. Cả hai chỉ cho `tenant_admin`.

```bash
curl -fsS -X POST http://localhost:9080/v1/assistant/package-drafts \
  -H "Authorization: Bearer $ADMIN_TOKEN" -H 'Content-Type: application/json' \
  -d '{"need":"Cần danh sách đối tượng có mã, tên, trạng thái và một biểu mẫu để thêm đối tượng mới."}'
```

Văn bản cho trợ lý hỏi văn bản (`contracts/knowledge.schema.json`, [ADR 0021](adr/0021-document-assistant.md)) nằm ở
`platform_knowledge_documents` (một dòng mỗi văn bản: tên, nguồn, băm và ngày tải bản gốc) và
`platform_knowledge_passages` (một dòng mỗi đoạn: `label` là nhãn vị trí, `text` là nguyên văn, `position` là thứ tự
trong văn bản; đoạn đã bị thay có `superseded_by_document` và `superseded_by_passage`). `app` là gói, hay `core` cho
văn bản mẫu hư cấu mà `make seed` nạp; `make app-install` nạp văn bản gói khai ở `knowledge`. Mỗi người chỉ đọc được
bản của tenant mình.

```bash
curl -fsS -X POST http://localhost:9080/v1/graphql \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"query":"{ platform_knowledge_passages(order_by: [{document_id: asc}, {position: asc}]) { document_id label text superseded_by_passage document { title } } }"}'
```

Văn bản đơn vị tự tải lên ([ADR 0119](adr/0119-unit-assistant-documents.md)) nằm ở cùng hai bảng với `app` là `unit`;
`platform_knowledge_documents` có thêm `file_id` (bản gốc trong `/v1/files`, null với văn bản của gói) và `created_at`.
Các đường dưới `/v1/assistant/documents` chỉ cho `tenant_admin` (người khác nhận 403), đơn vị luôn lấy từ token:

- `POST /v1/assistant/documents/list`, không thân: mọi văn bản của đơn vị (`source` là `unit`, `package` hay `sample`),
  số đoạn, số đoạn có véc-tơ còn dùng được, `status` (`ready` hay `missing_vectors`); thêm `missing_vectors`,
  `indexing`, `index_error`, `max_bytes` và `external_model` (tên máy của API mô hình khi bản cài không dùng Ollama).
- `POST /v1/assistant/documents?title=<tên>&name=<tệp.docx>`, thân là nội dung tệp nguyên văn: nhận tệp Word .docx
  tới `ASSISTANT_DOCUMENT_MAX_BYTES` (mặc định 10 MB, quá thì 413), kiểm theo nội dung; tệp .doc cũ, có mật khẩu, macro,
  ActiveX, đối tượng nhúng hay không có chữ là 422. Bản gốc lưu qua `/v1/files` bằng token người tải (quét mã độc),
  đoạn ghi ngay, véc-tơ tính ở nền; trả 201 kèm văn bản vừa ghi.
- `POST /v1/assistant/documents/delete`, thân `{"document_id": "unit-..."}`: xóa văn bản đơn vị đã tải cùng đoạn và
  véc-tơ, 204; văn bản của gói, của đơn vị khác hay mã không có là 404. Bản gốc ở lại `/v1/files`.
- `POST /v1/assistant/documents/reindex`, không thân: tính ở nền véc-tơ còn thiếu của các đoạn của đơn vị, 202 kèm
  `pending`.

Tải lên và xóa có dòng trong nhật ký thay đổi với người làm là người tải. Cổng giới hạn 120 yêu cầu mỗi phút cho mỗi
token trên các đường này, riêng với giới hạn của câu hỏi.

```bash
curl -fsS -X POST "http://localhost:9080/v1/assistant/documents?title=Quy%20ch%E1%BA%BF%20l%C3%A0m%20vi%E1%BB%87c&name=quy-che.docx" \
  -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H 'Content-Type: application/vnd.openxmlformats-officedocument.wordprocessingml.document' --data-binary @quy-che.docx
```

Tìm theo nghĩa ([ADR 0080](adr/0080-semantic-retrieval-pgvector.md)): `platform_search_passages` trả tối đa `k` (trần
100) đoạn của tenant trong token gần véc-tơ hỏi nhất, chưa bị thay, kèm `similarity` (1 trừ khoảng cách cosine).
`query_vector` là véc-tơ dạng chữ của pgvector, tính bằng đúng mô hình `model` và digest `model_digest` đã tính đoạn
(trợ lý dùng `bge-m3:567m` và digest ghim trong `core/ollama/models.txt`); tenant không phải tham số, Hasura lấy từ
token. Nội dung đoạn đọc qua quan hệ `passage`.

```bash
curl -fsS -X POST http://localhost:9080/v1/graphql \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"query":"query($v: String!) { platform_search_passages(args: {query_vector: $v, model: \"bge-m3:567m\", model_digest: \"sha256:daec91ffb5dd0c27411bd71f29932917c49cf529a641d0168496c3a501e3062c\", app: \"core\", documents: [\"example-rules\"], k: 5}) { similarity passage { label text } } }","variables":{"v":"[0.01,0.02,...]"}}'
```

| Mã trả về | Khi nào |
|---|---|
| `200` | Truy vấn hợp lệ; lỗi nghiệp vụ nằm trong trường `errors` của GraphQL |
| `401` | Thiếu hoặc sai token |
| `429` | Vượt giới hạn 600 yêu cầu mỗi phút cho mỗi token |

## Quy trình: `/v1/workflow/*`

Hợp đồng đầy đủ (OpenAPI, có schema phản hồi và lỗi): [`contracts/workflow-api.openapi.json`](../contracts/workflow-api.openapi.json).

Lớp `workflow-api` đứng trước Flowable: kiểm token, giới hạn theo tenant và vai trò, áp quy tắc người lập không tự
duyệt. Flowable không có đường vào trực tiếp từ bên ngoài.

| Phương thức | Đường dẫn | Việc |
|---|---|---|
| `POST` | `/v1/workflow/processes/{key}/instances` | Khởi tạo một quy trình của tenant mình; thân `{"variables": {...}}` hoặc không có thân; header `Idempotency-Key` tùy chọn |
| `GET` | `/v1/workflow/tasks` | Các task giao cho mình hoặc cho vai trò của mình, trong tenant mình, cùng bước của tenant con mà workflow-api gán cho nhóm của tenant mình theo bảng phân cấp; mỗi task có `tenant` (tenant của hồ sơ), `process`, `step` (id của userTask) và `due` (hạn, có thể null) |
| `POST` | `/v1/workflow/tasks/{id}/complete` | Hoàn thành task; thân `{"variables": {...}}` hoặc không có thân |
| `GET` | `/v1/workflow/tasks/{id}/people` | Người giữ việc (`assignee`) và người trong đơn vị nhận được việc (`people`: `sub`, `name`): tài khoản đang mở trong `core.users`, có vai trò của bước, trừ người gửi ở bước bật người lập không tự duyệt; 403 với người không được giao việc này ([ADR 0111](adr/0111-task-record-and-person-assignment.md)) |
| `PUT` | `/v1/workflow/tasks/{id}/assignee` | Giao việc cho một người: thân `{"assignee": "<sub>"}`, người đó phải có trong `people`; `{"assignee": null}` trả việc về nhóm theo vai trò. Được giao: người đang giữ việc, người có vai trò của bước khi việc chưa ai nhận, lãnh đạo (`manager`, có OTP) của đơn vị; người gửi không giao được bước bật người lập không tự duyệt của hồ sơ mình; bước của tenant con gán cho tenant cha không giao được |
| `GET` | `/v1/workflow/instances/{id}` | Trạng thái một quy trình của tenant mình; `seal` (`hash`, `sealed_at`, `version`) khi quy trình khai niêm phong và hồ sơ đã kết thúc ([ADR 0053](adr/0053-case-seals-and-timer-deadlines.md)) |
| `GET` | `/v1/workflow/cases` | Hồ sơ do chính người gọi lập trong tenant mình, mới nhất trước; tham số ở bảng dưới. Trả `{total, items, partial}`, mỗi hồ sơ có bước đang chờ (`current`), kết quả (`outcome`, `outcomeName`) và biến người lập thấy |
| `GET` | `/v1/workflow/cases/{id}` | Một hồ sơ do chính người gọi lập, thêm `steps`: bước người làm và bước chờ, trạng thái `open`, `done`, `cancelled`, nhóm ứng viên, đã có người nhận chưa; `seal` như ở `/instances/{id}` |
| `GET` | `/v1/workflow/processes/{key}/counts` | Số hồ sơ của quy trình trong tenant mình: `open`, `finished`, `overdue`, `steps` (mỗi bước người làm: `open`, `overdue`), `counted_at`; chỉ số, không biến, mã hồ sơ hay tên người |
| `GET` | `/v1/workflow/processes/{key}/record-status?variable=<biến>&value=<giá trị>` | Tiến độ hồ sơ mới nhất của từng giá trị (lặp `value`, tối đa 100) trong tenant mình: `state` (`open`, `ended`, `stopped`), `steps` đang chờ, `outcome`; chỉ mã bước và mã sự kiện kết thúc; biến lõi và trường của bước bị từ chối như lọc hồ sơ ([ADR 0110](adr/0110-datetime-field-and-case-status-column.md)) |

Tham số của `GET /v1/workflow/cases`:

| Tham số | Ý nghĩa |
|---|---|
| `process` | Khóa quy trình; lặp được, tối đa 20 |
| `state` | `open`, `ended` hay `all` |
| `offset`, `limit` | `offset` 0–100000; `limit` 1–100, mặc định 20 |
| `variable_name`, `variable_value` | Chỉ hồ sơ có biến đó bằng giá trị đó; cần `process`, chỉ biến người lập thấy ([ADR 0068](adr/0068-blocks-in-record-detail.md)) |
| `q` | 2–200 ký tự, cần `process`: chỉ hồ sơ có tên hay dòng thông tin khai ở `title`, `details` của bước khớp mọi từ, không cần dấu; xét tối đa 1000 hồ sơ mới nhất, còn hồ sơ cũ hơn chưa xét thì `partial` là true ([ADR 0093](adr/0093-full-text-search.md)) |

Ví dụ với quy trình mẫu `core-approval` (do `make seed` deploy cho từng tenant):

```bash
curl -fsS -X POST http://localhost:9080/v1/workflow/processes/core-approval/instances \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"variables":{"title":"Yêu cầu mẫu"}}'
```

Chống gửi trùng: giao diện sinh một mã ngẫu nhiên (ví dụ UUID) mỗi lần mở biểu mẫu và gửi trong header
`Idempotency-Key`. Gửi lại cùng mã, cùng người, cùng quy trình thì nhận lại quy trình đã tạo thay vì tạo quy trình
mới, kể cả khi quy trình đó đã kết thúc. Người khác dùng trùng mã vẫn tạo quy trình của riêng họ. Hai lần gửi cùng
lúc chỉ được xếp lần lượt khi workflow-api chạy một bản như trong `compose.yaml`.

Bảng phân cấp thẩm quyền ([ADR 0028](adr/0028-step-authority-table.md)): bước có `candidateGroups` là
`${authority_<id của bước>}` lấy vai trò từ bảng `core.step_authorities` của tenant lúc khởi tạo. workflow-api chọn
dòng có ngưỡng (`above`) cao nhất mà biến của dòng vượt hẳn; biến thiếu, không phải số hay âm thì coi như vượt mọi
ngưỡng; không vượt dòng nào thì dùng dòng gốc. Vai trò được ghi vào biến `authority_<bước>` của hồ sơ, nên đổi bảng chỉ
áp cho hồ sơ lập sau. Hoàn thành bước đó cần đăng nhập có OTP, với mọi vai trò: Keycloak chỉ hỏi OTP người có vai trò `otp_required` của
client `mortise-web` (mọi `manager` có sẵn), nên quản trị đơn vị bật `otp_required` cho tài khoản nhận bước trên trang
"Người dùng" hay qua `PUT /v1/workflow/users/{sub}/roles` (mục "Tài khoản của đơn vị" bên dưới). Biến ngưỡng nên là
dữ liệu người lập không tự khai được
(do lõi hay hệ thống đặt, ví dụ iot-bridge, hay tính từ dữ liệu đã kiểm): người lập khai thấp là né được cấp duyệt
cao. Dùng biến người lập gửi thì người duyệt cấp thấp phải đối chiếu với hồ sơ; kiểm chéo giá trị là việc sau. Quy
trình mẫu `core-authority` dùng biến `amount` do người lập gửi, chỉ để kiểm thử. Quản trị (`tenant_admin`) của tenant
cha sửa vai trò và ngưỡng của tenant con trên trang "Phân cấp thẩm quyền" hay qua GraphQL. Vai trò phải nằm trong
`choices` gói khai cho dòng, không thì CSDL từ chối (ràng buộc `step_authorities_choices`,
[ADR 0086](adr/0086-authority-table-page.md)):

```bash
curl -fsS -X POST http://localhost:9080/v1/graphql \
  -H "Authorization: Bearer $ADMIN_TINH" -H 'X-Hasura-Role: tenant_admin' -H 'Content-Type: application/json' \
  -d '{"query":"mutation { update_core_step_authorities(where: {tenant_id: {_eq: \"xa-a\"}, process: {_eq: \"core-authority\"}, step: {_eq: \"decide\"}, rule: {_eq: \"default\"}}, _set: {role: \"tenant_admin\"}) { affected_rows } }"}'
```

Bước thuộc thẩm quyền của tenant cha ([ADR 0029](adr/0029-parent-completes-delegated-step.md)): hồ sơ khớp dòng
`scope: parent` thì lúc lập hồ sơ workflow-api gán bước cho nhóm `<tenant cha>/<vai trò>`. Người của tenant cha có vai
trò đó thấy task trong `GET /v1/workflow/tasks`, với `tenant` là tenant con, kèm mọi biến của hồ sơ, và hoàn thành được
nó; luôn cần OTP, quy tắc người lập không tự duyệt vẫn áp. Chỉ tenant con trực tiếp lúc gọi, đọc từ
`core.tenants.parent_id`. Các bước khác của hồ sơ và `GET /v1/workflow/instances/{id}` vẫn trả 404 với tenant cha;
tenant khác, kể cả tenant cùng cha, nhận 404 với task đó.

Theo dõi hồ sơ ([ADR 0032](adr/0032-case-tracking-for-initiators.md)): `/v1/workflow/cases` chỉ trả hồ sơ có biến
`initiator` là `sub` của người gọi, trong tenant của người gọi. Hồ sơ của người khác cùng tenant, của tenant khác hay
không tồn tại đều nhận cùng `404`. Biến trả về không gồm biến lõi đặt và không gồm trường của bất kỳ bước nào (ý kiến,
quyết định), kể cả khi hồ sơ đã kết thúc; quy trình có bước người làm mà không khai trường nào thì không trả biến nào.
Người xử lý chỉ hiện là nhóm ứng viên (vai trò, hay `<tenant cha>/<vai trò>`), không có mã hay tên người.

```bash
curl -fsS "http://localhost:9080/v1/workflow/cases?process=core-approval&state=open" -H "Authorization: Bearer $TOKEN"
```

Số hồ sơ ([ADR 0035](adr/0035-case-counts-and-device-readings-on-dashboards.md)): mỗi số là tổng Flowable đếm trong
tenant của người gọi, mọi phiên bản của quy trình. `open` là hồ sơ chưa kết thúc, kể cả hồ sơ đang ở bước chờ (hẹn
giờ) nên có thể lớn hơn tổng `steps[].open`; `finished` gồm cả hồ sơ bị dừng giữa chừng; `overdue` đếm bước đang chờ có
hạn trước `counted_at`, không đếm hồ sơ. `steps` là các userTask của BPMN mới nhất theo thứ tự trong tệp; bước chỉ có
ở phiên bản cũ không thành dòng. Chỉ người có ít nhất một vai trò làm được một bước của quy trình xem được: vai trò
viết trong `candidateGroups` của BPMN, hoặc vai trò của dòng cấp tenant (`scope: tenant`) trong bảng phân cấp của
tenant cho quy trình đó. Người khác nhận đúng `404` như quy trình không có. Tenant cha không xem được số của tenant
con qua đường dẫn này.

```bash
curl -fsS http://localhost:9080/v1/workflow/processes/core-approval/counts -H "Authorization: Bearer $MANAGER"
```

Tài khoản dịch vụ ([ADR 0017](adr/0017-service-account-for-tenant.md)): client Keycloak `mortise-iot-bridge` lấy
token bằng client credentials, secret `IOT_BRIDGE_CLIENT_SECRET` trong `.env`. Token này không có tenant; mỗi yêu cầu
ghi tenant ở header `X-Mortise-Tenant` và chỉ được khởi tạo quy trình. Với tài khoản dịch vụ, `Idempotency-Key` chỉ
khớp quy trình còn mở: còn hồ sơ mở thì nhận lại hồ sơ đó, hồ sơ đã kết thúc thì cùng mã mở hồ sơ mới.

```bash
SERVICE=$(curl -fsS http://localhost:9080/auth/realms/mortise/protocol/openid-connect/token \
  -d grant_type=client_credentials -d client_id=mortise-iot-bridge \
  -d "client_secret=$IOT_BRIDGE_CLIENT_SECRET" | jq -r .access_token)
curl -fsS -X POST http://localhost:9080/v1/workflow/processes/core-approval/instances \
  -H "Authorization: Bearer $SERVICE" -H 'X-Mortise-Tenant: xa-a' -H 'Idempotency-Key: rule-x__device-1'
```

| Mã trả về | Khi nào |
|---|---|
| `201` / `204` | Khởi tạo / hoàn thành thành công |
| `400` | Yêu cầu sai một trong các điều ở danh sách dưới bảng |
| `401` | Thiếu hoặc sai token |
| `403` | Tài khoản không thuộc đúng một tenant; tài khoản dịch vụ gọi đường khác ngoài khởi tạo quy trình; người duyệt (`manager`), hay người hoàn thành bước lấy vai trò từ bảng phân cấp, đăng nhập chưa qua bước OTP; task đã giao cho người khác; không có vai trò ứng viên, kể cả người được giao đã mất vai trò của bước; người gửi tự duyệt yêu cầu của mình hay chọn người làm bước bật người lập không tự duyệt của hồ sơ mình |
| `404` | Task hay quy trình không tồn tại hoặc thuộc tenant khác (không tiết lộ là tồn tại), trừ bước của tenant con được gán cho nhóm của tenant mình; tenant chưa có quy trình đó; hồ sơ ở `/v1/workflow/cases/{id}` không do người gọi lập; xem số hồ sơ của quy trình mà người gọi không có vai trò của bước nào (cùng câu với quy trình không có) |
| `409` | Hoàn thành hay giao việc: task vừa được người khác nhận; trả về nhóm một việc chưa giao cho ai. Khởi tạo: bảng phân cấp của tenant chưa có dòng cho một bước của quy trình (người vận hành chạy lại `make app-install`, quy trình mẫu: `make seed`) |
| `422` | Thân yêu cầu sai định dạng hoặc có khóa ngoài `variables`, ví dụ gửi `{"approved": true}` thiếu lớp `variables` |
| `429` | Vượt giới hạn 300 yêu cầu mỗi phút cho mỗi token |
| `502` / `503` | Flowable trả lỗi (thông điệp được chuyển lại), hay khi đếm hồ sơ trả dòng ngoài tenant, quy trình, bước đã hỏi / không kết nối được Flowable, hay không đọc được bảng phân cấp hoặc tenant con trong CSDL |

Các lý do của `400`:

- Ghi đè biến dành riêng của lõi: `initiator`, `initiatorName`, `tenant`, `idempotencyKey`, mọi biến bắt đầu bằng
  `authority_`.
- Khởi tạo kèm biến quyết định, tức tên dùng trong điều kiện rẽ nhánh sau một userTask của quy trình, ví dụ
  `approved` của `core-approval` ([ADR 0025](adr/0025-decision-variables.md)).
- Khởi tạo kèm trường của một bước, tức `id` của một `flowable:formProperty` khai trong userTask, ví dụ `comment` của
  `core-approval`; hoàn thành một bước kèm trường của bước khác mà bước này không khai
  ([ADR 0031](adr/0031-step-fields.md)).
- `Idempotency-Key` sai định dạng (8–100 ký tự chữ, số, `-`, `_`).
- Người dùng gửi `X-Mortise-Tenant`; tài khoản dịch vụ thiếu header đó.
- Tham số của `/v1/workflow/cases` sai: `state` lạ, `limit` ngoài 1–100, `offset` ngoài 0–100000, `process` không
  phải khóa quy trình, `variable_name` thiếu `variable_value` hay ngược lại, lọc theo biến hay tìm theo `q` mà không
  có `process`, hay lọc theo biến lõi đặt hoặc trường của một bước.
- Giao việc cho người không có trong `people` của việc đó.

### Cách đăng nhập của đơn vị: `/v1/workflow/login-policies`

Chỉ quản trị org (`tenant_admin` của tenant gốc) gọi được; đổi được cách đăng nhập của tenant gốc và mọi tenant con
([ADR 0079](adr/0079-login-policy-page.md)). Trang "Đăng nhập" của giao diện gọi hai đường dẫn này.

```bash
ADMIN=$(curl -fsS http://localhost:9080/auth/realms/mortise/protocol/openid-connect/token \
  -d grant_type=password -d client_id=mortise-test -d username=admin.tinh \
  -d "password=$DEMO_USER_PASSWORD" | jq -r .access_token)
curl -fsS http://localhost:9080/v1/workflow/login-policies -H "Authorization: Bearer $ADMIN"
curl -fsS -X POST http://localhost:9080/v1/workflow/login-policies/xa-b -H "Authorization: Bearer $ADMIN" \
  -H 'Content-Type: application/json' -d '{"otp":"all","passkey":false}'
```

`otp` là `all` (mọi người nhập OTP) hay `approvers` (chỉ người duyệt và người được gán `otp_required` riêng);
`passkey` cho hay không cho đăng nhập bằng Passkey. Áp dụng từ lần đăng nhập sau; mỗi lần đổi có một dòng trong
`changes` của `GET`.

| Mã trả về | Khi nào |
|---|---|
| `200` | Đã đổi, hay đã đúng như yêu cầu (`changed: false`, không ghi nhật ký) |
| `403` | Người gọi không phải quản trị org; đơn vị không thuộc org của người gọi hay không có (cùng một lời) |
| `409` | Đổi đơn vị của chính người gọi làm họ không đăng nhập lại được: tắt Passkey khi tài khoản không có mật khẩu (luôn từ chối); bắt OTP khi chưa cài OTP, tắt Passkey khi đang đăng nhập bằng Passkey (gửi lại kèm `"confirm_self": true`) |
| `422` | Thân sai định dạng hay có khóa lạ |
| `502` / `503` | Keycloak từ chối hay không kết nối được; chưa cấu hình `LOGIN_POLICY_CLIENT_SECRET` (`make env`, `make seed`); không ghi được nhật ký (vai trò trên Keycloak đã được trả lại) |

### Thương hiệu của bản cài: `/v1/workflow/branding`, `/v1/branding`

Chỉ quản trị org của tenant gốc chạy bản cài (`MORTISE_ORG_TENANT`) gọi được ba phương thức của
`/v1/workflow/branding`; trang "Thương hiệu" của giao diện gọi chúng ([ADR 0108](adr/0108-org-branding-page.md)). Thân
của `PUT` đúng [`contracts/branding.schema.json`](../contracts/branding.schema.json). Logo tải lên đi qua `/v1/files`
rồi ghi `"logo": "/brand/org-logo-<id>.png"` (hay `.webp`).

```bash
curl -fsS http://localhost:9080/v1/workflow/branding -H "Authorization: Bearer $ADMIN"
curl -fsS -X PUT http://localhost:9080/v1/workflow/branding -H "Authorization: Bearer $ADMIN" \
  -H 'Content-Type: application/json' -d '{"name":"Tỉnh Thanh Lam","short_name":"Thanh Lam","color":"indigo"}'
curl -fsS -X DELETE http://localhost:9080/v1/workflow/branding -H "Authorization: Bearer $ADMIN"
```

Màu, logo, khẩu hiệu trên trang đăng nhập đổi ngay; tên org trên trang đăng nhập đổi ở lần `make seed` sau.

| Mã trả về | Khi nào |
|---|---|
| `200` | Đọc, lưu hay bỏ thành công |
| `403` | Người gọi không phải quản trị org của tenant gốc chạy bản cài |
| `422` | Thân sai hợp đồng; chữ trắng trên nút chính dưới 4,5:1; logo tải lên không có, chưa quét sạch, không phải PNG hay WebP, quá 512 KB, của tenant khác hay do người khác tải lên (trừ logo đang dùng) |
| `503` | Không kết nối được CSDL; bản cài chưa đặt `MORTISE_ORG_TENANT` |

Hai đường không cần token, chỉ `GET`, cho trang chào và trang đăng nhập: `/v1/branding` trả thương hiệu đã chỉnh (404
khi chưa có, giao diện khi đó đọc `/branding.json`; bản ghi thiếu `role_labels` thì nhận `role_labels` của tệp), `/v1/branding/login.css` trả biến màu cho theme Keycloak (trống
khi chưa có). Logo tải lên mở ở `/brand/org-logo-<id>.png` không cần token, chỉ khi đang là logo của bản cài.

### Thiết kế quy trình: `/v1/workflow/process-designs`

Chỉ quản trị org (`tenant_admin` của tenant gốc) gọi được ([ADR 0102](adr/0102-process-designer.md)). Trang "Thiết
kế quy trình" của giao diện gọi các đường dẫn này. Thân là danh sách bước (`ProcessDesign` trong
`contracts/workflow-api.openapi.json`), không phải XML: workflow-api sinh BPMN, kiểm rồi deploy.

```bash
curl -fsS http://localhost:9080/v1/workflow/process-designs -H "Authorization: Bearer $ADMIN"
curl -fsS http://localhost:9080/v1/workflow/process-designs/supply-request -H "Authorization: Bearer $ADMIN" > view.json
# Sửa danh sách bước trong view.json, rồi gửi kèm phiên bản đã đọc:
jq '{version, design}' view.json | curl -fsS -X PUT http://localhost:9080/v1/workflow/process-designs/supply-request \
  -H "Authorization: Bearer $ADMIN" -H 'Content-Type: application/json' -d @-
curl -fsS -X POST http://localhost:9080/v1/workflow/process-designs/supply-request/restore \
  -H "Authorization: Bearer $ADMIN" -H 'Content-Type: application/json' -d '{"version": 4}'
```

| Mã trả về | Khi nào |
|---|---|
| `200` | Đã deploy cho các đơn vị trong `tenants`, hay không có gì đổi (`changed: false`) |
| `400` | Danh sách sai luật: vai trò ngoài danh sách, bước quyết định cho người lập tự duyệt, nhánh rẽ sau bước người làm, mã trùng, bước đã có đổi trường hay nút quyết định, bước theo bảng phân cấp thiếu vai trò mặc định, bước mới mang lại mã của một bước đã bỏ |
| `403` | Người gọi không phải quản trị org |
| `404` | Tenant gốc không có quy trình này |
| `409` | Phiên bản đã đổi từ lúc mở; quy trình chỉ xem được; trả về bản của gói khi mọi đơn vị đang dùng bản đó |
| `422` | Thân sai định dạng, có khóa lạ, hay chữ chứa biểu thức `${` |
| `502` / `503` | Flowable từ chối hay không kết nối được (lỗi giữa chừng ghi rõ đơn vị đã nhận; gửi lại để deploy cho phần còn lại); không đọc, ghi được CSDL |

### Tài khoản của đơn vị: `/v1/workflow/users`

Chỉ người có `tenant_admin` gọi được, và chỉ với tài khoản của đơn vị trong token của mình
([ADR 0097](adr/0097-unit-user-admin.md)). Trang "Người dùng" của giao diện gọi các đường dẫn này.

```bash
ADMIN=$(curl -fsS http://localhost:9080/auth/realms/mortise/protocol/openid-connect/token \
  -d grant_type=password -d client_id=mortise-test -d username=admin.a \
  -d "password=$DEMO_USER_PASSWORD" | jq -r .access_token)
curl -fsS "http://localhost:9080/v1/workflow/users?q=user&role=manager&enabled=true&first=0&max=50" \
  -H "Authorization: Bearer $ADMIN"
curl -fsS -X POST http://localhost:9080/v1/workflow/users -H "Authorization: Bearer $ADMIN" \
  -H 'Content-Type: application/json' -d '{"username":"user.a2","display_name":"Cán bộ A2","roles":["manager"]}'
curl -fsS -X PUT "http://localhost:9080/v1/workflow/users/$SUB/roles" -H "Authorization: Bearer $ADMIN" \
  -H 'Content-Type: application/json' -d '{"roles":["user","manager"],"otp_required":false}'
curl -fsS -X PUT "http://localhost:9080/v1/workflow/users/$SUB/enabled" -H "Authorization: Bearer $ADMIN" \
  -H 'Content-Type: application/json' -d '{"enabled":false}'
curl -fsS -X POST "http://localhost:9080/v1/workflow/users/$SUB/password" -H "Authorization: Bearer $ADMIN"
```

`POST /users` và `POST /users/{sub}/password` trả `password`: mật khẩu tạm, chỉ một lần, phải đổi ở lần đăng nhập
đầu. `roles` chỉ nhận `manager`, `tenant_admin` và `rollup_reader` (đơn vị có đơn vị con); `user` luôn có. Khóa và
đặt mật khẩu tạm đóng mọi phiên đang mở của tài khoản. Danh bạ đọc được qua GraphQL bằng mọi vai trò, trong đơn vị của
token: `core_users` (không có email); nhật ký `core_user_admin_changes` cho `tenant_admin`.

| Mã trả về | Khi nào |
|---|---|
| `200` / `201` | Đã sửa (hay đã đúng như yêu cầu, không ghi nhật ký) / đã tạo |
| `400` | Tên đăng nhập, tên hiển thị hay email sai dạng |
| `403` | Người gọi không có `tenant_admin`; sửa chính mình; vai trò ngoài danh sách cho phép |
| `404` | Tài khoản không có hay không thuộc đơn vị của người gọi (cùng một lời) |
| `409` | Tên đăng nhập hay email đã có |
| `422` | Thân sai định dạng hay có khóa lạ (ví dụ `tenant`) |
| `502` / `503` | Keycloak từ chối hay không kết nối được; chưa cấu hình `USER_ADMIN_CLIENT_SECRET` (`make env`, `make up`, `make seed`); không ghi được nhật ký (thay đổi trên Keycloak đã được trả lại) |

### Kiểm nhật ký và niêm phong: `/v1/workflow/audit/verify`, `/v1/workflow/cases/{id}/seal-check`

Hai đường dẫn của trang "Nhật ký thay đổi" và khung "Niêm phong" ([ADR 0089](adr/0089-audit-log-screen-and-verification.md)).
`audit/verify` chỉ cho `tenant_admin`: kiểm chuỗi băm như `make audit-verify`, trả `intact`, `rows` (số dòng của đơn vị
còn trong CSDL) và `first` (dòng hỏng đầu tiên; `id` rỗng khi dòng đó của đơn vị khác). `seal-check` cho người lập hồ
sơ: dựng lại hồ sơ từ Flowable như `make seal-verify`, trả `intact`, `hash`, `problems`.

```bash
curl -fsS http://localhost:9080/v1/workflow/audit/verify -H "Authorization: Bearer $ADMIN"
curl -fsS http://localhost:9080/v1/workflow/cases/$CASE/seal-check -H "Authorization: Bearer $USER"
```

| Mã trả về | Khi nào |
|---|---|
| `403` | `audit/verify`: người gọi không có `tenant_admin` |
| `404` | `seal-check`: hồ sơ không có, của đơn vị khác hay không do người gọi lập (cùng một lời) |
| `409` | `seal-check`: hồ sơ chưa được niêm phong |
| `502` / `503` | Flowable lỗi; không đọc được CSDL, hay lần kiểm quá hạn chờ của kết nối |

Dòng nhật ký đọc qua GraphQL với vai trò `tenant_admin`: `core_audit_entries`, chỉ dòng của đơn vị trong token.

### Cài đặt thông báo: `/v1/workflow/notification-settings`, `/v1/workflow/push-subscriptions`

Mỗi người dùng đọc, đổi kênh nhận thông báo của chính mình ([ADR 0085](adr/0085-email-and-web-push-notifications.md)).
`GET` trả email (`available`: bản cài có SMTP, `address`: địa chỉ đã xác minh trong token, `enabled`) và đẩy (`key`:
khóa công khai VAPID, `subscribed`: địa chỉ đẩy gửi ở `?endpoint=` đang nhận thông báo của người gọi). `PUT` với
`{"email": false}` tắt email; bật khi tài khoản không có email đã xác minh nhận `409`. `PUT /push-subscriptions` nhận
đúng `PushSubscription.toJSON()` của trình duyệt; địa chỉ đẩy không thuộc `PUSH_HOSTS` nhận `400`. `DELETE` với
`{"endpoint": ...}` gỡ đăng ký.

```bash
curl -fsS -X PUT http://localhost:9080/v1/workflow/notification-settings -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"email":false}'
```

## Thiết lập lần đầu: `/v1/setup`

Chỉ bản cài theo mẫu `blank` đang chờ thiết lập nhận các đường này; không cần token, nhưng đòi mã thiết lập dùng một
lần mà `make install PRESET=blank` hay `make setup-code` in ra ([ADR 0109](adr/0109-first-run-setup.md)). Trang
`/setup` của giao diện gọi chúng. Cổng giới hạn 30 lần mỗi phút theo địa chỉ.

```bash
curl -sS http://localhost:9080/v1/setup
curl -sS -X POST http://localhost:9080/v1/setup/code -H 'Content-Type: application/json' -d "{\"code\":\"$CODE\"}"
curl -sS -X POST http://localhost:9080/v1/setup/complete -H 'Content-Type: application/json' -d "{
  \"code\": \"$CODE\", \"org_name\": \"Công ty Điện lạnh Bắc Hà\", \"apps\": [\"supplies-commune\"],
  \"admin\": {\"username\": \"admin.bacha\", \"display_name\": \"Quản trị Bắc Hà\"}}"
```

`/code` trả gói đã cài (`apps`) khi mã đúng. `/complete` đặt tên tenant gốc, bật đúng các gói trong `apps` (gói khác
tắt), tạo quản trị org (`tenant_admin`) và trả `password`: mật khẩu tạm, chỉ một lần, phải đổi ở lần đăng nhập đầu.
Tài khoản tạo ở trạng thái tắt và chỉ bật sau khi CSDL ghi xong; `user.enabled` là `false` khi bước bật lỗi, người vận
hành bật tay trên trang quản trị Keycloak. `GET /v1/setup` chỉ trả `{"state": "open"}`, không lộ hạn hay số lần sai.

| Mã trả về | Khi nào |
|---|---|
| `200` / `201` | Đang chờ thiết lập, mã đúng / đã thiết lập xong |
| `400` | Tên org, tên đăng nhập hay email sai dạng; gói không có hay thiếu gói nó cần (không tốn lượt) |
| `403` | Mã sai (báo số lần còn trước khi tạm khóa); mã hết hạn: `make setup-code` cấp mã mới |
| `404` | Bản cài không có bước thiết lập |
| `409` | Một lần hoàn tất khác đang chạy; tên đăng nhập đã có (không tốn lượt) |
| `410` | Đã thiết lập xong: trang khóa vĩnh viễn |
| `422` | Thân sai định dạng hay có khóa lạ |
| `429` | Tạm khóa vì sai nhiều lần (cứ 10 lần sai khóa 1, 2, 4... phút, trần 30 phút; báo số phút còn, kể cả mã đúng cũng chờ); quá 30 lần mỗi phút từ một địa chỉ (cổng) |

## Tài khoản demo: `/v1/demo-accounts`

Chỉ bản cài đặt `MORTISE_DEMO_PIN` (4 chữ số) trong `.env` mở danh sách này, hay bản cài chỉ chạy trên máy này (URL
công khai là localhost hay `*.localhost`, `MORTISE_BIND` là địa chỉ loopback) thì mở không cần mã. Không cần token,
khung "Tài khoản demo" của trang đăng nhập gọi nó ([ADR 0113](adr/0113-demo-account-list-behind-pin.md)). `GET` trả
`enabled` (bật hay tắt, trả cả khi tắt) và `pin` (có phải nhập mã không). `POST` với mã đúng (bản cài cục bộ: thân
`{}`) trả `password` (mật khẩu chung của tài khoản demo), `accounts`: tên đăng
nhập, đơn vị (`unit`), đơn vị gốc hay không (`root`), vai trò cao nhất (`role`), có phải nhập OTP (`otp`), và
`role_labels`: tên gọi bốn vai trò theo thương hiệu của org ([ADR 0117](adr/0117-role-labels-per-org.md)). Bản cài có
`MORTISE_ORG_TENANT` chỉ liệt kê tài khoản của org đó và các đơn vị con. Phản hồi không được lưu đệm. Cổng giới hạn lần nhập mã (`POST`) 20 lần mỗi phút theo địa chỉ.

```bash
curl -sS http://localhost:9080/v1/demo-accounts
curl -sS -X POST http://localhost:9080/v1/demo-accounts -H 'Content-Type: application/json' -d "{\"pin\":\"$PIN\"}"
```

| Mã trả về | Khi nào |
|---|---|
| `200` | Mã đúng, hay bản cài cục bộ không đặt mã |
| `403` | Mã sai (báo số lần còn trước khi tạm khóa), hay thiếu mã ở bản cài có mã (không tốn lượt) |
| `404` | Bản cài không đặt mã PIN |
| `422` | Thân sai định dạng: mã không đúng 4 chữ số (không tốn lượt) |
| `429` | Tạm khóa vì sai nhiều lần (cứ 5 lần sai khóa 1, 2, 4... phút, trần 30 phút, chung cho cả bản cài; kể cả mã đúng cũng chờ); quá 20 lần mỗi phút từ một địa chỉ (cổng) |
| `502` / `503` | Không đọc được Keycloak hay CSDL |

`POST /v1/demo-accounts/otp` trả `code`, mã OTP hiện tại của khóa chung `DEMO_OTP_SECRET`, để trang nhập OTP của tài
khoản demo điền sẵn. Thân ghi `username`, tên đăng nhập đang ở trang OTP; chỉ tài khoản demo đang bật (`make seed` tạo)
còn khóa OTP chung mà seed gắn mới nhận mã, tài khoản khác (tạo trên trang "Người dùng", hay demo đã cài lại OTP) nhận
404 và nhập mã từ ứng dụng OTP. Bản cài có mã PIN đòi thêm `"pin": "<mã>"` như danh sách; lần sai tính chung một bộ đếm
khóa tạm với danh sách, và tên chỉ được kiểm sau khi qua mã PIN. Bản cài chỉ chạy trên máy này không đặt mã thì không
cần mã. Phản hồi không được lưu đệm.

```bash
curl -sS -X POST http://localhost:9080/v1/demo-accounts/otp -H 'Content-Type: application/json' \
  -d "{\"pin\":\"$PIN\",\"username\":\"manager.a\"}"
```

| Mã trả về | Khi nào |
|---|---|
| `200` | Tài khoản demo còn khóa OTP chung, kèm mã PIN đúng hay ở bản cài cục bộ không đặt mã |
| `403` | Mã sai (tốn một lượt chung với danh sách), hay thiếu mã ở bản cài có mã (không tốn lượt) |
| `404` | Bản cài không đặt mã PIN và không chạy riêng trên máy này, thiếu `DEMO_OTP_SECRET`, thiếu `username`, hay tài khoản không dùng khóa OTP chung (không tốn lượt) |
| `422` | Mã không đúng 4 chữ số, `username` dài quá 255 ký tự (không tốn lượt) |
| `429` | Đang tạm khóa vì sai nhiều lần, chung với danh sách; quá 20 lần mỗi phút từ một địa chỉ (cổng) |
| `502` / `503` | Không đọc được Keycloak |

## Tệp: `/v1/files`

Hợp đồng đầy đủ: [`contracts/files-api.openapi.json`](../contracts/files-api.openapi.json). Lớp `files-api` đứng trước
SeaweedFS: gán tenant và người tải lên từ token, giới hạn cỡ (mặc định 20 MB, đổi bằng `FILES_MAX_BYTES`), quét mã
độc bằng ClamAV trước khi lưu, ghi tên, cỡ, băm SHA-256 vào bảng `core.files`. SeaweedFS và ClamAV không có đường vào
từ bên ngoài.

| Phương thức | Đường dẫn | Việc |
|---|---|---|
| `POST` | `/v1/files?name=<tên tệp>` | Tải lên; thân là nội dung tệp nguyên văn, `Content-Type` là kiểu của tệp |
| `GET` | `/v1/files/{id}` | Thông tin tệp: tên, kiểu, cỡ, băm, người tải, trạng thái, thời điểm |
| `GET` | `/v1/files/{id}/content` | Tải xuống; luôn là tệp đính kèm, trình duyệt không mở hay chạy nội dung |

```bash
curl -fsS -X POST "http://localhost:9080/v1/files?name=bien-ban.pdf" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/pdf' --data-binary @bien-ban.pdf
```

| Mã trả về | Khi nào |
|---|---|
| `201` / `200` | Tải lên / đọc thành công |
| `400` | Tên tệp không dùng được (rỗng sau khi bỏ phần thư mục, dài quá 255 ký tự) hoặc tệp rỗng |
| `401` | Thiếu hoặc sai token |
| `403` | Tài khoản không thuộc đúng một tenant, hoặc tenant chưa có trong `core.tenants` |
| `404` | Tệp không tồn tại hoặc thuộc tenant khác (không tiết lộ là tồn tại); nội dung tệp không còn trong kho |
| `413` | Tệp lớn quá giới hạn |
| `422` | Tệp chứa mã độc, hoặc vượt giới hạn quét nên không kiểm hết được (lý do nêu tên mẫu, tệp không được lưu); thiếu tham số `name`; `id` không phải UUID |
| `429` | Vượt giới hạn 120 yêu cầu mỗi phút cho mỗi token |
| `503` | Không kết nối được CSDL, SeaweedFS hay ClamAV; tệp chưa quét được thì không được nhận |

Trạng thái tệp: `clean` là đã quét trước khi lưu, không thấy mã độc; `unscanned` là tệp tải lên trước khi có bước
quét. Quét chỉ bắt mã độc đã có mẫu; giới hạn ở [ADR 0010](adr/0010-upload-malware-scan.md).

## Kho dữ liệu: `/v1/lake`

Hợp đồng đầy đủ: [`contracts/lake-api.openapi.json`](../contracts/lake-api.openapi.json). `lake-api` đọc bảng tổng hợp
và dòng gốc đã lưu trữ từ tệp Parquet của kho lạnh, chỉ đọc, theo tenant trong token
([ADR 0095](adr/0095-lakehouse-aggregates-and-cold-reader.md)). Không nhận câu SQL, không có tham số chọn tenant.

| Phương thức | Đường dẫn | Việc |
|---|---|---|
| `GET` | `/v1/lake/catalog` | Bảng tổng hợp người gọi đọc được, đơn vị con (khi có `rollup_reader`), có đọc được dòng gốc không |
| `GET` | `/v1/lake/aggregates/{bảng}` | Dòng của `readings_daily`, `closed_monthly` hay `audit_daily`; `scope=own` (mặc định) hay `children`, `from`, `to` (ngày, mặc định 365 ngày tới hôm nay); tối đa 5000 dòng, `truncated` báo bị cắt |
| `GET` | `/v1/lake/archive/sources` | Nguồn có dòng gốc đã lưu trữ: `readings`, `closed:<gói>/<bảng>`; chỉ `tenant_admin` |
| `GET` | `/v1/lake/archive/rows` | Một trang dòng gốc của đơn vị mình (`source`, `page`, `size` 1–100), mỗi dòng có `row_hash` và `row_ok`; chỉ `tenant_admin` |
| `GET` | `/v1/lake/archive/files/{id}/check` | Đọc lại một tệp đã lưu trữ có dòng của đơn vị, so SHA-256 và băm từng dòng; chỉ `tenant_admin` |

```bash
curl -fsS "http://localhost:9080/v1/lake/aggregates/readings_daily?from=2026-11-01&to=2026-11-30" \
  -H "Authorization: Bearer $TOKEN"
curl -fsS "http://localhost:9080/v1/lake/aggregates/closed_monthly?scope=children" -H "Authorization: Bearer $LEADER"
```

| Mã trả về | Khi nào |
|---|---|
| `400` | `scope` hay `source` sai dạng, `from` sau `to` |
| `401` | Thiếu hoặc sai token |
| `403` | `scope=children` mà không có `rollup_reader`; `audit_daily` hay dòng gốc mà không có `tenant_admin` |
| `404` | Bảng tổng hợp không có; tệp không có hay không có dòng của đơn vị (cùng một lời) |
| `503` | Không đọc được CSDL hay tệp trong kho lạnh |
| `429` | Vượt giới hạn 120 yêu cầu mỗi phút cho mỗi token |

Nguồn có dòng riêng (`core.audit_concealed`) trả `row: null`: thấy khóa, thời điểm, băm và kết quả kiểm, không thấy nội
dung.

## Dữ liệu thiết bị: `/v1/context`

Hợp đồng đầy đủ: [`contracts/context-api.openapi.json`](../contracts/context-api.openapi.json). Lớp `context-api` đứng
trước Scorpio (broker NGSI-LD, [ADR 0012](adr/0012-device-context-ngsi-ld.md)): chỉ đọc, chỉ thấy thiết bị của tenant
trong token. Header `NGSILD-Tenant` người gọi gửi bị bỏ qua.

| Phương thức | Đường dẫn | Việc |
|---|---|---|
| `GET` | `/v1/context/entities` | Entity của tenant mình; tham số NGSI-LD `type`, `id`, `idPattern`, `attrs`, `q`, `limit` (1–1000), `offset` |
| `GET` | `/v1/context/entities/{id}` | Một entity theo mã, dạng `urn:ngsi-ld:<loại>:<mã>` |
| `GET` | `/v1/context/temporal/entities/{id}` | Lịch sử số đo của một entity theo API temporal của NGSI-LD; bắt buộc `attrs` (tên số đo) và `lastN` (1–1000 lần đo gần nhất) |

```bash
curl -fsS "http://localhost:9080/v1/context/entities?type=Device" -H "Authorization: Bearer $TOKEN"
```

Phản hồi là entity NGSI-LD dạng JSON rút gọn theo ngữ cảnh lõi, ví dụ
`{"id": "urn:ngsi-ld:Device:kho-01", "type": "Device", "humidity": {"type": "Property", "value": 78, "observedAt": "..."}}`.
Tenant chưa có thiết bị nào gửi số đo thì danh sách rỗng.

Lịch sử trả mỗi số đo thành danh sách lần đo (`value`, `observedAt`), mới nhất trước; chỉ có một lần đo thì là một
đối tượng. Scorpio đưa lần đo vào lịch sử sau khi đã ghi, nên lần đo vừa gửi có thể chưa có ngay (ADR 0018).

```bash
curl -fsS "http://localhost:9080/v1/context/temporal/entities/urn:ngsi-ld:Device:archive-01?attrs=humidity&lastN=20" \
  -H "Authorization: Bearer $TOKEN"
```

| Mã trả về | Khi nào |
|---|---|
| `200` | Đọc thành công |
| `400` | Tham số ngoài danh sách, lặp lại, dài quá 300 ký tự, `limit` ngoài khoảng, lịch sử thiếu `attrs` hay `lastN`, `offset` không phải số, mã entity sai dạng, hoặc truy vấn `q` Scorpio không nhận |
| `401` | Thiếu hoặc sai token |
| `403` | Tài khoản không thuộc đúng một tenant, hoặc mã tenant không đúng dạng slug |
| `404` | Entity không có trong tenant mình, hoặc số đo chưa có lần đo nào |
| `429` | Vượt giới hạn 300 yêu cầu mỗi phút cho mỗi token |
| `502` / `503` | Kho dữ liệu thiết bị báo lỗi (chi tiết chỉ ghi vào log) / không kết nối được |

### Thiết bị gửi số đo qua MQTT

Thiết bị không gọi `/v1/context`; nó gửi tin MQTT vào chủ đề `mortise/<tenant>/<thiết bị>` bằng tài khoản
`<tenant>.<thiết bị>` do `make device-add` cấp. Nội dung theo
[`contracts/device-message.schema.json`](../contracts/device-message.schema.json):

```json
{"observedAt": "2026-11-17T10:00:00Z", "measurements": {"temperature": 24.1, "humidity": 71}}
```

Mỗi số đo thành một thuộc tính của entity `urn:ngsi-ld:Device:<thiết bị>` trong tenant của chủ đề, đọc lại qua
`/v1/context`. Tin sai dạng hay gửi vào chủ đề của tenant khác bị bỏ, thiết bị không nhận lỗi.
