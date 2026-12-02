<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0090. Cài giao diện lên màn hình chính (manifest theo thương hiệu, service worker tối thiểu)

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01

## Bối cảnh

Người làm ở hiện trường mở giao diện trên điện thoại qua trình duyệt, với thanh địa chỉ và không có biểu tượng riêng.
Mất mạng thì trình duyệt hiện trang lỗi của nó. Một bản cài chỉ có một image `web` dùng chung cho mọi org; thương hiệu
là dữ liệu trong `MORTISE_BRANDING_DIR` (ADR 0043), gắn chỉ đọc vào `/usr/share/nginx/html/brand`. Manifest phải theo
thương hiệu đó mà không dựng lại image.

Đã xét:

- Sinh manifest lúc container khởi động bằng script shell: cần `jq` cài thêm vào image, và đổi `branding.json` phải
  khởi động lại container.
- Sinh trong trình duyệt (blob hay data URL): `manifest-src` theo CSP `default-src 'self'`, không cho blob: hay data:.
- njs, module JavaScript của nginx có sẵn trong image `nginx:*-alpine` chính thức: đọc `branding.json` ở mỗi lần xin,
  không thêm gói.

Theo tiêu chí cài của Chrome (web.dev, "What does it take to be installable?"), manifest phải có biểu tượng 192px và
512px. iOS lấy biểu tượng màn hình chính từ `apple-touch-icon`. Logo của bản cài thường là SVG; chưa kiểm trình duyệt
nào nhận SVG thay cho hai cỡ PNG đó, nên dùng PNG.

## Quyết định

**Manifest do nginx dựng bằng njs.** `platform/web/manifest.js` đọc `brand/branding.json` ở mỗi lần xin
`/manifest.webmanifest` và trả `name`, `short_name`, màu chính (sắc 8, đúng `PRIMARY_SHADE` của giao diện) làm
`theme_color`, `start_url: /tasks` ("Việc của tôi"), `display: standalone`, `id: /`. Thiếu hay hỏng tệp thì dùng bản
mặc định chép trong image ở `/etc/nginx/njs/`, luôn trả 200. Dockerfile thêm `load_module` cho module njs vào đầu
`nginx.conf` chính, vì lệnh đó không hợp lệ trong `conf.d/`. Phần dựng manifest không đọc tệp nên Vitest kiểm được
(`src/manifest.test.ts`).

**Biểu tượng theo tên tệp, không thêm trường vào `branding.json`.** Có `brand/icon-192.png` và `brand/icon-512.png` thì
manifest ghi chúng; logo SVG ghi thêm với cỡ `any`. `/brand/touch-icon` trả `icon-192.png` cho iOS, như `/brand/favicon`
trả logo. Hai mẫu cài có sẵn hai tệp PNG dựng từ logo. Thêm trường vào `branding.json` là đổi hợp đồng, và giao diện bỏ
cả tệp khi gặp khóa lạ. Bản cài không có PNG vẫn chạy như trước nhưng thiếu điều kiện cài của Chrome, nên có thể không được đề nghị
cài (chưa kiểm). Thương hiệu mặc định trong image không có logo nên không có biểu tượng.

**Service worker chỉ cho trang mất kết nối.** `public/sw.js` lưu đúng một tệp, `offline.html`. Nó chỉ xử lý yêu cầu
mở trang (`navigate`, GET, cùng origin), đi mạng trước, mạng hỏng mới trả trang đó. Không lưu phản hồi API, dữ liệu
nghiệp vụ hay tệp tĩnh. `/auth` (Keycloak, cùng origin sau cổng) và `/v1` không đi qua listener, nên chuyển hướng OIDC
và lỗi của máy chủ tới trình duyệt nguyên vẹn. Tính năng khác cần service worker thêm một dòng `importScripts(...)` ở
đầu `sw.js`; tệp đó tự gắn listener của mình. Thông báo đẩy (ADR 0085) nạp `/push-sw.js` theo cách này.

**CSP không đổi.** `manifest-src` theo `default-src 'self'`, `worker-src 'self'` đã cho service worker cùng origin,
trang mất kết nối chỉ có style trong trang (`style-src 'unsafe-inline'` đã có).

## Hệ quả

- Cài được trên điện thoại: Chrome trên Android có mục cài ứng dụng, Safari trên iOS có mục thêm vào màn hình chính
  trong nút Chia sẻ. Trình duyệt chỉ cho service worker và cài ứng dụng trên HTTPS hay `localhost`; bản cài qua địa chỉ
  HTTP khác chỉ dùng được như trang web.
- Đổi tên, màu, biểu tượng trong `branding.json` có hiệu lực ở manifest ngay lần xin sau; ứng dụng đã cài cập nhật
  tên và biểu tượng theo lịch của trình duyệt.
- Không làm việc ngoại tuyến: mất mạng chỉ thấy trang báo, dữ liệu không lưu trên máy.
- Các bài e2e chặn service worker (`serviceWorkers: "block"` trong `playwright.config.ts`) để `page.route` vẫn thấy
  mọi yêu cầu; `pwa.spec.ts` bật lại.
- Đã kiểm ngày 2026-12-01 bằng `vite build`, `vite preview` và Chromium của Playwright: service worker đăng ký với phạm
  vi `/`, mất mạng thì `/tasks` hiện trang mất kết nối, `/auth/...` vẫn là lỗi mạng của trình duyệt, bộ nhớ đệm chỉ có
  `offline.html`. Module njs trong image và cài trên điện thoại thật chưa kiểm; `make e2e` (`pwa.spec.ts`) kiểm
  manifest qua nginx thật.
