<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0073. Thông báo trong ứng dụng: workflow-api quét Flowable, ghi một dòng cho mỗi người nhận, giao diện nhận qua subscription

- Trạng thái: Chấp nhận
- Ngày: 2026-11-28
- Bổ sung bởi: [ADR 0085](0085-email-and-web-push-notifications.md) (email, Web Push, chọn kênh)

## Bối cảnh

Người duyệt chỉ biết có việc mới khi tự mở bảng việc; người lập chỉ biết hồ sơ đổi bước khi tự mở trang theo dõi hồ
sơ ([ADR 0032](0032-case-tracking-for-initiators.md)). Cần một chuông trên mọi gói: có việc mới cho mình, việc sắp
quá hạn, hồ sơ của mình sang bước mới hay kết thúc, mà không tải lại trang.

Ràng buộc:

- Lõi không biết nghiệp vụ. Câu chữ của thông báo do gói khai, như cờ niêm phong
  ([ADR 0053](0053-case-seals-and-timer-deadlines.md)).
- Người nhận đúng như người bảng việc hiện task cho: người được giao, hay người giữ vai trò của nhóm ứng viên trong
  tenant của task, hay người của tenant cha với bước phân cấp ([ADR 0029](0029-parent-completes-delegated-step.md)).
  Người lập hồ sơ ở bước bật người lập không tự duyệt không làm được bước đó.
- Người lập chỉ thấy tên bước và kết quả, không thấy ý kiến, quyết định hay ai xử lý (ADR 0032).
- Task không chỉ sinh ra khi có người gọi workflow-api: hẹn giờ của BPMN đưa hồ sơ sang bước sau (thời hạn công khai
  của gói xã), hạn của task tới gần mà không ai làm gì. iot-bridge mở hồ sơ qua workflow-api như người dùng.
- Quyền dữ liệu của Hasura lọc theo tenant trong token, khai trong tệp (AGENTS.md).

Các lựa chọn đã xét cho người nhận theo vai trò:

1. Lưu dòng gửi cho vai trò, để quyền Hasura so vai trò của dòng với vai trò trong token. Hasura chỉ nhận biến phiên
   dạng chuỗi theo cú pháp mảng của Postgres (`{a,b}`) cho toán tử `_in`; tài liệu JWT của Hasura ghi giá trị claim
   lấy theo đường dẫn phải là chuỗi, còn `realm_access.roles` là mảng JSON. Không thử được cách Hasura 2.51 đổi mảng
   đó mà không dựng lõi, và nếu claim bị từ chối thì mọi lời gọi GraphQL hỏng. Dòng dùng chung cho cả vai trò cũng
   cần thêm một bảng "ai đã đọc", trái với yêu cầu người nhận chỉ sửa `read_at` của dòng mình.
2. Ghi một dòng cho mỗi người nhận, workflow-api hỏi Keycloak ai giữ vai trò đó trong tenant. Cần một tài khoản dịch
   vụ chỉ đọc người dùng; quyền Hasura chỉ còn so `recipient` với `X-Hasura-User-Id`.
3. Nhớ vai trò của người dùng mỗi lần token của họ qua workflow-api. Người mới nhận vai trò chưa gọi lần nào thì
   không được báo, người bị thu vai trò vẫn nhận câu chữ của việc.

Các lựa chọn đã xét cho cách phát hiện sự việc:

1. Ghi ngay trong route lập hồ sơ và hoàn thành bước. Bỏ sót task do hẹn giờ tạo và việc sắp quá hạn.
2. Lắng nghe sự kiện của Flowable. Cần mã chạy trong Flowable hay đọc thẳng CSDL của nó; lõi chỉ gọi Flowable qua REST
   bằng tài khoản kỹ thuật ([ADR 0004](0004-workflow-access-control.md)).
3. Quét Flowable định kỳ trong workflow-api, và quét ngay sau khi lập hồ sơ hay hoàn thành bước.

## Quyết định

