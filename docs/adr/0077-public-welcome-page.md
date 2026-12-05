<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0077. Trang chào công khai dựng từ thương hiệu của bản cài, danh sách ứng dụng là tệp tĩnh

- Trạng thái: Chấp nhận
- Ngày: 2026-11-29
- Sửa đổi bởi: [ADR 0116](0116-demo-one-province-two-communes.md) (từ 2026-12-04 tenant gốc demo của lõi chỉ
  còn `tinh-mau`)

## Bối cảnh

Khách mở địa chỉ của một bản cài khi chưa đăng nhập chỉ thấy tên org, một câu và nút "Đăng nhập". Mỗi org cần một
trang chào riêng (giới thiệu, ứng dụng đang dùng, liên hệ, giờ làm việc) mà vẫn cùng một mã nguồn; nội dung phải đến
từ cấu hình của bản cài như tên, logo, màu (ADR 0043, ADR 0063).

Khách không có token. Mọi API dưới `/v1` đòi token tại cổng (ADR 0006, `make smoke` kiểm), và trạng thái bật, tắt
gói nằm trong `platform.app_states` theo từng tenant gốc (ADR 0065). Các lựa chọn để trang có danh sách ứng dụng:

1. Vai trò ẩn danh của Hasura đọc `platform.apps`. Phải mở một route `/v1` không token và thêm quyền không lọc theo
   tenant, trái với luật quyền của `make check-fast`; một lỗi khai báo quyền sau này là lộ dữ liệu cho bất kỳ ai.
2. Ghi danh sách vào `branding.json`. Người vận hành phải sửa tay mỗi lần cài, gỡ gói, và hai nơi lệch nhau.
3. Sinh một tệp tĩnh từ CSDL khi seed, cài và gỡ gói, nginx phục vụ như `/branding.json`.

## Quyết định

- Chọn cách 3. `scripts/welcome-apps.sh` ghi `platform/web/welcome/apps.json` (`contracts/welcome-apps.schema.json`),
  compose gắn thư mục vào web, nginx phục vụ ở `/welcome/apps.json`. Tệp chỉ có `name`, `description` và `icon` của
  `app.yaml`; schema không cho trường khác, nên không có mã tenant hay dữ liệu của gói. `make seed`, `make
  app-install`, `make app-uninstall` sinh lại; `make up` chỉ tạo tệp rỗng khi chưa có, để thư mục không thuộc root
  và nginx không trả 404 trên checkout chưa seed. Thư mục nằm trong checkout, không trong `MORTISE_BRANDING_DIR`: thư
  mục thương hiệu là tệp trong git của mẫu cài, và `platform/web/brand/` được chép vào image.
- "Ứng dụng đang mở" là gói đã cài và còn bật ở ít nhất một org (tenant gốc). Một bản cài có thể có nhiều org
  (`make seed` tạo `tinh-mau` và `tinh-khac` ở mọi bản cài, mẫu `dien-mat-troi` thêm `dmt`) và mẫu cài không khai
  org chính, nên không chọn theo một org. Gói
  mọi org đã tắt thì không còn ai dùng nên không hiện. Bản cài chưa có org nào thì hiện mọi gói đã cài.
- `branding.json` có mục tùy chọn `welcome`: `intro`, `note` (dòng chân trang), `contacts` (nhãn, giá trị),
  `hours`, `links` (nhãn, URL chỉ `https://`). Mục sai thì giao diện bỏ cả tệp như trường sai khác. Liên hệ hiện
  thành chữ, không thành liên kết `tel:` hay `mailto:`. Không có mục `welcome` thì trang vẫn đủ đầu trang, câu mời đăng nhập và chân trang.
- Trang chào (`platform/web/src/Welcome.tsx`) thay màn chờ đăng nhập, theo kiểu "cổng thông tin": đầu trang trắng
  có logo, tên và một nút "Đăng nhập"; phần chào có tiêu đề cấp 1 duy nhất, lối tới ứng dụng và liên hệ, hình trang trí
  SVG theo màu chính; dải ghi số ứng dụng đếm từ tệp công khai cùng hai tính chất của nền tảng (một tài khoản cho mọi
  ứng dụng, dữ liệu trên máy chủ của đơn vị), không có số chưa đo; thẻ ứng dụng; khối liên hệ một thẻ ba cột. Trang có
  đúng một nút "Đăng nhập": bài e2e tìm nút theo vai trò và tên, Playwright so tên theo chuỗi con nên nút thứ hai cùng
  chữ làm hỏng các bài đăng nhập; lối tới ứng dụng là liên kết.
- Chữ đặt trên nền trang, thẻ trắng, hay nền sắc 0 của màu chính ở phần chào. `themeContrast.ts` đo liên kết và chữ
  phụ trên cả ba nền với mọi thương hiệu được nhận (ADR 0063), nên bộ màu dưới AA trên sắc 0 bị bỏ như cặp sai khác.
