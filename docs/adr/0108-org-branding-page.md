<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0108. Quản trị org đổi thương hiệu trên giao diện: bản ghi trong CSDL thắng `branding.json`, đọc qua route công khai hẹp

- Trạng thái: Chấp nhận
- Ngày: 2026-12-03
- Bổ sung: [ADR 0043](0043-design-tokens-and-install-branding.md) (thương hiệu theo bản cài),
  [ADR 0076](0076-branded-vietnamese-login-page.md) (trang đăng nhập mang thương hiệu)

## Bối cảnh

Tới bản ghi này, tên, khẩu hiệu, logo và màu của bản cài chỉ đổi được bằng cách sửa `branding.json` trong thư mục
`MORTISE_BRANDING_DIR` trên máy chủ ([ADR 0043](0043-design-tokens-and-install-branding.md)) rồi chạy `make seed` để trang đăng
nhập Keycloak đổi tên và màu ([ADR 0076](0076-branded-vietnamese-login-page.md)). Quản trị org phải nhờ người vận
hành cho một việc thuần giao diện.

Ràng buộc:

- Trang chào và trang đăng nhập vẽ trước khi có token, nên thương hiệu phải đọc được không token; mọi API khác dưới
  `/v1` vẫn đòi token (`/v1/graphql` không token trả 401 là một bài của `make smoke` và bước 15 của `docs/demo.md`).
- Bản cài chưa chỉnh gì, mẫu cài và bản cài cũ phải giữ đúng như trước: thương hiệu từ `branding.json`.
- Bản cài có thể có nhiều tenant gốc: tài khoản demo của lõi (`tinh-mau`, `tinh-khac`) có ở mọi bản cài
  ([ADR 0058](0058-two-installs-and-install-presets.md)), kể cả bản cài của công ty `dmt`. Thương hiệu là của cả bản
  cài, nên phải chọn được một org mà không để quản trị của tenant gốc khác ghi đè.
- Logo do người dùng tải lên sẽ được phục vụ cùng origin cho khách chưa đăng nhập.
- Trình duyệt không cầm khóa quản trị Keycloak; tên org trên trang đăng nhập là `displayName` của realm.

## Quyết định

**Org của bản cài.** Biến `MORTISE_ORG_TENANT` trong `.env` là tenant gốc của org chạy bản cài. `make install` đặt là
tenant đầu tiên của mẫu khi mẫu có tenant riêng (`dmt`); mặc định là `tinh-mau`, tenant gốc mà `make seed` tạo. Chỉ
`tenant_admin` của tenant đó đọc, ghi thương hiệu; quản trị của tenant gốc khác nhận 403. Đây là lựa chọn của bản ghi
này: issue chỉ nói "theo tenant gốc", không nói chọn tenant gốc nào khi bản cài có nhiều.

**Lưu.** Bảng `core.org_branding` (migration của lõi): khóa là tenant gốc, cột `branding` là nội dung đúng
`contracts/branding.schema.json`, `logo_file_id` trỏ `core.files` khi logo là tệp tải lên, người sửa và lúc sửa. Gắn
nhật ký thay đổi ([ADR 0009](0009-tamper-evident-audit-log.md)) với người sửa qua `mortise.actor`; không thêm bảng nhật
ký riêng. Trigger `core.org_branding_guard` từ chối tenant con, và logo tải lên không phải PNG hay WebP đã quét sạch,
tối đa 512 KB, của chính org, hay trường `logo` không trỏ đúng tệp đó.

**API** trong workflow-api, nơi đã có kiểm token, vai trò CSDL và mẫu client Keycloak riêng
([ADR 0079](0079-login-policy-page.md), [ADR 0097](0097-unit-user-admin.md)):

