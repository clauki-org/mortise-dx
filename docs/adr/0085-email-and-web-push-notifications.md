<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0085. Thông báo qua email và Web Push: hàng đợi trong CSDL, luồng gửi trong workflow-api, mỗi người chọn kênh

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01
- Bổ sung: [ADR 0073](0073-in-app-notifications.md)

## Bối cảnh

Chuông trong ứng dụng ([ADR 0073](0073-in-app-notifications.md)) chỉ báo cho người đang mở ứng dụng. Người duyệt cần
biết có việc mới cả khi không mở: qua email và thông báo đẩy của trình duyệt (Web Push), theo lựa chọn của từng người.

Ràng buộc:

- Email và tin đẩy rời máy chủ của org: qua máy chủ thư, hộp thư của người nhận, dịch vụ đẩy của hãng trình duyệt.
  Nội dung chỉ được báo có việc và trỏ về ứng dụng, không chép dữ liệu nghiệp vụ hay tên người khác.
- Gửi không được làm chậm lần quét của ADR 0073: máy chủ thư chậm hay dừng thì chuông vẫn phải lên ngay.
- Lựa chọn và đăng ký đẩy lọc theo tenant và người dùng trong token, như mọi dữ liệu của người dùng.
- Địa chỉ email phải là địa chỉ Keycloak đã xác minh, không phải địa chỉ người dùng tự gõ.
- Bản demo không gửi thư ra ngoài.

Các nơi đã xét cho luồng gửi:

1. Trong lần quét: đơn giản nhưng SMTP treo là chuông treo theo.
2. Một dịch vụ mới: thêm container, image, healthcheck và một vai trò CSDL chỉ để đọc một bảng.
3. Một luồng riêng trong workflow-api: dịch vụ này đã có vai trò CSDL ghi thông báo, khung luồng nền chạy trong
   lifespan và tắt khi kiểm thử. files-api, context-api hay assistant không liên quan gì tới thông báo; đặt ở đó là
   cho chúng quyền đọc dữ liệu không phải của mình.

Thư viện Web Push: pywebpush (MPL-2.0) kéo theo aiohttp, requests và aiohappyeyeballs (PSF-2.0, chính sách giấy phép
không nhận). Phần việc thật của Web Push là mã hóa nội dung (RFC 8291) và ký VAPID (RFC 8292). http-ece (MIT) làm
phần mã hóa; ký VAPID là một JWT ES256, PyJWT và cryptography đã có trong workflow-api;
lời gọi là một POST bằng HTTPX đã có.

## Quyết định

**Lựa chọn của người dùng.** Bảng `core.notification_settings` (tenant, sub, địa chỉ, có gửi email) và
`core.push_subscriptions` (tenant, sub, địa chỉ đẩy, khóa của trình duyệt), cả hai gắn nhật ký thay đổi
([ADR 0009](0009-tamper-evident-audit-log.md)). Không đăng ký với Hasura: trình duyệt chỉ đi qua route của
workflow-api (`/v1/workflow/notification-settings`, `/v1/workflow/push-subscriptions`), mọi câu lọc theo tenant và
sub của token. Địa chỉ email lấy từ claim `email` khi `email_verified` là true, ghi mỗi lần người dùng gọi route
(giao diện gọi một lần sau khi đăng nhập); thân request không mang địa chỉ. Mặc định: email bật khi có địa chỉ, tắt khi
không; đẩy tắt cho tới khi người dùng bật trên trình duyệt đó và cho phép hiện thông báo. Địa chỉ đẩy duy nhất trên toàn
bảng: người khác đăng nhập trên cùng trình duyệt và bật đẩy thì đăng ký chuyển sang họ.

**Xếp hàng.** Câu thêm thông báo của lần quét thêm luôn dòng vào `core.notification_outbox` trong cùng câu lệnh, chỉ
cho dòng thông báo thật sự được thêm (`INSERT ... ON CONFLICT DO NOTHING RETURNING`). Quét lại sau khi khởi động
không xếp lại; chỉ mục duy nhất (thông báo, kênh, trình duyệt) chặn thêm lần nữa. Kênh nào bản cài chưa cấu hình thì
không xếp hàng kênh đó.

**Luồng gửi** là một luồng riêng trong workflow-api (lựa chọn 3), bật cùng lần quét. Cứ `DELIVER_INTERVAL_SECONDS`
(mặc định 5) nhận tối đa 10 dòng đến hạn bằng `FOR UPDATE SKIP LOCKED` và hẹn sẵn lần thử sau hai mươi phút, lâu hơn thời
gian chờ tối đa của cả lượt, nên nhiều bản workflow-api không gửi trùng và bản chết giữa chừng không làm mất dòng. Lỗi tạm thì thử lại sau 30 giây, 2 phút, 10
phút, 30 phút, 1 giờ, 3 giờ, 3 giờ, rồi bỏ. Địa chỉ bị từ chối, người dùng đã tắt email, đăng ký đẩy trả 404 hay 410
thì bỏ ngay; 404, 410 xóa luôn đăng ký. Mỗi lần gửi ghi một dòng log (kênh, mã hàng đợi, kết quả), không ghi địa chỉ
hay câu. Mỗi lời gọi SMTP, dịch vụ đẩy chờ tối đa 15 giây.

