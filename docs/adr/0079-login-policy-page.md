<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0079. Quản trị org chọn cách đăng nhập của từng đơn vị trên giao diện: API trong workflow-api, tư vấn theo luật

- Trạng thái: Chấp nhận
- Ngày: 2026-11-29
- Sửa đổi bởi: [ADR 0116](0116-demo-one-province-two-communes.md) (từ 2026-12-04 bản cài chính quyền chỉ có một tenant
  gốc; smoke kiểm 403 bằng mã đơn vị không có)

## Bối cảnh

Cách đăng nhập của một tenant là hai vai trò client của `mortise-web` gán thẳng cho group của tenant:
`otp_required` bắt mọi người nhập OTP ([ADR 0040](0040-tenant-login-policy.md)), `passkey_allowed` cho đăng nhập bằng
Passkey ([ADR 0042](0042-passkey-login.md)). Tới bản ghi này chỉ người vận hành đổi được, bằng `make tenant-login` trên
máy chủ. Hai ADR đó để ngoài phạm vi việc quản trị tự đổi, vì tài khoản `tenant_admin` không có quyền quản trị
Keycloak và trình duyệt không được cầm khóa quản trị.

Quản trị org cũng cần biết nên chọn gì cho từng đơn vị và đổi lại được gì, mất gì, mà không phải đọc ADR.

Chỗ đặt API đã xét:

| Lựa chọn | Đánh giá |
|---|---|
| workflow-api | Đã kiểm token sau cổng, đã có client Keycloak theo client credentials (ADR 0073), vai trò CSDL `workflow_api` đọc `core.tenants` và ghi bảng chỉ thêm có `mortise.actor` (ADR 0053); route `/v1/workflow/*` đã có trên cổng |
| Dịch vụ mới | Thêm một container, một vai trò CSDL, một route cổng, một bộ kiểm token cho hai route |
| assistant | Tầng 2; ghi lên Keycloak từ đây đặt việc của lõi (định danh) vào dịch vụ trợ lý |
| Hasura action gọi Keycloak | Vẫn cần một dịch vụ nhận action và giữ khóa |

## Quyết định

**Nơi chạy và khóa quản trị.** Hai route mới trong workflow-api (`core/workflow-api/app/login_routes.py`), sau cổng ở
`/v1/workflow/login-policies`:

- `GET`: các đơn vị của org với cách đăng nhập hiện tại, số người duyệt, số đơn vị con, trạng thái đăng nhập của chính
  người gọi (đã cài OTP chưa, có mật khẩu không, phiên này có dùng Passkey không) và 50 lần đổi gần nhất của org.
- `POST /{tenant}`: thân `{otp: "all" | "approvers", passkey, confirm_self}`; cổng chỉ mở GET và POST cho route này.

Ghi lên Keycloak bằng client riêng `mortise-login-policy` (`scripts/seed.sh`, secret `LOGIN_POLICY_CLIENT_SECRET` do
`make env` sinh), có `manage-users`, `view-users`, `query-groups`, `view-clients`, `query-clients` của
`realm-management`. Keycloak không có quyền hẹp hơn `manage-users` cho việc gán vai trò lên group, nên client tách khỏi
`mortise-workflow-api` chỉ đọc: lần quét thông báo không cầm quyền ghi, và sự kiện quản trị của Keycloak ghi rõ client
nào đã đổi. Secret chỉ ở `.env` và biến môi trường của workflow-api; trình duyệt chỉ gửi access token của người dùng.
Thiếu secret thì route trả 503 kèm cách bật, phần còn lại của workflow-api chạy như cũ.

**Chỉ quản trị org, chỉ trong org của mình.** Kiểm theo thứ tự, trước mọi lời gọi Keycloak:

1. Người gọi có vai trò realm `tenant_admin` và không phải tài khoản dịch vụ; không thì 403.
2. Tenant của người gọi là tenant gốc, đọc từ `core.tenants` (không từ token): truy vấn đệ quy lấy tenant đó cùng mọi
   tenant con các cấp, chỉ khi `parent_id` của nó là NULL. Rỗng thì 403.
3. Tenant cần đổi nằm trong tập đó; không thì 403 với cùng một lời cho tenant của org khác và tenant không có, để
   không dò được tên đơn vị của org khác. Trên bản cài chính quyền, `tinh-khac` là tenant gốc riêng nên `admin.tinh`
   nhận 403.