| Route | Ai gọi | Việc |
|---|---|---|
| `GET /v1/workflow/branding` | Quản trị org | Bản ghi đang dùng (nếu có), tên trong `branding.json`, giới hạn cỡ logo |
| `PUT /v1/workflow/branding` | Quản trị org | Ghi thương hiệu, rồi đặt tên realm |
| `DELETE /v1/workflow/branding` | Quản trị org | Bỏ bản ghi, đặt tên realm về tên trong `branding.json` |
| `GET /v1/branding` | Ai cũng gọi, không token | Thương hiệu của org; 404 khi chưa có bản ghi |
| `GET /v1/branding/login.css` | Ai cũng gọi, không token | Biến `--mortise-*` cho trang đăng nhập; trống khi chưa có bản ghi |

Model `Branding` (`brand_schemas.py`) chép luật của schema vì image của workflow-api không có `contracts/`;
`test_brand_schemas.py` chạy mọi ví dụ đúng, sai của hợp đồng, bản mặc định và thương hiệu của các mẫu cài qua model.
Máy chủ còn đòi chữ trắng trên nút chính đạt 4,5:1 như `login-brand.py`; các cặp còn lại do trang đo
(`themeContrast.ts`). Ghi CSDL trước, đặt tên realm sau: Keycloak lỗi thì bản ghi vẫn giữ và trang báo để lưu lại.

**Cổng.** Route `branding-public` của APISIX mở đúng hai đường `/v1/branding` và `/v1/branding/login.css`, chỉ `GET`,
không plugin token, giới hạn 1200 lần mỗi phút theo địa chỉ (rộng vì cả cơ quan sau một NAT dùng chung địa chỉ). Mọi
đường khác dưới `/v1` vẫn đi qua `bearer-token`.

**Logo.** Trang tải logo qua `/v1/files` (quét ClamAV, [ADR 0010](0010-upload-malware-scan.md)) rồi ghi
`logo: /brand/org-logo-<id>.png` (hay `.webp`). Tên đó vẫn đúng mẫu logo của hợp đồng, nên schema, `branding.ts`,
`login-brand.py`, `manifest.js` không đổi. Route `brand-logo` của APISIX chuyển `/brand/org-logo-*` tới files-api
(`GET /brand/{name}`), các tệp khác dưới `/brand/` vẫn tới nginx. files-api chỉ trả tệp đang là logo trong
`core.org_branding`, đã quét sạch, không quá 512 KB, và có chữ ký PNG hay WebP ở byte đầu (kiểu tệp trong `core.files`
do trình duyệt khai), với `nosniff` và `Content-Security-Policy: default-src 'none'; sandbox`. Không nhận SVG tải lên:
SVG chạy được script khi mở thẳng, và quét mã độc không làm SVG an toàn.

**Giao diện.** `loadBranding` đọc `/v1/branding` trước, không có (404, lỗi, sai hợp đồng hay dưới AA) thì đọc
`/branding.json` như trước, rồi mới tới bản mặc định. Bản ghi hỏng rơi về tệp chứ không về mặc định. Trang "Thương
hiệu" (`/branding`) trong nhóm "Chung", hiện cho quản trị org như các trang khác của org (quản trị đơn vị gốc khác
nhận 403 và trang báo thương hiệu do đơn vị gốc khác quản lý): tên đầy đủ, tên ngắn, khẩu hiệu, logo, màu chính
(sáu bảng màu có tên hay "Màu tự chọn" sinh mười sắc độ từ một màu, màu chọn là sắc 6), nền trang; xem trước bìa trang
chào và một thẻ, kiểm tương phản bằng `contrastProblems` và không cho lưu khi chưa đạt; nút "Dùng lại tệp
branding.json". Trường không có trên trang (giới thiệu, liên hệ, màu phụ, phông, bo góc) giữ nguyên giá trị đang dùng.
Manifest của ứng dụng cài được (`manifest.js`) đọc bản ghi từ workflow-api trong mạng nội bộ, chờ tối đa 2 giây, không
được thì dùng tệp.

**Trang đăng nhập Keycloak.**

