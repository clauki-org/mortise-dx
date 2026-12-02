<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0076. Trang đăng nhập tiếng Việt mang thương hiệu của bản cài: theme Keycloak chỉ CSS, màu sinh khi seed

- Trạng thái: Chấp nhận
- Ngày: 2026-11-29
- Bổ sung bởi: [ADR 0108](0108-org-branding-page.md) (màu, logo, khẩu hiệu theo bản ghi lúc chạy; tên theo bản ghi khi seed)

## Bối cảnh

Trang đăng nhập là trang Keycloak, không phải trang của giao diện Tầng 2. Trước quyết định này nó dùng theme mặc
định `keycloak.v2`, tiếng Anh, nền và logo Keycloak; chỉ tên org là của bản cài (seed đặt `displayName`, ADR 0058).
Hai bản cài cạnh nhau phải cho hai trang đăng nhập khác nhau theo `branding.json` của mỗi bản (ADR 0043, ADR 0063),
cùng một mã nguồn, không viết cứng cho một org.

Đã kiểm trong image `quay.io/keycloak/keycloak:26.7.5` (giải nén jar theme và jar `server-spi`, 2026-11-29):

- Jar theme có `theme/keycloak.v2/login` (`parent=base`, `styles=css/styles.css`, `darkMode=true`, không có
  `scripts`) và bản dịch `theme/base/login/messages/messages_vi.properties`. So khóa với `messages_en.properties`, bản
  vi chỉ thiếu `delegationScopeConsentText` và `didExistsMessage`, không khóa nào của trang đăng nhập, OTP hay
  Passkey; nên theme không có tệp `messages` riêng.
- CSP mặc định của Keycloak (`ContentSecurityPolicyBuilder`) chỉ có `frame-src`, `frame-ancestors`, `object-src`;
  realm không đặt `browserSecurityHeaders`. Tải CSS của theme và ảnh `/brand/logo.svg` cùng origin không bị chặn.
- PatternFly 5 trong jar vendor dựng lưới hai cột của trang đăng nhập chỉ từ 1200px; dưới đó thẻ chiếm cả bề ngang.

Các lựa chọn để đưa màu và logo vào trang:

1. Script trong theme đọc `/branding.json` lúc chạy. Không cần bước sinh tệp, nhưng phải viết lại phần đọc và
   kiểm tương phản của `branding.ts` bằng JavaScript không có kiểm thử, trang nháy màu mặc định ở mỗi bước đăng nhập,
   và smoke không kiểm được màu bằng curl.
2. Sinh tệp CSS vào thư mục thương hiệu (`MORTISE_BRANDING_DIR`). Thư mục đó có thể là của người vận hành, chỉ đọc,
   và thư mục mặc định được chép vào image web.
3. Sinh tệp CSS vào thư mục theme trong checkout, khi `make seed`. Mỗi bản cài là một checkout (ADR 0058) nên mỗi
   bản có tệp riêng.

## Quyết định

- Theme `mortise` ở `core/keycloak/themes/mortise/login/`: `parent=keycloak.v2`, chỉ thêm CSS, không chép hay sửa
  mẫu trang (ftl) của Keycloak. Id ô nhập và nút (`#username`, `#password`, `#otp`, `#kc-login`, `#try-another-way`)
  giữ nguyên. compose gắn thư mục chỉ đọc vào `/opt/keycloak/themes/mortise`.
- `mortise.css` đổi nền ảnh tối thành nền trang của bản cài, tô nút chính, liên kết, viền thẻ bằng màu chính và vẽ
  logo phía trên tên org. Mọi giá trị đọc qua `var(--mortise-*, <mặc định>)`, mặc định là blue sắc 8 như giao diện.
- `make seed` và `make up` (qua `scripts/compose.sh`, cho checkout mới hay bản khôi phục chưa seed) gọi
  `scripts/login-brand.py` sinh `brand.css` (lựa chọn 3, gitignore) chỉ khai biến: màu chính sắc 8,
  di chuột sắc 9, nền trang (`gray`, `white`, hay sắc 0 với `tint`), logo nếu khai. Bảng màu có tên lấy sắc của
  Mantine 9.8.0; mười sắc tự khai lấy chỉ số 0, 8, 9. Chữ trắng trên sắc 8 hay 9 dưới 4,5:1 thì dùng màu mặc định và
  báo khi seed.
