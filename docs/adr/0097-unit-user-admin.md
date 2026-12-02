<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0097. Quản trị đơn vị quản lý tài khoản của đơn vị mình; danh bạ người dùng core.users

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01
- Bổ sung: [ADR 0074](0074-general-office-packages.md) (danh bạ cho bảng tin)

## Bối cảnh

Tới bản ghi này, tạo tài khoản, gán vai trò, khóa người đã nghỉ chỉ làm được trên trang quản trị Keycloak, chỉ mở trong
máy chủ. Quản trị đơn vị (`tenant_admin`) phải nhờ người vận hành cho việc hằng ngày của đơn vị mình. Gói cũng không
có danh bạ: bảng tin chỉ biết ai đã xác nhận đọc, không biết ai chưa ([ADR 0074](0074-general-office-packages.md)),
gói giao việc không giao được cho một người cụ thể.

Ràng buộc:

- Trình duyệt không được cầm khóa quản trị Keycloak; tài khoản `tenant_admin` không có quyền quản trị Keycloak.
- Mỗi tài khoản thuộc đúng một tenant: group cấp cao nhất cùng tên tenant, thành claim `tenant` của token
  ([ADR 0011](0011-approver-mfa.md)). Vai trò là vai trò realm (`user`, `manager`, `tenant_admin`, `rollup_reader`);
  `otp_required` là vai trò client của `mortise-web` mà `manager` gộp sẵn ([ADR 0040](0040-tenant-login-policy.md)).
- Gói chỉ đọc dữ liệu của lõi qua Hasura, lọc theo tenant trong token.

Chỗ đặt API đã xét:

| Lựa chọn | Đánh giá |
|---|---|
| workflow-api | Đã kiểm token sau cổng, đã có mẫu client Keycloak quyền ghi riêng của trang "Đăng nhập" ([ADR 0079](0079-login-policy-page.md)), vai trò CSDL `workflow_api` và cách ghi nhật ký có `mortise.actor`; route `/v1/workflow/*` đã có trên cổng |
| Dịch vụ mới | Thêm container, vai trò CSDL, route cổng và bộ kiểm token chỉ cho năm route |
| Hasura action gọi Keycloak | Vẫn cần một dịch vụ nhận action và giữ khóa |

## Quyết định

**Nơi chạy và khóa quản trị.** Năm route trong workflow-api (`core/workflow-api/app/user_routes.py`):

| Route | Việc |
|---|---|
| `GET /v1/workflow/users?q&role&enabled&first&max` | Một trang danh bạ của đơn vị người gọi, tổng số, `sub` của người gọi, vai trò gán được |
| `POST /v1/workflow/users` | Tạo tài khoản: tên đăng nhập, tên hiển thị, email (không bắt buộc), vai trò, cờ OTP riêng; trả mật khẩu tạm một lần |
| `PUT /v1/workflow/users/{sub}/roles` | Đặt vai trò và cờ OTP riêng |
| `PUT /v1/workflow/users/{sub}/enabled` | Khóa (đóng mọi phiên đang mở) hay mở lại |
| `POST /v1/workflow/users/{sub}/password` | Đặt mật khẩu tạm mới, đóng mọi phiên, trả mật khẩu một lần |

Ghi lên Keycloak bằng client riêng `mortise-user-admin` (`scripts/seed.sh`, secret `USER_ADMIN_CLIENT_SECRET` do
`make env` sinh) có `manage-users`, `view-users`, `query-users`, `query-groups`, `view-clients`, `query-clients` của
`realm-management`. Keycloak không có quyền hẹp hơn `manage-users` cho tạo tài khoản, gán vai trò, đặt mật khẩu; client
tách khỏi `mortise-workflow-api` (chỉ đọc) và `mortise-login-policy` để sự kiện quản trị của Keycloak ghi rõ trang nào
đã đổi. Vai trò realm lấy id từ `role-mappings/realm/available` của chính tài khoản, để không phải xin thêm `view-realm`;
`view-clients` để tìm `otp_required` của `mortise-web`. Thiếu secret thì route trả 503 kèm cách bật.

**Kiểm quyền, trước mọi lời gọi ghi lên Keycloak** (`user_rules.py`, hàm thuần):