**Bảng.** `core.notifications`: tenant của người nhận, `recipient` (sub), loại (`task`, `due`, `step`, `ended`), quy
trình, mã hồ sơ, mã việc, câu, `event_key` duy nhất, lúc tạo, `read_at`. Hasura: vai trò `user` đọc và đếm dòng có
`tenant_id` bằng tenant trong token và `recipient` bằng sub; chỉ sửa được `read_at` của chính các dòng đó; không ai
thêm hay xóa qua GraphQL. Trigger bỏ giá trị trình duyệt gửi, đặt `read_at` một lần bằng giờ máy chủ và từ chối sửa
cột khác. Bảng gắn nhật ký thay đổi ([ADR 0009](0009-tamper-evident-audit-log.md)) vì người dùng đổi `read_at`.

**Người nhận: lựa chọn 2.** Client Keycloak `mortise-workflow-api` (client credentials, `make seed` tạo, secret
`WORKFLOW_CLIENT_SECRET` trong `.env`) chỉ có `view-users` và `query-groups` của `realm-management`, bỏ vai trò mặc
định như tài khoản của iot-bridge ([ADR 0017](0017-service-account-for-tenant.md)). workflow-api đọc thành viên
đang bật của group cùng tên tenant và vai trò realm hiệu lực của từng người (gộp vai trò của group và vai trò gộp), nhớ
60 giây. Nhóm `<tenant cha>/<vai trò>` chỉ tính khi bước đọc bảng phân cấp và tenant của hồ sơ còn là con của tenant
đó, như `delegation.py`; dòng mang tenant của người nhận. Task đã giao thì chỉ báo người được giao. Bước bật người lập
không tự duyệt bỏ người lập. Thiếu secret (bản cài có `.env` cũ) thì workflow-api vẫn chạy, ghi cảnh báo, chỉ không báo
theo vai trò.

**Phát hiện: lựa chọn 3.** Một luồng nền trong workflow-api, bật trong lifespan của ứng dụng, cứ
`NOTIFY_INTERVAL_SECONDS` (mặc định 10) lại hỏi Flowable task tạo sau mốc, hồ sơ kết thúc sau mốc và task có hạn
trong `NOTIFY_DUE_WITHIN_SECONDS` (mặc định một ngày) và đã qua nửa thời hạn (bước P1D không báo "Sắp đến hạn"
ngay lúc tạo, cùng lúc với "Việc mới"); route lập hồ sơ và hoàn thành bước đánh thức luồng để quét ngay.
Mốc lùi hai phút mỗi lần hỏi để task ghi muộn không lọt; lần đầu sau khi khởi động chỉ nhìn lại
`NOTIFY_LOOKBACK_SECONDS` (mặc định một giờ), để bật tính năng không gửi thông báo cho mọi việc cũ. Mọi dòng có
`event_key` (ví dụ `task:<mã task>:<sub>`, `due:<mã task>:<hạn>:<sub>`), ghi bằng `ON CONFLICT DO NOTHING`: quét
trùng, nhiều bản workflow-api hay khởi động lại không gửi hai lần. Ghi lỗi thì giữ mốc để lần sau thử lại. Kết quả của
Flowable được lọc lại theo thời điểm, vì Flowable bỏ qua im lặng khóa lọc nó không biết.

**Người lập.** Khi task mới thuộc hồ sơ đã qua một bước trước (task khác hay bước chờ), người lập nhận loại `step`;
task đầu tiên ngay sau khi lập thì không, vì người lập vừa tự gửi. Hồ sơ tới sự kiện kết thúc thì nhận `ended`; hồ sơ
bị xóa giữa chừng thì không. Câu chỉ lấy từ BPMN, không từ biến của hồ sơ. Người lập phải là thành viên của group
tenant, nên tài khoản dịch vụ không nhận gì. Hồ sơ do luật ngưỡng của iot-bridge mở đi qua cùng đường: người giữ vai
trò của bước nhận việc mới.

