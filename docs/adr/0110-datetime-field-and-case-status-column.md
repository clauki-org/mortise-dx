<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0110. Ô ngày giờ theo giờ Việt Nam cho biểu mẫu

- Trạng thái: Chấp nhận
- Ngày: 2026-12-03
- Bổ sung: [ADR 0030](0030-form-component.md), [ADR 0047](0047-page-header-status-badge-formatting.md)

## Bối cảnh

Biểu mẫu chỉ có kiểu `date`. Phiếu công tác (ADR 0107) cần giờ bắt đầu và giờ kết thúc như QCVN 25:2025/BCT mục 46.10
ghi "giờ, ngày, tháng và năm", nên cột `planned_from`, `planned_to` đang là `date` và phiếu chỉ ghi ngày.

Người dùng ở Việt Nam, nhưng máy có thể đặt múi giờ khác (máy chủ đặt UTC, máy cá nhân mang từ nước ngoài về). Ô
`datetime-local` của trình duyệt và ô ngày giờ của rjsf đọc giờ theo múi giờ của máy: cùng "08:00" gõ ở hai máy thành
hai mốc khác nhau. Định dạng chung (ADR 0047) cũng hiện ngày giờ theo múi giờ của máy.

## Quyết định

- Biểu mẫu có thêm kiểu trường `datetime`. Ô là `DateTimePicker` của Mantine (đã có trong `@mantine/dates`): chọn ngày
  trên lịch rồi giờ, phút; nhãn tháng và thứ viết bằng `Intl` vi-VN, không thêm thư viện.
- Giờ trên ô là giờ Việt Nam bất kể múi giờ của máy. Việt Nam không đổi giờ theo mùa, nên phép đổi là cộng trừ 7 giờ
  trên mốc UTC (`vnTime.ts`). Giá trị gửi đi là mốc ISO 8601 có độ lệch `+07:00`, dùng cho cột `timestamptz`; giây bỏ về
  0. Biểu mẫu sửa điền sẵn mốc viết lại theo `+07:00` để chọn lại đúng giờ cũ không thành một thay đổi.
- Ngày giờ hiện trên mọi trang (`formatDateTime`, ADR 0047) theo múi giờ `Asia/Ho_Chi_Minh` thay vì múi giờ của máy,
  để giờ đã nhập và giờ hiện ra luôn khớp nhau.
- `planned_from`, `planned_to` của phiếu công tác là `timestamptz`, sửa thẳng trong migration của ADR 0107 vì migration
  đó chưa có trong bản phát hành nào. Migration mới của gói phải xóa rồi dựng lại view `work_permit_list` (PostgreSQL
  không đổi kiểu cột mà một view đang đọc), mà migration của gói viết tay không được có `DROP` (ADR 0088).

## Hệ quả

- Gói khai `type: datetime` cho cột `timestamptz`; danh mục hiện cột đó bằng `type: datetime` như trước.
- Người ở múi giờ khác thấy và nhập giờ Việt Nam. Bản cài cho nơi có múi giờ khác cần thêm cấu hình múi giờ; chưa làm.
- Bản cài đã chạy migration cũ của phiếu công tác (bản dựng từ `main` trước thay đổi này) phải gỡ và cài lại gói
  `field-ops` (`make app-uninstall`, `make app-install`), vì dbmate không chạy lại migration đã chạy.
- Ô là một nút mở hộp chọn, không gõ tay được; bài e2e muốn điền ô này phải bấm chọn trên lịch.
