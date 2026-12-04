<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0116. Bản demo chính quyền chỉ còn một tỉnh và hai xã

- Trạng thái: Chấp nhận
- Ngày: 2026-12-04
- Sửa đổi: [ADR 0016](0016-parent-tenant-rollup.md), [ADR 0029](0029-parent-completes-delegated-step.md),
  [ADR 0040](0040-tenant-login-policy.md), [ADR 0042](0042-passkey-login.md), [ADR 0077](0077-public-welcome-page.md),
  [ADR 0079](0079-login-policy-page.md), [ADR 0108](0108-org-branding-page.md) (tenant demo)

## Bối cảnh

`make seed` dựng năm tenant demo của lõi: tỉnh `tinh-mau` ("Tỉnh Thanh Lam") với ba xã `xa-a`, `xa-b`, `xa-c`, và tỉnh
`tinh-khac` ("Tỉnh Bạch Vân", không có xã). Hai tenant sau không thêm gì cho câu chuyện demo:

- `xa-c` ("Xã Thanh Nam", `user.c`, `manager.c`, `admin.c`) lặp lại vai trò của hai xã kia; nó tồn tại để mang chính
  sách Passkey của tenant (ADR 0042), cơ sở dôi dư duy nhất của dữ liệu demo, và bảng phân cấp mà bài e2e của trang
  "Phân cấp thẩm quyền" được sửa.
- `tinh-khac` (`manager.k`, `user.k`) chỉ để kiểm thử: chính sách bắt buộc OTP cho mọi tài khoản (ADR 0040), người duyệt
  của tỉnh khác không thấy bước của tỉnh này (ADR 0029), và lựa chọn của org này không lộ sang org khác (ADR 0079).

Người xem bản demo (ban giám khảo) gặp năm đơn vị, ba xã giống nhau và một tỉnh không có gì, trên danh sách tài khoản,
ô chọn đơn vị và bảng tổng hợp; số đơn vị làm câu chuyện khó theo dõi hơn mà không cho thấy thêm năng lực nào.

## Quyết định

Bản demo chính quyền chỉ còn `tinh-mau` với hai xã `xa-a` ("Xã Thanh Đông") và `xa-b` ("Xã Thanh Tây"). Bỏ hẳn `xa-c`
và `tinh-khac` khỏi tệp realm, danh sách tài khoản và tenant của `scripts/seed.sh`, dữ liệu demo của các gói (cơ sở,
việc, tin), ranh giới xã trên bản đồ và câu hỏi của bộ câu trợ lý. Mẫu `dien-mat-troi` và `blank` không đổi.

Bài kiểm từng dựa vào hai tenant đó chuyển như sau:

- **Passkey của tenant:** `make seed` bật cho `xa-b` thay `xa-c`. `passkey.spec.ts` đăng ký và đăng nhập bằng Passkey
  với `user.b`, `manager.b` (vẫn phải nhập OTP); tenant chưa bật là `xa-a` (`user.a`). `make smoke` kiểm `xa-b` bật,
  `xa-a` không.
- **Bắt buộc OTP cho mọi tài khoản của tenant:** không tenant demo nào giữ chính sách này. `make seed` gắn khóa OTP
  demo cho `user.b` (không thêm vai trò); `make smoke` đặt tạm chính sách `otp` cho `xa-b`, kiểm `user.b` thiếu mã bị
  từ chối, có mã thì `amr` có `otp`, rồi trả về mặc định và kiểm `user.b` lại chỉ cần mật khẩu. Lệnh trả về nằm cả
  trong `trap`.
- **Bước của tenant cha (ADR 0029):** người duyệt xã cùng tỉnh (`manager.b`) vẫn không thấy và nhận 404. Phần "cha mới
  cũng không thấy" đổi tạm cha của `xa-a` sang `xa-b` thay vì `tinh-khac`. Trường hợp người duyệt của một tỉnh khác chỉ
  còn ở kiểm thử đơn vị (`test_delegation.py`, tenant kiểm thử `don-vi-khac`), không còn trong `make smoke` và
  `tests/workflow.sh` của gói.