1. Người gọi có vai trò `tenant_admin` và không phải tài khoản dịch vụ; không thì 403. Không đòi tenant gốc: quản trị
   xã quản lý tài khoản của xã.
2. Tài khoản bị sửa phải có và thuộc đúng một group, là tenant trong token người gọi (đọc từ Keycloak ngay lúc sửa).
   Tài khoản của đơn vị khác, tài khoản không có và tài khoản thuộc nhiều group nhận cùng 404 "Không tìm thấy tài khoản
   này trong đơn vị của bạn", để không dò được tài khoản của đơn vị khác.
3. Không sửa tài khoản của chính mình (403): không tự nâng quyền, không tự khóa, không tự đặt mật khẩu tạm.
4. Vai trò chỉ trong danh sách cho phép: `manager`, `tenant_admin`, và `rollup_reader` khi đơn vị có đơn vị con trong
   `core.tenants` ([ADR 0016](0016-parent-tenant-rollup.md)). `user` luôn có qua `default-roles-mortise`, gửi kèm
   cũng nhận, không gỡ được. Vai trò khác bị từ chối cả yêu cầu (403). Đổi vai trò chỉ thêm, gỡ trong danh sách đó;
   vai trò khác do người vận hành gán giữ nguyên. `otp_required` là cờ riêng (`otp_required: true`), gán thẳng lên tài
   khoản.
5. Thân yêu cầu không có trường tenant hay group (`extra="forbid"`, khóa lạ nhận 422): tài khoản mới luôn vào group của
   người gọi, không chuyển được tài khoản sang đơn vị khác.

**Mật khẩu tạm.** API quản trị của Keycloak không sinh mật khẩu; workflow-api sinh 14 ký tự bằng `secrets` (bỏ ký tự
dễ nhầm như `l`, `1`, `O`, `0`) rồi đặt với `temporary: true`, nên Keycloak thêm việc phải làm `UPDATE_PASSWORD` và
lần đăng nhập đầu phải đổi. Mật khẩu chỉ có trong phản hồi; không vào log, CSDL, nhật ký hay lời báo lỗi. Quên chép thì
đặt mật khẩu tạm mới.

**Tên hiển thị.** Tạo trên trang thì cả tên vào `firstName`, `lastName` để trống: tách họ, tên rồi ghép theo thứ tự
của claim `name` sẽ đảo tên tiếng Việt. Danh bạ ghép `firstName lastName`, trống thì dùng tên đăng nhập.

**Danh bạ `core.users`** (migration của lõi): `sub`, `tenant_id`, `username`, `display_name`, `roles` (vai trò realm
hiệu lực, như `realm_access.roles`), `otp_required`, `enabled`, `updated_at`. Không có email hay số điện thoại. Keycloak
vẫn là nguồn gốc; danh bạ là bản sao để đọc qua Hasura:

- Mỗi lần sửa trên trang, workflow-api đọc lại tài khoản từ Keycloak rồi ghi danh bạ và dòng nhật ký trong một giao dịch.
- `make users-sync` (`app/users_sync.py`, chạy trong container workflow-api) đọc mọi thành viên của mọi group cấp cao
  nhất và đặt danh bạ đúng bằng đó: dòng không đổi thì không ghi, tài khoản không còn trên Keycloak thì xóa dòng. `make
  seed` chạy lệnh này sau khi tạo tài khoản demo.
- Hasura: mọi vai trò (`user`, `manager`, `tenant_admin`, `rollup_reader`) đọc mọi cột của danh bạ, lọc theo tenant
  trong token. Người cùng đơn vị cần thấy tên và vai trò của nhau, như tên người nhận việc mà gói đã đóng dấu từ token
  (ADR 0094 không khai các cột đó là dữ liệu cá nhân cùng lý do); không có cột liên hệ nào để che.
- Danh sách trên trang đọc từ danh bạ (tìm, lọc, phân trang bằng SQL), không hỏi Keycloak từng người.

