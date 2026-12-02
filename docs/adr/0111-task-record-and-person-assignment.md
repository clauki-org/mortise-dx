<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0111. Bản ghi của gói trên màn hình việc

- Trạng thái: Chấp nhận
- Ngày: 2026-12-03

## Bối cảnh

Màn hình một việc chỉ có thông tin hồ sơ (biến của quy trình khai ở `details`), biểu mẫu và nút. Người cho phép của
phiếu công tác phải mở mục "Phiếu công tác", tìm phiếu rồi đọc số đo của thiết bị tại nơi làm việc trước khi quay lại
bấm "Cho phép"; lãnh đạo bút phê văn bản đến phải mở văn bản ở trang khác để đọc bản quét. Khai báo bước đã có
`record: {menu, variable}` (mục menu và biến chứa khóa của bản ghi) nhưng giao diện chưa dùng nó.

| Câu hỏi | Lựa chọn | Đánh giá |
|---|---|---|
| Khai ở đâu | Thêm `show` vào `record` sẵn có | Chọn: một chỗ nói việc gắn với bản ghi nào; bước chỉ cần liên kết thì bỏ `show` |
| | Khối của trang (`blocks`) trong khai báo bước, như `detail.blocks` (ADR 0068) | Khối chỉ lọc được theo khóa của dòng đang xem; ở đây cần chính dòng đó với số đo và tài liệu của nó, đã có ở chi tiết dòng |
| Vẽ bằng gì | Phần chỉ đọc của chi tiết dòng danh mục (`CatalogRecord`, chế độ `embedded`) | Chọn: cùng trường, che dữ liệu cá nhân, khối số đo thiết bị (ADR 0105) và tài liệu như ở danh mục; không thêm thành phần |
| | Thành phần mới chỉ hiện vài trường | Lặp lại cách đọc, che và định dạng của danh mục |
| Tìm mục | Theo id trong menu của người xem | Chọn: khai báo bước không mang tên gói; mục dành cho vai trò khác không có trong menu nên bản ghi không hiện |

## Quyết định

**Bản ghi trên màn hình việc.** `record` của khai báo bước (contracts/workflow.schema.json) nhận thêm `show`. Có
`record` thì màn hình việc có liên kết "Mở <tên mục>" tới chi tiết dòng; `show: true` thì vẽ ngay dưới thông tin hồ sơ
phần chỉ đọc của chi tiết dòng: trường, chữ dài, số đo thiết bị, tài liệu đính kèm, kèm liên kết "Mở trang đầy đủ".
Không có nút quy trình, nút sửa, khối và bảng con: các thứ đó thuộc trang của bản ghi, và màn hình việc chỉ để quyết
định bước. Dữ liệu đọc bằng quyền Hasura của người làm bước như ở danh mục; dòng không đọc được (ví dụ bước của tenant
con giao cho tenant cha, ADR 0029) thì hiện lời "Không tìm thấy dòng này", biểu mẫu và nút vẫn dùng được. Lỗi khi vẽ
nằm trong ranh giới lỗi riêng như khối của trang.

Giao diện tìm mục theo `record.menu` trong menu của người xem, chỉ mục danh mục; hai gói cùng có mục id đó thì chọn danh
mục có nút mở chính quy trình của việc (`detail.actions[].process`). `make check-fast` kiểm `record.menu` của khai báo
trong gói là mục danh mục trong `app.yaml` của gói (`scripts/workflow_records.py`).

Bật cho bước cho phép của phiếu công tác (`field-ops`, chi tiết phiếu và số đo tại nơi làm việc) và bước bút phê của
văn bản đến (`correspondence`, chi tiết văn bản và bản quét). Các bước khác của hai quy trình chỉ có liên kết.

## Hệ quả

- Người cho phép đối chiếu phiếu và số đo trên cùng màn hình với nút "Cho phép vào làm việc".
- Màn hình việc đọc thêm menu của gói (đã có trong bộ nhớ đệm của urql vì thanh menu cùng đọc) và một truy vấn chi
  tiết dòng khi bước khai `show`.
- Thông tin hồ sơ (`details`) và chi tiết dòng có thể lặp một số trường; gói bỏ bớt `details` khi muốn.
