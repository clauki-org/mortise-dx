<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0113. Danh sách tài khoản demo trên trang đăng nhập, mở bằng mã PIN

- Trạng thái: Chấp nhận
- Ngày: 2026-12-03
- Bổ sung: [ADR 0076](0076-branded-vietnamese-login-page.md), [ADR 0109](0109-first-run-setup.md)
- Sửa đổi bởi: [ADR 0117](0117-role-labels-per-org.md) (từ 2026-12-04 bản cài có `MORTISE_ORG_TENANT` chỉ liệt kê
  tài khoản của org đó và đơn vị con; tên vai trò theo `role_labels` của thương hiệu)

## Bối cảnh

Bản demo có khoảng mười lăm tài khoản ở nhiều đơn vị và vai trò. Người xem demo phải nhớ tên đăng nhập và hỏi mật
khẩu; đổi vai trò giữa chừng (cán bộ lập, người duyệt duyệt, quản trị chỉnh) mất thời gian gõ lại.

Đã xét một trang "đăng nhập giả": chọn vai trò rồi vào thẳng, không qua Keycloak. Cách đó bỏ qua đúng phần cần cho
xem (đăng nhập một lần, OTP cho người duyệt) và thêm một lối vào không kiểm mật khẩu trong lõi; quên tắt là bản cài
thật có lỗ hổng. Hiện sẵn danh sách và mật khẩu trên trang thì ai mở địa chỉ demo cũng vào được tài khoản quản trị.

## Quyết định

- Trang đăng nhập có khung "Tài khoản demo" khi `.env` đặt `MORTISE_DEMO_PIN` (đúng 4 chữ số). Không đặt thì trang
  như cũ. Theme của Keycloak chèn khung bằng một tệp JS (`scripts` của `theme.properties`), không đổi mẫu trang (ftl)
  hay id ô nhập.
- Mở khung, nhập mã PIN; workflow-api kiểm mã (`POST /v1/demo-accounts`) và chỉ khi đúng mới trả danh sách theo đơn
  vị, vai trò cao nhất, nhãn "Cần mã OTP", cùng mật khẩu chung `DEMO_USER_PASSWORD`. Bấm một tài khoản thì khung điền
  tên, mật khẩu và gửi biểu mẫu của Keycloak; OTP và mọi bước sau vẫn do Keycloak hỏi.
- Tài khoản demo là tài khoản `make seed` tạo, nhận ra bằng email `@demo.invalid`; trang "Người dùng" không nhận email
  có đuôi `.invalid` nữa, nên tài khoản tạo trên giao diện không vào danh sách. Chỉ tài khoản đang bật được liệt kê.
  Danh sách có cả tài khoản quản trị: người có mã là người được mời xem demo.
- Mã sai được đếm chung cho cả bản cài, không theo địa chỉ: cứ 5 lần sai thì khóa tạm 1, 2, 4... phút, trần 30 phút;
  trong lúc khóa, mã đúng cũng phải chờ. Mã đúng bỏ các lần sai chưa đủ một vòng nhưng giữ số vòng khóa đã có, nên
  người dò không về lại khóa 1 phút mỗi khi người xem demo nhập đúng. Cổng giới hạn thêm 20 lần nhập mỗi phút cho mỗi
  địa chỉ; sau proxy HTTPS, cổng thấy địa chỉ của proxy nên giới hạn đó tính chung mọi người. Đếm nằm trong bộ nhớ
  của workflow-api (một tiến trình), khởi động lại là đếm lại.
- `GET /v1/demo-accounts` chỉ trả bật hay tắt và chạy ở mọi lần mở trang đăng nhập, nên cổng giới hạn nó rộng như
  `/v1/branding`. Phản hồi có `Cache-Control: no-store`. Mã và mật khẩu không vào log.

