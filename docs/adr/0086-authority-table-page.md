<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0086. Trang "Phân cấp thẩm quyền": gói khai vai trò được chọn, CSDL giữ mặc định và từ chối vai trò ngoài danh sách

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01

## Bối cảnh

Bảng phân cấp thẩm quyền ([ADR 0028](0028-step-authority-table.md)) cho quản trị tenant cha sửa `role` và `above`
của tenant con qua Hasura, nhưng chỉ bằng API GraphQL. Muốn có màn hình thì thiếu ba thứ:

- Mặc định của gói: bộ cài chỉ thêm dòng chưa có, nên sau khi sửa không còn chỗ nào giữ giá trị gói khai; "Về mặc định"
  không biết trả về đâu.
- Vai trò được chọn: cột `role` chỉ kiểm dạng tên. Gọi thẳng GraphQL đặt được bất kỳ tên nào, kể cả vai trò không ai có,
  và bước nằm lại mà không ai thấy.
- Tên bước cho người đọc: bảng chỉ có id của userTask.

Đã xét: một bảng riêng của gói cho vai trò được chọn (không theo tenant, nên `make check-fast` không nhận quyền đọc của
Hasura), và đọc tên bước từ BPMN trên trình duyệt (tenant cha không đọc được BPMN qua workflow-api).

## Quyết định

- Tệp bảng phân cấp có thêm `title` (tên bước) và, ở từng dòng, `choices` (vai trò quản trị tenant cha được chọn, phải
  gồm `role`; `make check-fast` kiểm).
- `core.step_authorities` có thêm `title`, `default_role`, `default_above`, `choices`. Bộ cài ghi bốn cột này mỗi lần
  cài, kể cả dòng đã sửa; `role`, `above` của dòng đã có vẫn giữ nguyên. Ràng buộc `step_authorities_choices` từ chối
  `role` ngoài `choices`. Gói chưa khai `choices` thì chỉ luật dạng tên áp dụng, như trước. Gói bỏ một vai trò mà
  tenant con đang dùng thì bộ cài dừng trước khi ghi và chỉ từng dòng.
- Hasura cho `tenant_admin` đọc thêm bốn cột, vẫn chỉ ghi `role`, `above`, và đọc `id`, `name` của tenant con (lọc theo
  `parent_id`) để trang hiện tên đơn vị.
- Trang nằm trong nhóm "Chung", hiện khi người đăng nhập có `tenant_admin` và Hasura trả ít nhất một dòng: đúng luật lọc
  của quyền, gồm cả quản trị đơn vị có con mà không phải gốc của org. Lưu đi qua hộp xác nhận nói rõ hồ sơ đã lập giữ
  vai trò cũ: workflow-api ghi vai trò vào biến `authority_<bước>` lúc lập hồ sơ.
- Nhật ký là `core.audit_log` sẵn có của bảng (`audit_attach` từ ADR 0028); bộ cài chỉ ghi khi giá trị khác nên không
  thêm dòng nhật ký mỗi lần cài.

## Hệ quả

- Quản trị tỉnh đổi người nhận bước của từng xã trên giao diện, không gọi API; CSDL chặn cả lời gọi thẳng.
- Dòng nạp trước migration không có mặc định cho tới lần `make app-install` sau; trang ghi "Chưa ghi (cài lại gói)".
- Tên vai trò trên trang chỉ có cho vai trò của lõi (`manager`, `tenant_admin`, `user`, `rollup_reader`); vai trò do
  gói đặt hiện đúng mã.
- Trang chưa đổi được ngưỡng (`above`) ngoài "Về mặc định", và chưa hiện nhật ký; nhật ký đọc trong CSDL.
