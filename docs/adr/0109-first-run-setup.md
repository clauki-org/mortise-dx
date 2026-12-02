<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0109. Bản cài trắng thiết lập lần đầu trên trang /setup bằng mã dùng một lần

- Trạng thái: Chấp nhận
- Ngày: 2026-12-03
- Bổ sung: [ADR 0058](0058-two-installs-and-install-presets.md) (mẫu cài), [ADR 0097](0097-unit-user-admin.md) (tài
  khoản dịch vụ quản lý tài khoản)

## Bối cảnh

Dựng một org mới tới bản ghi này cần viết `presets/<mẫu>/preset.yaml`: tên tenant gốc, tài khoản, gói. Người vận
hành của một công ty nhỏ chỉ muốn chạy một lệnh rồi làm phần còn lại trên trình duyệt: đặt tên, chọn gói, tạo tài
khoản quản trị đầu tiên.

Ràng buộc:

- Trang làm việc đó mở trước khi có tài khoản nào, nên không đứng sau đăng nhập. Một trang không đăng nhập mà tạo được
  quản trị org là đường chiếm bản cài nếu để mở.
- Giao diện không chạy migration hay cài gói: cài gói cần quyền trên máy chủ (`make app-install`).
- Tài khoản tạo qua tài khoản dịch vụ đã có của trang "Người dùng" (`mortise-user-admin`,
  [ADR 0097](0097-unit-user-admin.md)); trình duyệt không cầm khóa quản trị Keycloak.
- Mã tenant là định danh cố định (tên group trên Keycloak, claim `tenant`); chỉ tên hiển thị đổi được.
- `make smoke` đăng nhập bằng tài khoản demo của lõi, nên bản cài nào cũng có chúng ([ADR 0058](0058-two-installs-and-install-presets.md)).

## Quyết định

**Mẫu cài `blank`.** `presets/blank/preset.yaml` có một tenant gốc mã `org` không tài khoản, không dữ liệu demo, cài
đúng sáu gói đã kiểm trên một tenant gốc như mẫu `dien-mat-troi` (`supplies-commune`, `field-ops`, `tasks`,
`bulletin`, `drive`, `correspondence`), cả sáu ở trạng thái tắt bằng khóa `apps` đã có
([ADR 0075](0075-preset-carries-org-ui-config.md)). Thương hiệu là bản trung tính "Bản cài mới". Hợp đồng
`contracts/preset.schema.json` thêm khóa `setup: true` và cho tenant không khai tài khoản; `scripts/preset.py check`
đòi mẫu có `setup` có đúng một tenant, không tài khoản. `make seed` tạo group Keycloak cho tenant của mẫu kể cả khi
không có tài khoản, và không ghi đè tên tenant gốc đã đặt trên `/setup`.

**Trạng thái trong CSDL, đóng là mặc định.** Bảng `core.setup_state` (một dòng) giữ tenant gốc, băm SHA-256 của mã,
hạn, số lần nhập sai, lúc hết khóa tạm, lúc xong. Không có dòng là bản cài không có bước thiết lập: mọi lời gọi bị từ chối, nên
bản cài đã có không mở gì khi nâng cấp. Dòng đã xong không sửa, không xóa được (trigger), nên chạy lại bộ cài hay
`make setup-code` không mở lại `/setup`. Bảng gắn nhật ký thay đổi ([ADR 0009](0009-tamper-evident-audit-log.md)): cấp mã, mỗi lần
sai, lần xong đều có dòng.

**Mã dùng một lần.** `scripts/setup-code.sh` (bộ cài gọi ở bước cuối của `make install PRESET=blank`; `make
setup-code` cấp lại) sinh 20 ký tự từ 31 chữ, số dễ đọc (khoảng 99 bit), in mã và địa chỉ `/setup` ra terminal, chỉ
ghi băm vào CSDL. Mặc định hết hạn sau 24 giờ (`SETUP_CODE_HOURS`). Cứ 10 lần sai (`SETUP_CODE_ATTEMPTS`) thì
`/setup` khóa tạm 1, 2, 4... phút, trần 30 phút; trong lúc khóa, kể cả mã đúng cũng nhận 429 và không tính thêm lần
sai; hết khóa thì chính mã đó lại dùng được. Không có khóa vĩnh viễn theo số lần sai: mã khoảng 99 bit nên khóa tạm
cộng giới hạn của cổng đã đủ chặn đoán mò, còn khóa vĩnh viễn thì cho người lạ chặn `/setup` bằng vài lần gửi mã sai,
lặp lại sau mỗi lần cấp mã. Cấp lại thì mã cũ hết dùng được, số lần sai và khóa tạm về 0.