**Nhật ký.** Bảng `core.user_admin_changes`: đơn vị, `sub` và tên đăng nhập của người sửa, tài khoản bị sửa, việc
(`create`, `roles`, `enable`, `disable`, `reset_password`), trạng thái trước và sau (vai trò, cờ OTP, đang mở). Chỉ
thêm (trigger `core.audit_refuse`), gắn nhật ký thay đổi ([ADR 0009](0009-tamper-evident-audit-log.md)). Quản trị đơn vị đọc dòng của
đơn vị mình qua Hasura. Thứ tự: sửa trên Keycloak trước, ghi sau, như ADR 0079. Ghi lỗi thì trả Keycloak về như cũ
(tạo thì xóa tài khoản vừa tạo) và trả 503; mật khẩu không trả lại được, nên lần đặt mật khẩu ghi lỗi trả 503 không kèm
mật khẩu. Sửa được một phần rồi lỗi thì dòng ghi đúng điều đã đổi. Hai lần sửa cùng lúc chạy lần lượt bằng khóa trong
tiến trình.

**Giao diện.** Trang "Người dùng" (`/users`) trong nhóm "Chung" cho mọi người có `tenant_admin`: danh sách tìm theo
tên, lọc theo vai trò và trạng thái, phân trang 50 dòng; hộp "Tạo tài khoản"; hộp mật khẩu tạm có nút "Chép", chỉ
hiện một lần; hộp vai trò; xác nhận khóa, mở khóa, đặt mật khẩu tạm; nhật ký 20 lần sửa gần nhất. Dòng của chính
người xem ghi "Tài khoản của bạn", không có nút.

**Gói dùng danh bạ.** Bảng tin có view `app_bulletin.post_unread`: tài khoản đang mở của đơn vị trừ người đã xác nhận
một tin phải đọc; chi tiết tin có bảng "Chưa xác nhận" với tên người. Gói giao việc chưa dùng danh bạ để chọn người
nhận (việc tiếp theo).

## Hệ quả

- Quản trị đơn vị tạo, sửa, khóa tài khoản của đơn vị mình mà không cần người vận hành; trang quản trị Keycloak vẫn là
  chỗ của người vận hành cho việc ngoài danh sách (xóa tài khoản, xóa OTP hay Passkey khi mất thiết bị, vai trò khác).
- Sửa trên trang quản trị Keycloak hay bằng `kcadm` không qua workflow-api nên không có dòng nhật ký, và chỉ vào danh bạ ở
  lần `make users-sync` sau. Không có lịch tự đồng bộ.
- Danh bạ lấy vai trò hiệu lực; gỡ trên trang một vai trò mà tài khoản còn nhận qua group hay vai trò gộp thì danh bạ vẫn
  ghi vai trò đó.
- `manage-users` rộng hơn việc cần: ai lấy được `USER_ADMIN_CLIENT_SECRET` (đọc `.env`, chạy mã trong container
  workflow-api) sửa được mọi tài khoản của realm `mortise`. Mã chỉ ghi lên tài khoản đã qua kiểm ở trên, có kiểm thử.
  Quyền chi tiết của Keycloak có thể thu hẹp xuống group, chưa thử.
- Không xóa tài khoản trên trang: khóa giữ lịch sử và tên người trên dữ liệu cũ.
- Tài khoản tạo trên trang không có `lastName`; hồ sơ người dùng mặc định của Keycloak 26 có thể hỏi thêm ở lần đăng
  nhập đầu, cùng lúc đổi mật khẩu. Chưa kiểm trên lõi thật.
- Khóa trong tiến trình chỉ đủ khi chạy một bản workflow-api.
- Kiểm: `make test` (`test_user_rules.py`, `test_user_routes.py`: chỉ quản trị đơn vị, đơn vị khác nhận cùng 404 với
  tài khoản không có, không tự sửa mình, danh sách vai trò, mật khẩu không vào nhật ký, trả lại khi ghi lỗi),
  `make web-check` (`UsersParts.test.tsx`), `make smoke` (admin.a tạo tài khoản ở xa-a, gán người duyệt, khóa, không
  sửa được tài khoản của xa-b và vai trò của mình; danh bạ qua Hasura chỉ có người của đơn vị; xóa tài khoản thử bằng
  API quản trị Keycloak), `make e2e` (`users.spec.ts`).