- Bản cài chỉ chạy trên máy này không cần mã: URL công khai là `http://localhost`, `*.localhost` hay `127.0.0.1`,
  và `MORTISE_BIND` (địa chỉ cổng nghe) là loopback. Khi đó, nếu `.env` không đặt `MORTISE_DEMO_PIN`, `GET` trả
  `{"enabled": true, "pin": false}`, khung mở sẵn danh sách và ô mật khẩu điền sẵn mật khẩu demo. Người duy nhất mở
  được trang là người ngồi ở máy đó, nên mã không bảo vệ thêm gì; cần cả hai điều kiện vì bind `0.0.0.0` thì máy khác
  trong mạng vẫn gọi được cổng dù URL công khai là localhost. Đặt mã thì bản cài cục bộ vẫn hỏi mã.
- Cùng điều kiện đó, trang nhập OTP của Keycloak điền sẵn mã OTP hiện tại của tài khoản demo
  (`POST /v1/demo-accounts/otp`, tính từ `DEMO_OTP_SECRET` như `make otp`): bước OTP vẫn hiện để thấy người duyệt
  phải nhập mã, người dùng chỉ bấm "Đăng nhập". Bản cài khác nhận 404 và nhập mã từ ứng dụng OTP; từ 2026-12-05 bản
  cài có mã PIN cũng điền sẵn sau khi nhập đúng mã (mục cập nhật cuối bài).

## Hệ quả

- Ở trần, mỗi 30 phút chỉ thử được 5 mã, nên dò hết 10.000 mã cần khoảng 1.000 giờ nếu workflow-api không khởi động
  lại giữa chừng. Đó là giới hạn của mã 4 số, không phải bảo vệ cho dữ liệu thật: mã chỉ dùng cho bản demo có dữ
  liệu hư cấu. Đổi mã sau mỗi đợt trình bày.
- Người lạ gửi mã sai liên tục giữ được khung ở trạng thái khóa, mỗi lần tới 30 phút; người vận hành chạy
  `docker compose restart workflow-api` để xóa khóa, còn người xem vẫn đăng nhập được bằng cách gõ tay.
- workflow-api nhận thêm `DEMO_USER_PASSWORD`; khi không có mã PIN thì biến đó không được dùng.
- Đổi thương hiệu, tên đơn vị trên Keycloak hay tài khoản demo không cần sửa khung: danh sách đọc từ Keycloak và danh
  bạ `core.users` mỗi lần mở.

## Cập nhật 2026-12-05: điền sẵn OTP sau khi nhập đúng mã PIN

Bản cài có `MORTISE_DEMO_PIN` (cục bộ hay không) cũng điền sẵn mã OTP demo ở trang nhập OTP, khi người xem đã nhập
đúng mã PIN ở khung "Tài khoản demo".

- Lý do: người có mã đã nhận mật khẩu chung của tài khoản demo, nên mã OTP hiện tại của cùng tài khoản không lộ thêm
  gì. Bước OTP vẫn hiện, người xem thấy người duyệt phải qua OTP. Người không có mã vẫn không nhận được gì.
- `POST /v1/demo-accounts/otp` nhận thân `{"pin": "<mã>"}` như `POST /v1/demo-accounts` và kiểm bằng cùng bộ đếm: lần
  sai ở đường nào cũng tính chung, cùng khóa tạm 1, 2, 4... phút, nên đường OTP không cho thêm lượt dò mã. Thiếu mã
  thì 403, không tốn lượt. Thiếu `DEMO_OTP_SECRET` thì 404 trước khi kiểm mã. Mã OTP tính từ khóa chung của mọi tài
  khoản demo, nên không nhận tên tài khoản; tài khoản tự tạo không mang khóa này, mã trả về không dùng được cho chúng.
- Trang đăng nhập và trang nhập OTP là hai lần tải trang của Keycloak. Mã PIN đúng được giữ trong `sessionStorage`
  của thẻ, không vào URL, cookie hay log. Mã mất khi đóng thẻ, và trang đăng nhập xóa mã mỗi lần mở (khung hỏi lại mã
  ở mỗi lần đăng nhập). Trang OTP gửi kèm mã, bị từ chối 403 (đã đổi mã) thì bỏ mã đã giữ để không tốn lượt sai
  chung mỗi lần mở trang. Mã không bị xóa ngay sau khi điền OTP: Keycloak từ chối mã OTP thì trang OTP mở lại và cần
  mã PIN để điền lần nữa.
