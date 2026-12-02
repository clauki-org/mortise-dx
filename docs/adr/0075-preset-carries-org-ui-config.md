<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0075. Công thức cài mang cấu hình giao diện của org

- Trạng thái: Chấp nhận
- Ngày: 2026-11-29

## Bối cảnh

Quản trị org chỉnh giao diện ngay trên bản cài đang chạy, trong ba bảng:

- phần chỉnh cấu hình (`platform.config_overrides`, ADR 0060);
- định nghĩa trường tùy chỉnh (`platform.custom_fields`, ADR 0059);
- gói bật, tắt (`platform.app_states`, ADR 0065).

Ba bảng này chỉ nằm trong CSDL của bản cài đó. Mẫu cài (`presets/<mẫu>/preset.yaml`, ADR 0058) mang gói, thương
hiệu, tenant và dữ liệu demo, nhưng không mang phần đã chỉnh. Org thứ hai cài cùng mẫu chỉ nhận cấu hình mặc định của
gói, và muốn có cùng giao diện thì phải chỉnh tay lại từng mục.

Các cách đã xét:

- **Chép bản sao lưu CSDL sang org khác.** Bản sao mang luôn dữ liệu, tài khoản và nhật ký của org gốc.
- **Ghi thẳng vào bảng, bỏ qua kiểm tra.** Nhanh, nhưng một dòng sai (đích không còn trong cấu hình gốc, trường bắt
  buộc bị ẩn, gói cần gói đang tắt) vào được CSDL mà không ai báo.
- **Đi qua GraphQL bằng tài khoản quản trị org.** Đúng đường của giao diện. Nhưng mẫu `chinh-quyen` dùng tenant gốc
  `tinh-mau` do `make seed` tạo, nên mẫu không có tài khoản quản trị nào để đăng nhập.
- **Ghi bằng SQL qua trigger kiểm của CSDL.** Mỗi bảng đã có trigger kiểm mọi lần ghi, kể cả đường ghi khác Hasura:
  `config_overrides_guard`, `custom_fields_guard`, `app_states_guard`. Mẫu cài chỉ phải khai dữ liệu.

## Quyết định

Chọn cách thứ tư.

**Ba khóa mới trong `preset.yaml`** (`contracts/preset.schema.json`). Mỗi khóa xếp theo mã tenant gốc, nên một mẫu
mang được cấu hình của nhiều org, và xuất cấu hình của một org không đụng tới phần của org khác.

- `overrides.<tenant>`: danh sách `{app, item, kind, target, value}`. Bỏ `target` là chính mục menu. Schema kiểm dạng
  của `value` theo `kind`, giống `platform.config_override_value_problem`.
- `custom_fields.<tenant>`: danh sách `{app, source, code, label, kind, choices, required}` theo thứ tự tạo, vì giao
  diện xếp trường theo lúc tạo.
- `apps.<tenant>`: `{<gói>: true | false}`. Gói không khai là đang bật.

**Kiểm tĩnh ở `make check-fast`** (`scripts/preset_config.py`), phần schema không tự kiểm được:

- gói có trong `packages` của mẫu (hay `core` với mục của `scripts/core-menu.yaml`);
- mục hay khối có trong `app.yaml` của gói;
- bảng của trường tùy chỉnh được gói bật bằng `custom_fields_attach` trong migration của gói;
- không trùng phần chỉnh hay mã trường;
- gói đang bật không cần gói khai tắt.

Đích có trong cấu hình gốc của mục hay không thì chỉ trigger của CSDL kiểm, lúc cài. Mẫu thật trong `presets/` phải
viết đúng dạng bộ xuất ghi ra: `check-fast` đọc lại thành dòng, xuất vào bản sao và so từng byte.

**Áp khi cài.** `make install PRESET=<mẫu>` chạy `scripts/preset-config.py apply` sau dữ liệu demo, vì trường tùy
chỉnh bắt buộc áp trước thì trigger từ chối dòng demo thiếu trường đó.

- Mỗi dòng là một câu `INSERT` qua psql, nên trigger kiểm như khi quản trị org chỉnh trên giao diện. Dòng bị từ chối
  thì lệnh dừng và báo vị trí trong tệp (ví dụ `overrides.dmt[2]`), nội dung dòng và lời của trigger.
- Thứ tự ghi:
  - trường tùy chỉnh trước, theo thứ tự khai;
  - phần chỉnh `block` trước các phần chỉnh khác, vì kiểu, thứ tự của khối thêm chỉ nhận khi khối đã có;
  - gói bật theo thứ tự gói cần trước, gói tắt theo thứ tự ngược lại.
- Dòng đã có thì giữ nguyên (`ON CONFLICT DO NOTHING`), như `make seed` với bảng phân cấp. Cài lại mẫu không xóa
  phần quản trị org đã chỉnh sau đó; dòng có trong CSDL mà không có trong mẫu cũng không bị xóa.
- Tenant chưa có hay có tenant cha thì dừng trước khi ghi.

**Xuất từ bản cài đang chạy.** `make preset-export TENANT=<tenant gốc> OUT=presets/<mẫu>` đọc ba bảng của tenant gốc
đó và ghi vào `preset.yaml` của thư mục.

- Chỉ thay ba khóa, và trong mỗi khóa chỉ phần của tenant đó. Phần còn lại của tệp (header SPDX, chú thích, khóa
  khác) giữ nguyên từng byte. Chú thích viết tay bên trong ba khóa thì mất ở lần xuất sau.