**Câu chữ.** Gói khai trong BPMN: `mortise:notify` trên userTask là câu cho người làm bước, trên endEvent là câu cho
người lập khi hồ sơ kết thúc ở đó; `mortise:notify-initiator` trên userTask là câu cho người lập khi hồ sơ sang bước
đó. Thiếu thì dùng câu mặc định ghép từ tên nút ("Việc mới: ...", "Sắp đến hạn: ...", "Hồ sơ của bạn đã sang bước:
...", "Hồ sơ của bạn đã kết thúc: ..."). `make check-fast` đọc câu bằng chính mã của workflow-api và từ chối câu rỗng
hay dài quá 300 ký tự. Không khai trong `workflows/*.yaml`: tệp đó nằm ở bảng của Tầng 2, mà lõi không đọc lược đồ
`platform`.

**Kênh thời gian thực.** Giao diện mở một websocket tới `/v1/graphql` theo giao thức `graphql-transport-ws` của
Hasura, giữ hai subscription (20 dòng gần nhất, số chưa đọc). Trình duyệt không gửi được header khi mở websocket,
nên token đi trong `connection_init` và Hasura tự kiểm JWT; Hasura đóng kết nối khi token hết hạn, giao diện nối lại
bằng token mới. APISIX có route `graphql-ws` chỉ khớp yêu cầu nâng cấp websocket, không qua bộ kiểm token của cổng,
giới hạn theo địa chỉ; GET và POST thường vẫn qua route `graphql` và nhận 401 khi thiếu token. CSP giữ
`connect-src 'self'` không đổi: theo CSP Level 3, `'self'` khớp `ws:` và `wss:` cùng máy và cổng với trang, nên không
phải ghi địa chỉ công khai của từng bản cài vào tệp tĩnh; chưa chạy thử trên trình duyệt, bài e2e mở websocket từ
trang của bản cài để kiểm. Bấm một dòng mở `/tasks/<mã việc>`, hay hồ sơ trên mục `cases` của
gói có quy trình đó, và đánh dấu đã đọc. Bổ sung 2026-12-03: thông báo việc mới, việc sắp đến hạn chưa đọc mà việc
không còn trong danh sách việc đang chờ người nhận (đã xong, người khác đã nhận) thì chuông tự đánh dấu đã đọc, sau
khi đọc lại danh sách việc kể từ lúc nhận thông báo; đọc danh sách lỗi thì không đánh dấu gì. Thông báo hồ sơ sang
bước, hồ sơ kết thúc giữ nguyên.

**Kế hoạch, chưa làm:** gửi email, đẩy lên điện thoại; xóa dòng cũ theo thời hạn giữ; người dùng tắt từng loại
thông báo.

## Hệ quả

- Người nhận thấy việc mới trong khoảng một chu kỳ quét, thường ngay sau lời gọi API; chưa đo độ trễ trên lõi chạy
  thật.
- workflow-api thêm một phụ thuộc lúc chạy vào API quản trị của Keycloak và một bí mật; Keycloak lỗi thì việc báo theo
  vai trò dừng (ghi log), quy trình vẫn chạy.
- Mỗi lần quét đọc mọi tenant ở Flowable, tới trần 2.000 task mỗi truy vấn như bảng việc. Bản cài lớn hơn cần đọc theo
  trang có mốc chặt hơn.
- Websocket không qua giới hạn theo token của cổng, chỉ giới hạn số lần mở kết nối theo địa chỉ; dữ liệu trong kết
  nối do Hasura giới hạn. Nhiều người sau một NAT chung hạn mức mở kết nối đó.
- Người lập không được báo khi hồ sơ vào một bước chờ hẹn giờ, chỉ khi có task mới hay kết thúc; dòng không mang tên
  hồ sơ, nên nhiều việc cùng bước có cùng một câu.
- Smoke và e2e để lại dòng chưa đọc trên chuông của tài khoản demo.
- Người được gán vai trò sau khi task tạo không nhận thông báo cho task đó, nhưng vẫn thấy nó trên bảng việc.
- Bảng `core.notifications` lớn dần và mỗi lần đánh dấu đã đọc thêm một dòng nhật ký.
- Bản cài có `.env` cũ chạy `make env` rồi `make seed` để bật thông báo theo vai trò.