**Không hạ được OTP của người duyệt.** API chỉ gán hay gỡ đúng hai vai trò trên group của tenant
(`login_admin.set_group_role`); không có hàm nào ghi lên người dùng hay vai trò gộp. `approvers` (mặc định) chỉ gỡ yêu
cầu chung của tenant: `manager` gộp `otp_required` và tài khoản được gán `otp_required` riêng vẫn nhập OTP (ADR 0011);
workflow-api vẫn tự kiểm `amr` của người duyệt như trước.

**Không tự khóa mình.** Mỗi tài khoản thuộc đúng một tenant, nên chỉ đổi tenant của chính người đổi mới đổi cách họ
đăng nhập. Ba trường hợp, xét bằng loại thông tin đăng nhập của họ trên Keycloak và `amr` của token
(`login_policy.self_risk`):

| Đổi | Điều xảy ra thật | Cách xử lý |
|---|---|---|
| Tắt Passkey khi tài khoản không có mật khẩu | Lần sau không còn cách đăng nhập nào; người duy nhất bật lại được trong org là chính họ | Chặn (409), xác nhận cũng không qua |
| Tắt Passkey khi phiên này đăng nhập bằng Passkey | Lần sau phải dùng mật khẩu mà họ có thể đã quên | Hỏi lại: 409 nếu thiếu `confirm_self` |
| Bắt OTP khi chưa cài OTP | Không khóa hẳn: lần đăng nhập sau Keycloak hiện trang cài OTP (ADR 0040). Không có điện thoại cài được ứng dụng OTP thì họ kẹt ở trang đó, chỉ người vận hành gỡ được | Hỏi lại: 409 nếu thiếu `confirm_self` |

Bắt OTP không bị chặn vì đó là lựa chọn đúng cho nhiều org và trang cài OTP là đường ra; phiên đang mở cũng không bị
cắt, nên người đổi còn thời gian đổi lại. Giao diện tính cùng điều kiện (`loginAdvice.changeWarnings`) để hiện cảnh báo
và ô "Tôi đã đọc" trước khi gửi; máy chủ vẫn kiểm lại.

**Nhật ký.** Bảng `core.login_policy_changes` (migration của lõi): đơn vị, tenant gốc của người đổi, `sub` và tên đăng
nhập của người đổi, OTP và Passkey trước, sau, thời điểm. Chỉ thêm (trigger `core.audit_refuse`), gắn nhật ký thay đổi
(ADR 0009) với người làm đặt qua `mortise.actor`. Quản trị org đọc dòng của org mình trong phản hồi của `GET`; không
vai trò Hasura nào đọc bảng. Thứ tự: đổi Keycloak trước, ghi dòng sau, vì giữ giao dịch CSDL mở trong lúc chờ Keycloak
là giữ khóa toàn cục của nhật ký và chặn mọi lần ghi khác. Ghi dòng lỗi thì trả vai trò trên Keycloak về như cũ và
trả 503; trả lại cũng lỗi thì ghi log lỗi và báo người vận hành. Đổi được một vai trò rồi lỗi ở vai trò thứ hai thì
dòng ghi đúng điều đã đổi, không ghi điều định đổi. Hai lần đổi cùng lúc chạy lần lượt bằng khóa trong tiến trình.

**Tư vấn theo luật.** `platform/web/src/loginAdvice.ts`, hàm thuần trên dữ liệu của một đơn vị; mỗi luật khớp trả lý
do, điều đổi lại và phần nó khuyên:

| Luật | Khớp khi | Khuyên |
|---|---|---|
| `approvers` | Đơn vị có người duyệt (vai trò `manager`, đếm qua client chỉ đọc của ADR 0073) | OTP mọi người |
| `protected-data` | Org đang bật gói khai `protected_data: true` trong `app.yaml` | OTP mọi người |
| `parent-unit` | Đơn vị có đơn vị con | OTP mọi người |
| `no-risk-signal` | Ba luật trên không khớp và đã biết số người duyệt | OTP chỉ người duyệt |
| `approvers-unknown` | Ba luật trên không khớp, chưa đọc được người duyệt | Giữ OTP như hiện tại |
| `passkey-secure` | Trang mở trong ngữ cảnh an toàn (HTTPS hay localhost) | Cho phép Passkey |
| `passkey-insecure` | Trang mở qua HTTP thường | Không cho Passkey |