- Realm: `loginTheme: mortise`, `internationalizationEnabled: true`, `supportedLocales: ["vi"]`, `defaultLocale: vi`,
  trong tệp realm và trong seed (realm đã có thì `--import-realm` bỏ qua tệp). Chỉ một ngôn ngữ: bộ chọn ngôn ngữ
  mặc định của Keycloak (`DefaultLocaleSelectorProvider`) xét cả `Accept-Language` của trình duyệt, nên có thêm `en`
  thì trình duyệt tiếng Anh có thể nhận trang tiếng Anh; smoke gửi `Accept-Language` tiếng Anh để kiểm điều này.
- `darkMode=false`: màu thương hiệu chỉ được đo trên nền sáng.

Tương phản đo ngày 2026-11-29 bằng công thức độ chói tương đối của WCAG 2 (hàm `luminance` của
`scripts/login-brand.py`): chữ trắng trên nút của bản mặc định và `chinh-quyen` (blue sắc 8 `#1971c2`) 5,02:1, di
chuột (`#1864ab`) 6,09:1; `dien-mat-troi` (`#ad4708`) 5,70:1, di chuột (`#8f3906`) 7,62:1; liên kết cùng màu trên thẻ
trắng cùng các tỉ số đó. Tên org `#212529` trên nền `#f8f9fa` 14,63:1, trên `#fff3e3` 14,09:1. Mọi bảng màu có tên được
phép đạt từ 5,02:1 (blue) trở lên ở sắc 8.

## Hệ quả

- Hai bản cài cho hai trang đăng nhập khác tên, logo, màu từ cùng mã nguồn; đổi `branding.json` thì chạy lại
  `make seed`. Hồ sơ `dev` của Keycloak (`start-dev`) tắt bộ đệm theme (`application.properties` trong jar
  `keycloak-quarkus-server`: `cache-themes=false`, `cache-templates=false`, `static-max-age=-1`) nên không phải khởi
  động lại. Khi chuyển sang `start` thì bộ đệm bật: đổi `brand.css` cần khởi động lại Keycloak, và trình duyệt có thể
  giữ tệp cũ theo thời hạn của Keycloak.
- `brand.css` là tài nguyên bắt buộc của trang đăng nhập (smoke đòi mọi CSS của trang trả 200), nên phải sinh trước
  khi smoke chạy; `make up` và `make seed` đều sinh. Bản cài chỉ dựng lại container mà không seed thì realm cũ không
  có theme, bài smoke mới báo lỗi; máy chủ demo chạy `make seed` sau mỗi lần dựng (`deploy/pull-deploy.sh`).
- Bảng sắc độ của Mantine chép trong `login-brand.py`; nâng Mantine mà đổi bảng màu thì phải chép lại.
- Không còn chọn được tiếng Anh trên trang đăng nhập.
- `make smoke` kiểm trang đăng nhập khi trình duyệt xin tiếng Anh vẫn có `lang="vi"`, nhãn "Mật khẩu", và `brand.css`
  mà trang tải có đúng màu chính sinh từ thương hiệu; e2e `login-page.spec.ts` kiểm tên org từ `/branding.json`,
  tiếng Việt và không tràn ngang ở 360px. Chưa chạy trên lõi lúc viết: chờ `make seed`, `make smoke`, `make e2e` ở
  hai bản cài, và xem bằng mắt logo cùng màu trên cả hai.

## Bổ sung: kiểu "cổng thông tin" (2026-11-29)