- Cổng giới hạn 20 lần mỗi phút theo địa chỉ riêng cho từng đường; giới hạn thật cho việc dò mã là bộ đếm chung trong
  workflow-api.
- Không đổi: bản cài chỉ chạy trên máy này không đặt mã vẫn điền sẵn không cần mã; bản cài thật (không đặt mã, không
  chạy riêng trên máy này) vẫn nhận 404.

## Cập nhật 2026-12-05: chỉ điền sẵn OTP cho tài khoản demo dùng khóa chung

Mục trên ghi đường OTP không nhận tên tài khoản. Hệ quả là trang OTP điền mã của khóa chung cho mọi tài khoản, kể cả
người duyệt tạo trên trang "Người dùng" có khóa OTP riêng: ô hiện sẵn một mã sai, bấm "Đăng nhập" thì Keycloak báo mã
không đúng. Từ nay đường OTP chỉ trả mã cho tài khoản demo còn khóa chung.

- Trang OTP (`login-otp.ftl` của keycloak.v2) hiện tên đăng nhập ở ô chỉ đọc `#kc-attempted-username`. Script của
  theme đọc ô đó và gửi `username` trong thân `POST /v1/demo-accounts/otp`, không gửi trên URL. Không có tên thì không
  gọi, ô để trống.
- Máy chủ quyết định, không tin trang: sau khi qua mã PIN như cũ, workflow-api tìm tài khoản trên Keycloak theo tên
  đúng (`exact`), đòi tài khoản đang bật, email `@demo.invalid` (chỉ `make seed` đặt được) và có khóa OTP nhãn `demo`.
  workflow-api không đọc khóa, chỉ so nhãn mà `scripts/seed.sh` đặt khi gắn khóa chung. Tài khoản demo đã cài lại OTP
  bằng ứng dụng riêng mang nhãn người đó đặt và không nhận mã.
- Tên được kiểm sau mã PIN, nên người không có mã không dò được tên nào là tài khoản demo. Tài khoản không đạt nhận 404
  chứ không 403, vì trang OTP bỏ mã PIN đã giữ khi gặp 403. Mã PIN đúng xóa đếm như cũ, nên tên không đạt không tốn
  lượt sai.
- Chỉ ô `#otp` trong biểu mẫu `#kc-otp-login-form` được điền. Trang cài OTP lần đầu (mã QR, ô `#totp` trong
  `#kc-totp-settings-form`) không bao giờ điền sẵn: mã ở đó phải tính từ khóa mới hiện trên trang, mã của khóa chung
  chỉ làm Keycloak báo sai mã.

## Cập nhật 2026-12-08: mở danh sách ở bản cài công khai bằng `MORTISE_DEMO_OPEN`

`MORTISE_DEMO_OPEN=on` cho bản cài công khai (URL không phải localhost) mở danh sách tài khoản demo như bản cài cục bộ
khi `MORTISE_DEMO_PIN` trống: `GET` trả `{"enabled": true, "pin": false}`, khung hiện sẵn danh sách, mật khẩu chung
và điền sẵn mã OTP demo. Mặc định trống, hành vi cũ giữ nguyên; đặt mã PIN thì vẫn hỏi mã.

- Lý do: buổi trình bày trên máy chủ công khai cần người xem vào thẳng từng vai trò, không phải nhập mã.
- Hệ quả: trong lúc bật, ai mở được địa chỉ của bản cài cũng đăng nhập được mọi tài khoản demo, kể cả quản trị, và
  sửa được dữ liệu demo. Chỉ bật trên bản cài có dữ liệu hư cấu, trong thời gian trình bày, rồi để trống và khởi động
  lại workflow-api.