- Tên: client riêng `mortise-brand-admin` (`scripts/seed.sh`, secret `BRAND_ADMIN_CLIENT_SECRET` do `make env` sinh)
  chỉ có `manage-realm` của `realm-management`, quyền hẹp nhất Keycloak có để sửa realm. workflow-api gửi đúng hai
  trường `displayName`, `displayNameHtml` (đã thoát HTML). `make seed` ưu tiên tên trong bản ghi, để lần seed sau mỗi
  lần dựng (`deploy/pull-deploy.sh`) không xóa tên org đã chọn.
- Màu, logo, khẩu hiệu: theme thêm `css/runtime.css` đứng sau `brand.css`, chỉ chứa
  `@import url("/v1/branding/login.css")`. workflow-api dựng biến bằng cùng mã với `login-brand.py`
  (`core/workflow-api/app/brand_css.py`; `login-brand.py` nạp tệp đó theo đường dẫn), trả `no-cache`. Biến của bản ghi
  thắng biến sinh từ tệp; chưa có bản ghi thì CSS trống và `brand.css` giữ nguyên hiệu lực. Khẩu hiệu do quản trị org
  gõ đi qua `css_string` như trước, ký tự đóng chuỗi CSS thành mã hex.

**Mẫu cài.** `make preset-export` đọc thêm bản ghi của tenant: có bản ghi thì ghi `branding.json` vào thư mục thương
hiệu của mẫu, logo tải lên tải qua đường công khai và lưu thành `logo.<đuôi>`. Không có bản ghi thì mẫu không đổi byte
nào, nên bài xuất lại của CI vẫn đòi `git diff` rỗng.

## Hệ quả

- Quản trị org đổi tên, khẩu hiệu, logo, màu của bản cài mà không cần người vận hành; trang chào, giao diện, manifest
  và trang đăng nhập đổi ở lần tải trang sau. Bản cài không có bản ghi chạy đúng như trước.
- Khi chưa có bản ghi, mỗi lần mở trang có thêm một yêu cầu `/v1/branding` (404) trước `/branding.json`.
- `manage-realm` rộng hơn việc cần: ai lấy được `BRAND_ADMIN_CLIENT_SECRET` (đọc `.env`, chạy mã trong container
  workflow-api) sửa được mọi cài đặt của realm `mortise`, kể cả luồng đăng nhập. Mã chỉ gửi hai trường tên. Thiếu
  secret thì thương hiệu vẫn lưu, trang báo tên trên trang đăng nhập chưa đổi.
- Sửa tên realm trên trang quản trị Keycloak không qua bản ghi: lần lưu hay `make seed` sau đặt lại theo bản ghi.
- Biểu tượng tab của trang đăng nhập (route `login-favicon`) và biểu tượng PNG của manifest vẫn lấy tệp trong thư mục
  thương hiệu; logo tải lên chưa thay chúng. Đây là phần còn lại.
- Bản cài dựng trước bản ghi này có `.env` không có `MORTISE_ORG_TENANT`: `make env` thêm `tinh-mau`. Bản cài công ty
  dựng trước đó phải chạy lại `make install PRESET=dien-mat-troi` hay sửa biến thành `dmt`, rồi `make up`.
- Xuất mẫu ghi `branding.json` theo định dạng JSON thụt hai khoảng, có thể khác cách viết tay của tệp cũ. Tệp
  `logo.*` cũ trong thư mục mẫu không bị xóa; lệnh báo để người xuất tự xóa, vì nginx lấy `logo.svg` trước làm biểu
  tượng tab.
- Kiểm: `make test` (`test_brand_routes.py`, `test_brand_schemas.py`, `test_brand_logo.py` của files-api),
  `make web-check` (`brandingAdmin.test.ts`, `BrandingParts.test.tsx`, `branding.test.ts`, `manifest.test.ts`),
  `core/postgres/tests/org_branding.sql` (chạy trong `make smoke`; đã chạy trên PostgreSQL 18 cục bộ với các migration
  của lõi ngày 2026-12-03, 9 ca qua), `make smoke` (route công khai, CSS của trang đăng nhập, tên realm theo thương hiệu
  đang dùng), `make e2e` (`branding.spec.ts`). Smoke và e2e chưa chạy trên lõi thật lúc viết bản ghi này.