Trang đăng nhập theo cùng kiểu với trang chào của ADR 0077, vẫn chỉ bằng CSS: nền sắc 0 của màu chính có lưới chấm
nhạt (trang trí, không mang chữ), logo và tên org phía trên thẻ trắng viền mảnh bo góc theo `radius`, ô nhập viền gray.6
đủ bốn cạnh (3,32:1 trên trắng), nút "Thử cách khác" kiểu nút light, lỗi thành khối đỏ nhạt (`#8d1d1d` trên `#fff5f5`,
8,44:1). `login-brand.py` sinh thêm `--mortise-tint`, `--mortise-radius`, `--mortise-radius-card`,
`--mortise-secondary-background` (sắc 0 của màu phụ, không khai thì màu chính) và `--mortise-secondary-text` (sắc 9 nhân
0,7 như `darken` của theme.ts); chữ nút phụ dưới 4,5:1 thì dùng màu chính và báo khi seed. Đo ngày 2026-11-29 bằng
`contrast` của `login-brand.py`: chữ nút phụ trên nền nút 8,71:1 (blue) tới 11,66:1 (dark) với sáu bảng màu có tên,
indigo của `dien-mat-troi` 9,36:1; tên org `#212529` trên sắc 0 của blue 13,89:1. Trang không có dòng phụ đề dưới tên
org: CSS chỉ chèn được chữ cố định hay chữ sinh vào brand.css, mà tên org đã là tên đầy đủ của bản cài.

## Bổ sung: chia đôi màn hình, câu chữ và phông riêng (2026-11-29)

Trang đăng nhập đổi theo kiểu trang bìa của trang chào (ADR 0077), vẫn không có tệp `.ftl` riêng và giữ mọi id.

- Bố cục: cột trái nền sắc 9 có logo, tên org, khẩu hiệu và hình minh họa của bản cài; cột phải là biểu mẫu trên nền
  trắng, không có thẻ. Dưới 62em cột trái thu thành dải tên trên đầu trang. Vòng tiêu điểm đổi sang màu chữ (gray.9),
  để với màu chính đỏ ô đang chọn không trông như ô lỗi. Nút hiện mật khẩu nằm trong ô; "Đăng nhập bằng cách khác" là
  liên kết dưới đường kẻ "hoặc"; sai tên hoặc mật khẩu thì khối lỗi lên đầu biểu mẫu và cả hai ô viền đỏ (dùng
  `:has()`, trình duyệt cũ giữ kiểu của PatternFly).
- Theme có `messages/messages_vi.properties` đè năm câu của bản dịch có sẵn: `loginAccountTitle` "Đăng nhập",
  `usernameOrEmail`, `username` "Tên đăng nhập", `invalidUserMessage`, `doTryAnotherWay` "Đăng nhập bằng cách khác".
  Nhãn "Mật khẩu" giữ nguyên. Hai chuỗi cố định nằm trong CSS ("Dùng tài khoản do đơn vị cấp.", "hoặc") vì realm chỉ
  có tiếng Việt; không chuỗi nào mang thông tin bắt buộc.
- Phông Be Vietnam Pro (400, 600, 800; ba bộ ký tự) chép từ `@fontsource/be-vietnam-pro` 5.3.0 vào
  `resources/fonts/`, OFL-1.1 khai trong `REUSE.toml`. Bốn hình nét mảnh của Tabler Icons (MIT) nhúng trong
  `mortise.css` dưới dạng mặt nạ `data:`.
- `login-brand.py` ghi thêm `--mortise-accent` (sắc 4 của màu phụ, `PALETTES` chép thêm cột sắc 4),
  `--mortise-illustration` và `--mortise-illustration-accent`, `--mortise-tagline` và `--mortise-note` (chuỗi CSS,
  `\`, `"`, xuống dòng, `<`, `>`, `&` thành mã hex; `scripts/contracts.sh` kiểm), `--mortise-font` khi `font: system`,
  `--mortise-logo-size: 3.5rem`; bỏ `--mortise-logo-gap` và `--mortise-secondary-background`. Thiếu biến nào thì
  `mortise.css` dùng mặc định: blue, hình `geometric`, không khẩu hiệu.
- Kiểm trên bản chụp DOM của trang đăng nhập Keycloak 26.7.5 với CSS thật của theme (2026-11-29): phông nạp đúng,
  không tràn ngang ở 390px. Màn mã OTP, màn chọn cách đăng nhập và màn Passkey chưa xem trên lõi chạy thật.