**Nội dung.** Tiêu đề thư và tin đẩy là câu của thông báo (do gói khai trong BPMN, ADR 0073, ví dụ "Việc mới: Duyệt
yêu cầu"). Thân thư là câu đó, liên kết `<MORTISE_PUBLIC_URL>/notices/<mã thông báo>` và liên kết tới trang cài đặt.
Liên kết chỉ mang mã thông báo: trang `/notices/<mã>` đọc dòng qua Hasura (chỉ người nhận đọc được), đánh dấu đã đọc và
chuyển tới nơi chuông sẽ mở, kể cả hồ sơ trên mục của gói mà máy chủ không biết.

**Email.** SMTP cấu hình trong `.env` (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_TLS`
là `starttls`, `tls` hay `off`), do `make env` ghi sẵn. `SMTP_HOST` trống là tắt email. Bản demo dùng Mailpit (MIT,
image chính thức `axllent/mailpit`, ghim bản) trong profile `mail` (`make mail-up`): nhận mọi thư trong bộ nhớ, trang
xem thư chỉ ở 127.0.0.1, thư không rời máy.

**Web Push.** `make env` sinh khóa riêng VAPID (P-256) bằng OpenSSL vào `VAPID_PRIVATE_KEY`; workflow-api suy ra khóa
công khai và trả cho giao diện, nên chỉ một bí mật nằm trong `.env`. Trình duyệt chỉ cho Web Push trên HTTPS hay
localhost. Địa chỉ đẩy do trình duyệt gửi lên là nơi workflow-api sẽ POST tới, nên chỉ nhận HTTPS, cổng 443, tên máy
thuộc `PUSH_HOSTS` (mặc định FCM, Mozilla, Apple, WNS); không theo chuyển hướng. Dịch vụ đẩy chỉ thấy bản mã.

**Service worker.** `platform/web/public/push-sw.js` chỉ gắn bộ nghe `push` và `notificationclick`, không chiếm
install, activate hay fetch. Mọi lần đăng ký service worker đi qua `registerWorker()` trong `src/pushClient.ts` với một
hằng `WORKER_URL`, trỏ tới worker của giao diện `/sw.js` (ADR 0090). Một trang chỉ có một service worker cho mỗi
phạm vi, nên `sw.js` nạp phần đẩy bằng `importScripts("/push-sw.js")` thay vì đăng ký `push-sw.js` riêng.

## Hệ quả

- Người dùng nhận email hay tin đẩy trong khoảng một chu kỳ quét cộng một chu kỳ gửi khi máy chủ thư và dịch vụ đẩy
  chạy bình thường; chưa đo trên lõi chạy thật.
- Email và tin đẩy rời máy chủ: máy chủ thư, hộp thư, dịch vụ đẩy của hãng thấy câu của thông báo (thư) hay thời điểm
  và kích thước (đẩy, nội dung đã mã hóa). Org dùng máy chủ thư của mình nếu không muốn bên ngoài thấy câu đó.
- Người dùng chưa đăng nhập lại từ khi nâng cấp không nhận email: máy chủ chưa có địa chỉ đã xác minh của họ.
- Gửi đẩy cần máy chủ ra được Internet tới dịch vụ đẩy; bản cài không ra được mạng thì chỉ dùng email nội bộ.
- Tin đẩy thật không kiểm được trong CI: cần dịch vụ đẩy của hãng và một trình duyệt thật cho phép hiện thông báo.
  e2e kiểm công tắc email trên giao diện và lưu, gỡ đăng ký đẩy qua API; smoke kiểm một việc mới sinh đúng một thư
  trong Mailpit khi profile `mail` chạy.
- Lúc viết, mới chạy kiểm thử đơn vị và các câu SQL trên một Postgres tạm (không có trigger nhật ký); smoke, e2e,
  container Mailpit và tin đẩy trên trình duyệt thật chưa chạy trên lõi dựng đủ.
- Đăng xuất thì giao diện hủy đăng ký đẩy của trình duyệt đó, để người dùng sau trên cùng máy không thấy thông báo của
  người trước; đăng nhập lại phải bật lại.
- Hàng đợi lớn dần như `core.notifications`; dòng xóa theo thông báo.
- Đổi `VAPID_PRIVATE_KEY` thì mọi trình duyệt đã bật phải bật lại.
