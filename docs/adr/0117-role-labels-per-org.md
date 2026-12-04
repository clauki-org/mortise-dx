<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0117. Tên gọi vai trò theo org, và danh sách tài khoản demo chỉ có tài khoản của org

- Trạng thái: Chấp nhận
- Ngày: 2026-12-04
- Bổ sung: [ADR 0043](0043-design-tokens-and-install-branding.md) (thương hiệu theo bản cài),
  [ADR 0108](0108-org-branding-page.md) (bản ghi thương hiệu của org)
- Sửa đổi: [ADR 0113](0113-demo-account-list-behind-pin.md) (danh sách tài khoản demo)

## Bối cảnh

Vai trò `user` của lõi có ba tên ở ba chỗ: "Người dùng" trong danh sách tài khoản demo của trang đăng nhập, "Cán bộ"
trên trang "Người dùng", câu báo lỗi của biểu mẫu và trang chào. `rollup_reader` cũng có ba tên. "Cán bộ" là cách gọi
của cơ quan nhà nước: trên bản cài của công ty (mẫu `dien-mat-troi`) người xem đọc thấy từ đó ở trang quản trị tài
khoản. Tên viết cứng trong `platform/` còn trái ranh giới của AGENTS.md: Tầng 2 không chứa từ của lĩnh vực nào.

Danh sách tài khoản demo ([ADR 0113](0113-demo-account-list-behind-pin.md)) liệt kê mọi tài khoản `make seed` tạo.
Tài khoản demo của lõi (Tỉnh Thanh Lam và hai xã) có ở mọi bản cài vì `make smoke` và e2e đăng nhập bằng chúng, nên
trang đăng nhập của công ty hiện cả bốn nhóm: công ty, tỉnh, hai xã. Người xem tưởng hai org dùng chung một bản cài.

Đã xét ba chỗ đặt tên vai trò:

- Trường mới trong `preset.yaml`, bộ cài ghi vào `.env`: workflow-api đọc được, nhưng giao diện là tệp tĩnh không đọc
  `.env`, phải thêm một đường API hay sinh tệp lúc dựng.
- Bảng trong CSDL chỉnh trên giao diện: thêm migration, quyền, trang, cho một chuỗi ít khi đổi.
- Trường trong `branding.json`: giao diện đã đọc tệp này trước lần vẽ đầu, workflow-api đã gắn thư mục thương hiệu
  (`BRANDING_FILE`), mẫu cài đã có thư mục thương hiệu riêng, và trang "Thương hiệu" lưu bản ghi bằng chính nội dung tệp.

## Quyết định

- `branding.json` có trường tùy chọn `role_labels` (`contracts/branding.schema.json`): tên của `user`, `manager`,
  `tenant_admin`, `rollup_reader`, mỗi tên 1 đến 40 ký tự, khóa lạ thì cả tệp sai. Khóa không ghi dùng tên trung tính:
  Thành viên, Người duyệt, Quản trị đơn vị, Xem số tổng hợp.
- Mẫu `chinh-quyen` ghi `user` là "Cán bộ", mẫu `dien-mat-troi` ghi "Nhân viên". Mẫu `blank` và bản cài không mẫu
  dùng tên trung tính "Thành viên".
- Giao diện đọc tên khi đọc thương hiệu, ghi vào `platform/web/src/roleLabels.ts` trước lần vẽ đầu. Mọi chỗ hiện tên
  vai trò của lõi gọi `roleLabel`, kể cả câu giữa đoạn (viết thường chữ đầu) và câu mặc định của trang chào. Vai trò do
  gói đặt vẫn hiện đúng mã.
- workflow-api đọc tên theo cùng thứ tự từng khóa: bản ghi của trang "Thương hiệu", rồi tệp, rồi tên trung tính
  (`app/role_labels.py`). `POST /v1/demo-accounts` trả thêm `role_labels`, khung "Tài khoản demo" của trang đăng nhập
  dùng tên đó; quản trị đơn vị gốc vẫn ghi "Quản trị tổ chức". `/v1/branding` ghép `role_labels` của tệp vào bản ghi
  thiếu trường này, để bản ghi lưu trước khi có trường không làm mất tên của mẫu cài.
- Bản cài có `MORTISE_ORG_TENANT` chỉ liệt kê tài khoản demo của đơn vị gốc đó và mọi đơn vị con (truy vấn đệ quy trên
  `core.tenants`). Bản cài chưa khai org vẫn liệt kê mọi tài khoản demo. Tài khoản demo của lõi vẫn được tạo, chỉ
  không hiện trong danh sách.

## Hệ quả

- Bản cài `chinh-quyen` (org `tinh-mau`) giữ nguyên danh sách, trang đăng nhập đổi "Người dùng" thành "Cán bộ". Bản
  cài `dien-mat-troi` chỉ còn ba tài khoản của công ty, trang "Người dùng" ghi "Nhân viên".
- Bản cài `blank` có tài khoản demo của lõi (`DEMO_ACCOUNTS=on`) thấy danh sách rỗng tới khi org có tài khoản demo;
  tài khoản tạo trên `/setup` hay trang "Người dùng" không bao giờ vào danh sách. `make smoke` kiểm `user.a` có mặt
  khi org là `tinh-mau` hay chưa khai, vắng mặt khi org khác.
- Tên trung tính nằm ở ba nơi: `role_labels.py`, `roleLabels.ts`, phần dự phòng của `demo-accounts.js`;
  `tests/test_role_labels.py` của workflow-api so ba bản.
- Giao diện cũ gặp `branding.json` mới có `role_labels` thì coi tệp là sai và dùng thương hiệu mặc định. Nâng cấp phải
  dựng lại web và workflow-api cùng lúc. Theme đăng nhập là thư mục gắn vào Keycloak chạy `start-dev` (không đệm
  theme), nên `demo-accounts.js` mới có hiệu lực ở lần tải trang sau, không cần khởi động lại Keycloak.
- Nội dung của gói (mô tả, nhãn trong biểu mẫu của gói, ví dụ "Giao cho: Cán bộ" của gói Công văn) không đọc
  `role_labels`; gói tự chọn từ ngữ của mình.