- **Lựa chọn của org không lộ sang org khác** (phần chỉnh giao diện, trường tùy chỉnh, tin công khai và đăng ký nhận):
  bài smoke tách tạm `xa-b` thành tenant gốc (`parent_id` rỗng), kiểm `user.b` không thấy gì của Tỉnh Thanh Lam, đặt
  lại cha rồi kiểm `user.b` lại thấy. Quyền đọc theo tenant gốc tính lúc truy vấn, nên tách tạm là một org khác thật.
  `notices.spec.ts` bỏ bước tỉnh khác không thấy tin; bước đó còn ở `tests/notices.sh` của gói.
- **Quản trị org đổi cách đăng nhập của đơn vị ngoài org (ADR 0079):** `make smoke` gửi tới một mã đơn vị không có và
  đòi 403. workflow-api trả cùng một lời cho đơn vị không có và đơn vị của org khác (`test_login_policy.py` kiểm cả
  hai), nên bài vẫn kiểm lời từ chối, nhưng không còn đơn vị thật của org khác.
- **Trang "Phân cấp thẩm quyền":** `authorities.spec.ts` sửa dòng của `xa-b` (`user.b` lập hồ sơ, `manager.b` đọc vai
  trò của bước) và trả dòng về mặc định kể cả khi hỏng giữa chừng; các bài e2e chạy lần lượt nên bài khác lập hồ sơ ở
  `xa-b` vẫn gặp dòng mặc định.
- **Kiểm thử đơn vị** không cần tenant demo thật: `tinh-khac` thành `don-vi-khac`, `xa-c` thành `xa-khac` (xã không còn
  là con của tỉnh) hoặc `xa-b`, điều kiểm giữ nguyên.

`scripts/seed.sh` vẫn loại `tinh-khac` khi đoán org của bản cài: bản cài dựng trước quyết định này còn dòng của tenant
đó trong `core.tenants`, bỏ khỏi danh sách thì bản cài đó bị đoán org là `tinh-khac`.

## Hệ quả

- Demo có một tỉnh, hai xã, mười tài khoản của lõi; danh sách tài khoản và ô chọn đơn vị ngắn hơn.
- Dữ liệu demo không còn cơ sở dôi dư và không còn xã nào không vượt định mức: ô "Cơ sở dôi dư" của bảng điều hành, lớp
  "Cơ sở dôi dư" trên bản đồ và đoạn diện tích dôi dư của mẫu báo cáo ra 0 trên dữ liệu demo. Smoke của gói chỉ so
  view với bảng gốc ở trạng thái dôi dư bằng số 0; bài e2e của bản đồ và danh mục tự tạo cơ sở dôi dư nên vẫn kiểm.
- Tổng của tỉnh trong bộ câu trợ lý đổi: được phép 1.180 m², đang dùng 1.730 m², phần vượt 550 m² không đổi. Câu hỏi về
  xã Thanh Nam chuyển sang xã Thanh Đông (trong quyền của tỉnh) hay xã Thanh Tây (ngoài quyền của xã Thanh Đông); tỉnh
  ngoài quyền là tên đặt ra "Tỉnh Hồng Vân". Lượt đo ngày 2026-12-02 chạy trên bộ câu cũ, chưa đo lại.
- Bản cài đã dựng trước vẫn giữ group, tài khoản và dòng tenant của `xa-c`, `tinh-khac` sau khi nâng cấp; `make seed`
  không xóa vì dữ liệu khác trỏ tới chúng, và tài khoản đó vẫn hiện trên danh sách tài khoản demo. Muốn bản demo sạch thì
  `make reset` rồi cài lại. Các kiểm tra liệt kê đúng danh sách tenant (`make smoke`, smoke gói) cần bản cài dựng mới.
- Lúc viết ADR này, các bài smoke và e2e viết lại ở trên mới qua kiểm tĩnh (`make check-fast`, shellcheck, biome,
  tsc), chưa chạy trên lõi đang chạy; nhãn "Đã chạy" của các dòng liên quan trong `docs/status.md` dựa trên lần chạy
  trước khi đổi.
- Bài smoke tách tạm `xa-b` khỏi tỉnh trong vài giây; dừng ngang mà `trap` không chạy được thì `make seed` đặt lại cha.
- Ảnh chụp `docs/assets/screens/phan-cap-tham-quyen.png` (đang chọn xã Thanh Nam) và `trang-cach-dang-nhap.png` (có
  xã Thanh Nam, tỉnh có ba đơn vị con) còn là bản demo cũ cho tới khi chụp lại bằng `make docs-screens`.