Lời khuyên chỉ để đọc; máy chủ không dựa vào nó. `protected_data` là trường mới của `app.yaml`
(`contracts/app.schema.json`), bộ cài ghi vào `platform.apps`, quản trị org đọc qua `platform.apps_by_tenant`;
`facilities-commune` khai `true` vì hồ sơ nhà, đất của xã là tài sản công.

**Mô hình ngôn ngữ.** Bản này không gọi mô hình: trang chạy đủ khi không có mô hình. Diễn đạt lại lời tư vấn bằng mô
hình là kế hoạch; khi làm, mô hình chỉ được diễn đạt lại các luật đã khớp, không thêm luật hay đổi lựa chọn, và chỉ chạy
khi bật.

**Giao diện.** Trang "Đăng nhập" (`/login-policy`) trong nhóm "Chung" của thanh bên, chỉ hiện cho quản trị org như
trang "Ứng dụng" (ADR 0065): thẻ của từng đơn vị với cách đăng nhập hiện tại bằng chữ, hai nhóm lựa chọn OTP (mọi người,
chỉ người duyệt) và Passkey (cho phép, không), phần tư vấn, nút áp dụng mở hộp xác nhận, nhật ký đổi của org. Trên
điện thoại các phần xếp dọc.

## Hệ quả

- Quản trị org đổi được cách đăng nhập của đơn vị mà không cần người vận hành; `make tenant-login` vẫn chạy cho người
  vận hành và cho `make seed`.
- Đổi bằng `make tenant-login` hay trên trang quản trị Keycloak không qua workflow-api nên không có dòng trong
  `core.login_policy_changes`; trang vẫn hiện đúng chính sách hiện tại vì đọc từ Keycloak.
- `manage-users` rộng hơn việc cần làm: ai lấy được `LOGIN_POLICY_CLIENT_SECRET` (đọc `.env`, chạy mã trong container
  workflow-api) đổi được mật khẩu, vai trò thường của mọi tài khoản trong realm `mortise`. Mã của workflow-api chỉ gọi
  hai đường ghi role-mappings của group, có kiểm thử. Quyền chi tiết của Keycloak (fine-grained admin permissions) có
  thể thu hẹp xuống group, chưa thử.
- Khóa trong tiến trình chỉ đủ khi chạy một bản workflow-api, như khóa khởi tạo quy trình.
- Dòng nhật ký gắn với tenant gốc lúc đổi: đơn vị chuyển sang org khác thì dòng cũ vẫn ở org cũ.
- `GET` gọi Keycloak vài lần cho mỗi đơn vị (group, vai trò, người duyệt có nhớ 60 giây); org có rất nhiều đơn vị sẽ
  chậm. Chưa đo.
- Luật `passkey-*` xét trình duyệt của quản trị org, không xét địa chỉ mọi người dùng mở; bản cài phục vụ cả HTTP lẫn
  HTTPS thì lời khuyên theo địa chỉ quản trị đang mở.
- Gói cài trước migration thêm `protected_data` giữ `false` cho tới khi cài lại.
- Kiểm: `make test` (`test_login_policy.py`, `test_login_routes.py`: quyền, chỉ ghi group, nhật ký, trả lại khi ghi lỗi,
  hỏi lại và chặn), `make web-check` (`loginAdvice.test.ts`, `LoginPolicyParts.test.tsx`), `make smoke` (người không
  phải quản trị org và `admin.tinh` với `tinh-khac` nhận 403), `make e2e` (`login-policy.spec.ts`: cho phép Passkey ở
  `tinh-mau` qua trang, kiểm nhật ký và token mới của `leader.tinh`, trả lại trong `finally`). Chưa chạy trên lõi thật lúc viết bản ghi này.
- Không có tenant demo riêng cho bài e2e: bài đổi phần Passkey của `tinh-mau`, phần không bài nào khác dựa vào (bài OTP
  dùng `tinh-khac`, bài Passkey dùng `xa-c` và `xa-b`), và bật Passkey không đổi cách ai đăng nhập bằng mật khẩu, nên
  lỡ bài dừng trước khi trả lại thì các bài sau vẫn chạy. Đường đổi OTP chỉ có kiểm thử đơn vị và smoke (403), chưa có
  bài trên trình duyệt.