- Gói khai `icon` tùy chọn trong `app.yaml`, một ý nghĩa trong danh mục đóng (tòa nhà, kho hàng, danh sách việc, bảng
  tin, thư mục, dụng cụ, giấy tờ, biểu đồ; từ 2026-12-05 thêm xe, lịch, nhóm người, phiếu, bản đồ, sổ sách, tiền, sức
  khỏe, mỗi gói một nghĩa, [ADR 0088](0088-declarative-data-model.md)), riêng với danh mục icon của menu (ADR
  0044). Bộ cài ghi vào cột `platform.apps.icon`, `welcome-apps.sh` đưa vào tệp công khai, giao diện đổi thành hình
  Tabler nhập tĩnh như `menuIcons.tsx`. Tệp công khai không mang được tên hình tùy ý; giá trị lạ chỉ làm thẻ dùng hình chung.
- Chân trang ghi "Vận hành trên Mortise DX" và `welcome.note` nếu khai. Dòng ghi chú là của bản cài, không viết cứng
  trong giao diện; không khai thì không có. Hai mẫu cài demo không khai.

## Hệ quả

- Không thêm route hay quyền nào dưới `/v1`; `make smoke` kiểm hai tệp công khai đọc được không token, đúng schema,
  và `/v1/graphql` không token vẫn 401.
- Danh sách có thể cũ: quản trị org bật, tắt gói trên trang "Ứng dụng" thì tệp không sinh lại cho tới lần `make seed`,
  `make app-install` hay `make app-uninstall` sau. Sinh lại ngay khi bật, tắt cần một dịch vụ ghi tệp theo sự kiện của
  CSDL; chưa làm. Sau `make restore` danh sách rỗng tới lần `make seed` đầu.
- Tenant demo của lõi là org ở mọi bản cài, nên gói chỉ bị org của mẫu cài tắt (ví dụ `dmt` tắt một gói) vẫn hiện
  trên trang chào; gói chỉ biến mất khi mọi org, kể cả org demo, đã tắt. Chọn theo org của mẫu cài cần mẫu cài khai
  org chính; chưa làm.
- Tên và mô tả của gói thành thông tin công khai của bản cài: gói không nên ghi trong `description` điều org không
  muốn khách đọc.
- `nginx.conf` nằm trong image web, và thư mục mới gắn vào container: bản cài đang chạy phải dựng lại image và
  container web (`docker compose build web`, rồi `make up`, cũng áp migration thêm cột `icon`), cài lại các gói
  (`make app-install APP=<gói>`) để ghi `icon`, rồi `make seed` để có danh sách.

## Bổ sung: kiểu trang bìa (2026-11-29)

Trang chào đổi sang kiểu trang bìa của một tổ chức; dữ liệu vẫn chỉ đến từ hai tệp công khai.

- Bìa nền sắc 9 của màu chính: tên org, tiêu đề cấp 1, giới thiệu, nút "Đăng nhập" trắng (vẫn là nút duy nhất mang chữ
  đó), hình minh họa bên phải cột chữ. Đầu trang chỉ còn tên và hai liên kết trong trang. Dưới bìa là ba điểm nổi bật
  và danh mục ứng dụng chỉ có hình và tên; liên hệ, giờ làm việc, liên kết vào chân trang đậm (sắc 9 pha 62%
  `#0b0d12`). Bỏ dải số ứng dụng, thẻ có mô tả và khối liên hệ ba cột: mô tả bị cắt giữa chừng, số ứng dụng không giúp
  khách làm gì.
- Ba trường tùy chọn mới trong `welcome`: `tagline` (1 đến 80 ký tự, tiêu đề cấp 1; không khai thì "Chào mừng đến với"
  và tên ngắn), `highlights` (tối đa ba `{title, text}`; không khai thì ba tính chất cố định của nền tảng),
  `illustration` (`geometric` mặc định, `horizon`, `landscape`). Hình là SVG tĩnh đóng gói cùng `welcome.css` và
  `mortise.css` dưới dạng `data:`, lớp nền chỉ dùng trắng, đen trong suốt nên hợp với màu đậm nào; lớp nhấn tô bằng sắc
  4 của `secondary_color`, không khai thì sắc 0 của màu chính. Màu nhấn chỉ vẽ hình và vạch, không là màu chữ: vàng
  trên trắng chỉ 1,69:1 (`#f5c021`) và 1,48:1 (`#ffcf1f`), đo bằng công thức WCAG 2 ngày 2026-11-29.
- `themeContrast.ts` đo thêm chữ trắng và chữ sắc 0 trên sắc 9, chữ sắc 9 trên nút trắng và trên sắc 0 khi di chuột,
  chữ trắng và chữ phụ trên chân trang; sắc độ tự khai dưới AA ở các cặp này làm giao diện bỏ cả tệp như cặp khác.
- Giao diện phải phát hành trước tệp thương hiệu dùng trường mới: giao diện cũ gặp khóa lạ trong `welcome` sẽ bỏ cả
  tệp thương hiệu.
