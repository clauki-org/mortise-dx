<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Gói nghiệp vụ (Tầng 3)

Mỗi thư mục con của `apps/` là một gói: một ứng dụng nghiệp vụ cài lên lõi đang chạy và gỡ ra độc lập. Gói phần lớn
là tệp khai báo; màn hình do thành phần dùng chung của Tầng 2 (`platform/web/`) vẽ từ cấu hình của gói. Gói chỉ nói
chuyện với lõi qua cổng API, không import mã của `core/` hay `platform/`. Ranh giới giữa các tầng:
[AGENTS.md](../AGENTS.md#2-bố-cục).

## Các gói

| Thư mục | Tên | Công dụng | Mẫu cài |
|---|---|---|---|
| [`facilities-commune/`](facilities-commune/README.md) | Cơ sở vật chất xã | Cơ sở nhà, đất, tòa nhà, phòng và diện tích, đối chiếu với tiêu chuẩn, định mức | `chinh-quyen` |
| [`supplies-commune/`](supplies-commune/README.md) | Kho | Kho, mặt hàng, phiếu nhập, phiếu xuất, số tồn; đề nghị cấp vật tư cần người duyệt | cả ba mẫu |
| [`field-ops/`](field-ops/README.md) | Vận hành hiện trường | Khách hàng, điểm lắp đặt, thiết bị, phiếu công việc tại hiện trường | `dien-mat-troi`, `blank` |
| [`correspondence/`](correspondence/README.md) | Công văn | Sổ văn bản đến và văn bản đi; bút phê giao xử lý kèm hạn | cả ba mẫu |
| [`tasks/`](tasks/README.md) | Giao việc | Giao việc trong đơn vị và theo dõi theo hạn | cả ba mẫu |
| [`bulletin/`](bulletin/README.md) | Bảng tin nội bộ | Thông báo, lịch công tác, sổ tay; tin phải đọc thì từng người xác nhận | cả ba mẫu |
| [`drive/`](drive/README.md) | Ổ đĩa đơn vị | Thư mục tài liệu của đơn vị; mỗi số văn bản một bản đang hiệu lực | cả ba mẫu |
| `equipment-register/` | Sổ thiết bị | Phòng, thiết bị, phiếu báo hỏng và các lần sửa chữa; gói mẫu sinh từ `model.yaml` | không |

Mẫu cài nằm ở `presets/`; gói không thuộc mẫu nào vẫn cài được bằng `make app-install`.

## Cấu trúc chung của một gói

Tên thư mục gói trùng `id` trong `app.yaml`. Gói chỉ cần những thư mục mà nó dùng.

| Tệp, thư mục | Công dụng | Có ở |
|---|---|---|
| `app.yaml` | Khai báo gói: tên, lược đồ CSDL, quy trình, menu; mỗi mục menu chọn một thành phần và một tệp cấu hình | mọi gói |
| `schema/migrations/` | Migration tạo bảng, view của gói trong lược đồ riêng `app_<gói>` | mọi gói |
| `hasura/` | Bảng mở ra GraphQL và quyền đọc, ghi theo vai trò, lọc theo đơn vị trong token | mọi gói |
| `catalog/` | Cấu hình danh mục: bảng nào, cột nào, kiểu hiển thị, nút thao tác | mọi gói |
| `forms/` | Cấu hình biểu mẫu thêm, sửa dòng hoặc lập hồ sơ | mọi gói |
| `dashboards/` | Bảng điều hành: thẻ số liệu, biểu đồ | gói có số liệu tổng hợp |
| `bpmn/`, `workflows/` | Quy trình BPMN và khai báo từng bước của quy trình | gói có quy trình duyệt |
| `cases/` | Trang theo dõi hồ sơ đã lập của quy trình | gói có quy trình duyệt |
| `authorities/` | Bảng phân cấp người duyệt | gói phân cấp thẩm quyền |
| `rules/` | Luật ngưỡng: số đo thiết bị vượt ngưỡng thì khởi tạo hồ sơ | gói nhận số đo thiết bị |
| `map-layers/` | Lớp bản đồ | gói có bản đồ |
| `reports/`, `pages/` | Mẫu báo cáo; trang tổng quan ghép từ nhiều khối | gói cần báo cáo, trang tổng quan |
| `assistant/`, `knowledge/` | Cấu hình trợ lý và lớp ngữ nghĩa; văn bản để trợ lý trích dẫn | gói có trang trợ lý |
| `seed/` | Dữ liệu demo hư cấu, nạp bằng `make seed-demo` | gói có dữ liệu demo |
| `tests/` | Kiểm thử của gói qua cổng (`make app-smoke`); bộ cài không đọc thư mục này | mọi gói |
| `model.yaml` | Mô hình dữ liệu; `make model-gen` sinh các tệp còn lại từ tệp này | gói sinh từ mô hình |

Luật của từng loại tệp nằm ở `contracts/`. Cách các tệp nối với nhau: [docs/packages.md](../docs/packages.md).

## Cài, gỡ, kiểm

```bash
make app-check APP=<gói>                    # kiểm gói, không đụng CSDL
make app-install APP=<gói>                  # chạy migration, nạp quyền, quy trình và menu
make app-status APP=<gói>                   # migration đã áp
make app-smoke APP=<gói>                    # kiểm gói đã cài qua cổng
make app-uninstall APP=<gói> CONFIRM=yes    # gỡ gói và xóa dữ liệu của gói; tệp trong thư mục gói giữ nguyên
```

Gói mới cài ở trạng thái bật cho mọi đơn vị; quản trị tổ chức bật, tắt từng gói trên trang "Ứng dụng" mà không mất dữ
liệu. Viết gói mới từ một tệp `model.yaml`: [README gốc](../README.md#viết-một-gói-mới).