- Thứ tự cố định: phần chỉnh theo gói, mục, loại, đích; trường tùy chỉnh theo bảng, lúc tạo, mã; gói theo tên. Hai lần
  xuất trên cùng CSDL ra cùng văn bản.
- Dòng của gói không có trong `packages` của mẫu bị bỏ, kèm lời báo.
- Thư mục chưa có `preset.yaml` thì tạo mẫu tối thiểu: gói đang cài, thương hiệu đang dùng chép sang `brand/`.
- Không xuất: dòng dữ liệu của gói, giá trị của trường tùy chỉnh trong dòng (cột `custom`), người dùng và tài khoản,
  tenant con, bảng phân cấp thẩm quyền, chính sách đăng nhập, settings của gói, thương hiệu của mẫu đã có, nhật ký.

## Hệ quả

- Org thứ hai cài cùng mẫu nhận đúng nhãn, cột, khối, trường và gói bật tắt của org gốc mà không chỉnh tay.
- Dòng sai bị CSDL từ chối lúc cài, không bị bỏ qua lặng lẽ. Lệnh dừng giữa chừng thì các dòng đã ghi vẫn ở đó; sửa
  tệp rồi chạy lại.
- Nhật ký (ADR 0009) ghi các dòng do bộ cài thêm với tenant là tenant gốc, nhưng không có người dùng của giao diện.
- CI có job riêng: cài `dien-mat-troi` trên máy trắng, `make smoke`, xuất lại cấu hình của `dmt` và `git diff` phải
  rỗng.
- Muốn mẫu thay phần đã chỉnh trên một bản cài đang chạy thì phải xóa dòng đó (nút "Về mặc định") rồi cài lại.

## Bổ sung: xuất, nhập trên trang "Ứng dụng" (2026-11-29)

Quản trị org xuất, nhập ba khóa trên giao diện, không cần lệnh trên máy chủ. Trạng thái: đã viết, kiểm bằng
`make web-check`; bài e2e `config-transfer.spec.ts` chưa chạy trên lõi.

- **Xuất** đọc `platform_config_overrides`, `platform_custom_fields`, `platform_app_states` (bảng gốc, không phải
  view: view gói coi gói không có dòng là đang bật) qua GraphQL bằng vai trò `tenant_admin`, rồi ghi ba khóa theo
  đúng thứ tự, cột bỏ trống và dạng YAML 1.1 của `sections()` (`platform/web/src/configTransfer.ts`). Dòng của gói
  không còn cài bị bỏ, như `make preset-export` bỏ dòng của gói không có trong `packages`. Khác một chỗ: chuỗi dài
  không gập dòng, vì PyYAML gập ở chỗ khác thư viện `yaml` của giao diện; giá trị đọc ra như nhau. Luật YAML 1.1 của
  thư viện được chỉnh theo PyYAML (`platform/web/src/yaml11.ts`): `y`, `n`, `1e3` là chữ, `yes`, `on` là true.
  Org chưa chỉnh gì xuất ra `{}`; nhập lại tệp đó không có thay đổi.
- **Kiểm tệp** viết tay trong `configTransferCheck.ts`, không nạp `contracts/preset.schema.json` lúc chạy: image của
  giao diện dựng với ngữ cảnh `platform/web`, không có `contracts/`. Bài kiểm đơn vị chạy cả schema (bằng
  `@cfworker/json-schema`) và bộ kiểm viết tay trên ví dụ của `contracts/` và các dòng biến thể, so kết luận từng dòng.
  Thêm hai luật không trùng của `problems()`. Luật cần repo (mục có trong `app.yaml`, bảng đã bật trường tùy chỉnh) để
  trigger của CSDL kiểm.
- **Tenant của tệp:** phần của tenant đang đăng nhập nếu tệp có; không thì tệp phải chỉ có một tenant, và phần đó áp
  cho org đang đăng nhập. Hasura đặt `root_tenant_id` từ token, nên tệp không ghi được vào org khác.
- **Nhập** cùng nghĩa với `apply`: chỉ thêm dòng chưa có (`on_conflict` với `update_columns: []`, tức `ON CONFLICT DO
  NOTHING`), dòng đã có giữ nguyên kể cả khi tệp ghi giá trị khác, không xóa dòng nào. Cùng thứ tự với `steps()`. Mục
  của gói chưa cài ở bản cài đó bị bỏ qua và liệt kê, thay vì để trigger từ chối. Mỗi dòng một request: một request
  cho cả tệp là một giao dịch, dòng bị từ chối làm dòng trước quay lui. Dòng đầu tiên bị từ chối thì dừng, báo vị trí,
  số dòng, lời của CSDL và các dòng đã ghi.
- **Quyền:** không thêm. `tenant_admin` đã có quyền `insert` trên ba bảng, và quyền `update` mà theo tài liệu của Hasura
  vai trò cần có để dùng `on_conflict`; quyền đọc bảng gốc đủ cho xuất. Chưa thử trên lõi đang chạy: bài e2e kiểm.
  Mọi quyền vẫn lọc theo tenant gốc trong token và đòi tenant không có cha.
- **Hệ quả:** nhập không lấy lại được giá trị cũ của một mục đã chỉnh khác đi; phải "Về mặc định" mục đó trước. Trạng
  thái gói đã có dòng cũng không đổi qua nhập. Nếu cần nhập ghi đè thì đó là quyết định mới, đổi cả `apply`.
