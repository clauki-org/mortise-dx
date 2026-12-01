<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Gói ổ đĩa đơn vị (`drive`)

Gói Tầng 3 dùng chung, không gắn ngành: thư mục tài liệu của một đơn vị, tệp qua quét mã độc của files-api, bản mới
nối sau bản cũ, và thư mục quyết định ai được nộp tài liệu. Cài được ở bản cài chính quyền lẫn doanh nghiệp. Gói chỉ
gồm tệp khai báo, không có mã chạy ([ADR 0022](../../docs/adr/0022-declarative-packages.md)): `make check-fast` kiểm
vì gói nằm trong `DECLARATIVE_APPS` của Makefile.

## Bố cục

```
app.yaml             khai báo gói: lược đồ, Hasura, menu
schema/migrations/   migration dbmate; bảng theo dõi public.drive_schema_migrations (ADR 0005)
hasura/tables.yaml   bảng đăng ký và quyền theo tenant, theo loại thư mục
catalog/             "Ổ đĩa đơn vị" (thư mục → tài liệu → các bản tệp), "Sổ tài liệu" của lãnh đạo
forms/               tạo thư mục của tôi, tạo thư mục dùng chung, nộp tài liệu (lãnh đạo)
seed/                dữ liệu demo hư cấu: demo.yaml (xã Thanh Đông, xã Thanh Tây), dien-mat-troi.yaml (tenant dmt)
tests/               smoke.sh, files.sh: kiểm qua cổng; bộ cài gói không đọc tests/
```

## Dữ liệu và quyền

Lược đồ `app_drive`; mọi bảng có nhật ký (`core.audit_attach`, ADR 0009). Người tạo, người nộp, người tải lên là `sub`
và tên đăng nhập trong token, do quyền Hasura đặt; trình duyệt không gửi được.

| Bảng | Nội dung |
|---|---|
| `folders` | Thư mục một cấp: mã (duy nhất trong tenant), tên, loại `shared` (dùng chung), `open` (mở), `private` (riêng) |
| `documents` | Tài liệu trong thư mục: tên, số văn bản, trạng thái nháp, đang hiệu lực, đã thay thế, ngày ban hành |
| `document_files` | Các bản tệp của tài liệu: mỗi dòng nối một tệp của `/v1/files` (ADR 0041) |

CSDL tự chặn, kể cả khi lệnh đi thẳng qua GraphQL: mỗi số văn bản chỉ một bản đang hiệu lực trong tenant (chỉ mục duy
nhất từng phần), bản đang hiệu lực phải có số, khóa ngoại ghép kèm `tenant_id` nên không nối được vào thư mục hay tài
liệu của tenant khác.

| Vai trò | Được làm |
|---|---|
| `user` | Tạo thư mục riêng; nộp tài liệu (luôn là bản nháp) và tải bản tệp vào thư mục mở hay thư mục riêng của mình; sửa tên, số, ngày của tài liệu mình nộp |
| `manager` | Nộp, sửa, đổi trạng thái tài liệu và tải bản tệp ở mọi thư mục mình thấy, kể cả thư mục dùng chung |
| `tenant_admin` | Như `manager`; tạo thư mục dùng chung, mở; xóa thư mục trống và tài liệu còn là bản nháp |

- Thư mục riêng chỉ người tạo thấy, ở mọi vai trò: lãnh đạo, quản trị cũng không thấy thư mục, tài liệu hay dòng nối
  trong đó. Tài liệu và dòng nối lọc qua quan hệ tới thư mục, nên đọc thẳng theo mã cũng không ra.
- Loại thư mục và thư mục của tài liệu không đổi được sau khi tạo.
- Không ai sửa hay xóa được một bản tệp: bản mới là một dòng thêm, bản cũ vẫn còn. Xóa một tài liệu nháp (chỉ quản
  trị) kéo theo các bản của nó; tài liệu đang hiệu lực hay đã thay thế không xóa được, nhưng lãnh đạo đổi được trạng
  thái về nháp, nên với lãnh đạo và quản trị đây là quy ước có nhật ký, không phải khóa tuyệt đối.
- Mã thư mục duy nhất trong tenant: đặt trùng mã thư mục riêng của người khác bị từ chối, nên biết được mã đó đã có.

**Giới hạn về tải tệp.** Quyền trên chặn việc thấy dòng nối, không chặn tải tệp. files-api trả nội dung tệp cho mọi
người cùng tenant biết mã tệp (ADR 0041), nên ai đã có mã tệp của một tài liệu trong thư mục riêng vẫn tải được. Người
tenant khác nhận 404. Smoke của gói kiểm cả hai điều này.

Chữ nhận dạng của tệp (ADR 0092, profile `ocr`) thì đi theo dòng nối: chỉ đọc qua quan hệ `file_text` và tìm qua hàm
`document_files_file_search`, nên chữ của tệp trong thư mục riêng chỉ người tạo đọc và tìm được. Smoke của gói kiểm
điều này với dòng chữ ghi thẳng vào CSDL, không cần bật `ocr`.

Mỗi nút của danh mục và biểu mẫu chỉ gửi một vai trò Hasura, nên có hai lối: "Ổ đĩa đơn vị" cho mọi người (nút thêm
tài liệu, tải bản mới gửi vai trò `user`; ở thư mục dùng chung bị từ chối) và "Sổ tài liệu", "Nộp tài liệu vào thư
mục" cho người có vai trò `manager`. Quản trị không có vai trò `manager` thì tạo thư mục trên giao diện, còn ghi tài
liệu ở thư mục dùng chung qua GraphQL (bộ nạp demo làm vậy).

Không làm: cây thư mục nhiều cấp, đổi tên, xem trước, liên kết chia sẻ, tìm trong nội dung tệp, nạp tệp vào trợ lý.

## Cài và dữ liệu demo

```bash
make app-install APP=drive                     # migrate, áp quyền, nạp menu
make seed-demo                                 # seed/demo.yaml: thư mục, tài liệu của xã Thanh Đông, xã Thanh Tây
make app-smoke APP=drive                       # kiểm qua cổng
make app-uninstall APP=drive CONFIRM=yes       # XÓA dữ liệu của gói ở mọi tenant
```

Dữ liệu demo không có tệp: bộ nạp chung chỉ gọi GraphQL, không gọi files-api, nên bản tệp tải lên trên giao diện.
`seed/dien-mat-troi.yaml` cho tenant `dmt` chỉ nạp khi mẫu cài `dien-mat-troi` trỏ tới nó.

Chưa chạy trên bản cài thật: smoke của gói, e2e `platform/web/e2e/drive.spec.ts`, nạp dữ liệu demo.