**API.** Ba đường trong workflow-api, không token: `GET /v1/setup` (chỉ `open`, hay 404 khi không có bước này, 410 khi đã
xong; không lộ hạn, số lần sai hay khóa tạm), `POST /v1/setup/code` (kiểm mã, trả gói đã cài), `POST /v1/setup/complete`. Cổng mở đúng ba đường đó, không qua
bearer-token, giới hạn 30 lần mỗi phút theo địa chỉ; mọi đường khác dưới `/v1` vẫn đòi token. Vai trò CSDL
`workflow_api` không có quyền trên `core.setup_state` hay `platform.app_states`; nó chỉ gọi hàm SECURITY DEFINER tự kiểm
mã và trạng thái: `core.setup_status`, `core.setup_check`, `core.setup_begin`, `core.setup_finish` (lõi),
`platform.setup_apps`, `platform.setup_app_state` (Tầng 2, vì bảng gói thuộc lược đồ `platform` mà migration của lõi
chạy trước).

**Hoàn tất là một giao dịch.** Thứ tự: kiểm dữ liệu gửi lên (không tốn lượt); `core.setup_check` tự commit, lần sai
được tính ngay; mở giao dịch, `core.setup_begin` giữ dòng trạng thái bằng `FOR UPDATE NOWAIT` (lần gửi thứ hai cùng lúc
nhận 409 ngay); tạo tài khoản trên Keycloak ở trạng thái tắt trong group của tenant gốc, đặt mật khẩu tạm (Keycloak bắt đổi ở lần đăng
nhập đầu), gán `tenant_admin`; bật, tắt gói theo thứ tự gói cần trước qua trigger kiểm của trang "Ứng dụng"
([ADR 0065](0065-package-on-off.md)); đặt tên tenant gốc (id giữ nguyên), xóa mã, ghi lúc xong; ghi danh bạ
`core.users` và dòng `create` của `core.user_admin_changes`; COMMIT; rồi mới bật tài khoản. Giữ dòng trạng thái trong lúc gọi Keycloak không giữ
khóa toàn cục của nhật ký: khóa đó chỉ lấy ở câu ghi đầu tiên, sau Keycloak. Lỗi bất kỳ trước COMMIT (Keycloak hay
CSDL) sau khi đã tạo tài khoản thì xóa tài khoản đó; xóa cũng lỗi thì tài khoản sót lại vẫn tắt, không đăng nhập được.
Bật lỗi sau COMMIT (thử hai lần) thì `/setup` đã khóa: phản hồi vẫn trả mật khẩu tạm kèm `enabled: false`, trang báo
nhờ người vận hành bật tài khoản trên trang quản trị Keycloak. Tên đăng nhập đã có thì trả 409, `/setup` vẫn mở và không tốn lượt.

**Trang `/setup`.** Giao diện vẽ trang này trước khi xét đăng nhập: ba bước (mã, tên org và gói, tài khoản quản trị),
chọn gói kéo theo gói nó cần, báo lỗi bằng lời của máy chủ (mã sai còn mấy lượt, khóa tạm còn mấy phút, hết hạn, đã khóa). Mã chỉ giữ trong bộ
nhớ của trang. Xong thì mật khẩu tạm hiện một lần.

**Tài khoản demo của lõi.** `MORTISE_DEMO_ACCOUNTS=off` trong `.env` làm `make seed` khóa các tài khoản đó và bỏ client
kiểm thử `mortise-test` (nhận mật khẩu trực tiếp); smoke, e2e không chạy được trên bản cài đó. `make install` với mẫu có
`setup: true` ghi `off` và in ra điều đó (`DEMO_ACCOUNTS=on` giữ chúng khi cố ý kiểm thử trên bản cài trắng). Mẫu khác
và `.env` mặc định vẫn `on`, vì `make smoke`, `make e2e` và CI cần.

Thương hiệu (tên, logo, màu trên giao diện) không thuộc trang này; trang thiết lập chỉ đặt tên tenant gốc.

## Hệ quả

- Một lệnh và một trang dựng được org mới mà không viết `preset.yaml`. Gói không chọn vẫn cài sẵn, bật sau trên trang
  "Ứng dụng".
- Ai thấy terminal lúc cài (hay log của nó) là người giữ mã trong thời hạn. Mã không lưu ở đâu khác; mất thì `make
  setup-code`.
- Số lần sai đếm chung cho bản cài, không theo địa chỉ (sau proxy, cổng chỉ thấy địa chỉ của proxy): người lạ gửi mã
  sai đều đặn vẫn giữ được `/setup` ở trạng thái khóa tạm, nhưng không khóa hẳn; người vận hành chờ hết khóa hay cấp mã
  mới (đặt lại thời gian khóa về 1 phút), và nên mở `/setup` ngay sau khi cài.
- Tên trên `branding.json`, trang đăng nhập và danh sách ứng dụng công khai của trang chào chưa đổi theo lựa chọn trên
  `/setup`: tên do thương hiệu của bản cài quyết, danh sách ứng dụng sinh lại ở `make seed`
  ([ADR 0077](0077-public-welcome-page.md)).
- Bản cài trắng vẫn có tenant demo của lõi; tài khoản của chúng bị khóa mặc định. Tách hẳn dữ liệu kiểm thử của lõi khỏi bản cài thật là việc sau.
- Xóa bù trên Keycloak lỗi thì tài khoản (đang tắt) còn lại trong khi `/setup` vẫn mở; tạo lại cùng tên đăng nhập nhận
  409. Log của workflow-api ghi tên; người vận hành xóa tay trước khi thiết lập lại.
