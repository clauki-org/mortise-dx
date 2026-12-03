<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0110. Ô ngày giờ theo giờ Việt Nam cho biểu mẫu, cột tiến độ hồ sơ trên danh mục

- Trạng thái: Chấp nhận
- Ngày: 2026-12-03
- Bổ sung: [ADR 0030](0030-form-component.md), [ADR 0047](0047-page-header-status-badge-formatting.md),
  [ADR 0032](0032-case-tracking-for-initiators.md), [ADR 0068](0068-blocks-in-record-detail.md)

## Bối cảnh

Biểu mẫu chỉ có kiểu `date`. Phiếu công tác (ADR 0107) cần giờ bắt đầu và giờ kết thúc như QCVN 25:2025/BCT mục 46.10
ghi "giờ, ngày, tháng và năm", nên cột `planned_from`, `planned_to` đang là `date` và phiếu chỉ ghi ngày.

Người dùng ở Việt Nam, nhưng máy có thể đặt múi giờ khác (máy chủ đặt UTC, máy cá nhân mang từ nước ngoài về). Ô
`datetime-local` của trình duyệt và ô ngày giờ của rjsf đọc giờ theo múi giờ của máy: cùng "08:00" gõ ở hai máy thành
hai mốc khác nhau. Định dạng chung (ADR 0047) cũng hiện ngày giờ theo múi giờ của máy.

### Tiến độ hồ sơ trên danh mục

Phiếu công tác và văn bản đến là một dòng của gói cộng một hồ sơ BPMN mở bằng nút trên chi tiết dòng (ADR 0026); nút
chép khóa của dòng vào biến của hồ sơ (`permitId`, `incomingId`). Trạng thái chỉ có trong hồ sơ: quy trình của gói
không ghi được dòng (ADR 0067), nên bảng của gói không có cột trạng thái để danh mục đọc. Văn bản đi thì khác: trạng
thái `status` (bản nháp, đã phát hành) là cột của bảng do biểu mẫu phát hành ghi, danh mục đã hiện bằng `choices` có
`tone`, không cần gì thêm.

Đã xét:

- Đọc `GET /v1/workflow/cases` (ADR 0032) trên trình duyệt rồi ghép theo biến: route này chỉ trả hồ sơ của người lập.
  Người khác xem danh sách sẽ thấy mọi dòng như chưa có hồ sơ, tức "Chưa giao" sai.
- Thêm cột trạng thái vào bảng của gói và cho workflow-api ghi: lõi phải biết bảng của gói, trái ranh giới Tầng 1.
- Bảng trạng thái hồ sơ trong lõi, Hasura nối với bảng gói: thêm bảng, đồng bộ theo sự kiện của Flowable, nhiều việc
  hơn hẳn cho cùng một cột.

## Quyết định

- Biểu mẫu có thêm kiểu trường `datetime`. Ô là `DateTimePicker` của Mantine (đã có trong `@mantine/dates`): chọn ngày
  trên lịch rồi giờ, phút; nhãn tháng và thứ viết bằng `Intl` vi-VN, không thêm thư viện.
- Giờ trên ô là giờ Việt Nam bất kể múi giờ của máy. Việt Nam không đổi giờ theo mùa, nên phép đổi là cộng trừ 7 giờ
  trên mốc UTC (`vnTime.ts`). Giá trị gửi đi là mốc ISO 8601 có độ lệch `+07:00`, dùng cho cột `timestamptz`; giây bỏ về
  0. Biểu mẫu sửa điền sẵn mốc viết lại theo `+07:00` để chọn lại đúng giờ cũ không thành một thay đổi.
- Ngày giờ hiện trên mọi trang (`formatDateTime`, ADR 0047) theo múi giờ `Asia/Ho_Chi_Minh` thay vì múi giờ của máy,
  để giờ đã nhập và giờ hiện ra luôn khớp nhau.
- `planned_from`, `planned_to` của phiếu công tác thành `timestamptz` bằng một migration mới của gói: bỏ view
  `work_permit_list`, đổi kiểu, dựng lại view y như cũ (PostgreSQL không đổi kiểu cột mà một view đang đọc). Dòng cũ
  chỉ có ngày thành 00:00 đến 23:59 của ngày đó theo giờ Việt Nam. Bộ kiểm migration của gói (ADR 0088) nhận
  `DROP VIEW <tên>;`: một view, không `IF EXISTS`, không `CASCADE`, nên view khác đang đọc view đó làm PostgreSQL từ
  chối thay vì bị bỏ theo; mọi `DROP` khác vẫn bị chặn. Không sửa migration của ADR 0107 vì bản cài đã chạy nó (bản
  demo) không chạy lại migration đã chạy.

- workflow-api có route `GET /v1/workflow/processes/{key}/record-status?variable=<biến>&value=...` (tối đa 100 giá
  trị): với mỗi giá trị, hồ sơ mới nhất của quy trình trong tenant của người gọi có biến bằng giá trị đó đang ở bước
  nào (`steps`), đã kết thúc ở sự kiện nào (`outcome`) hay bị dừng. Mọi người trong tenant gọi được, như
  `GET /v1/workflow/instances/{id}` vốn đã trả kết thúc và sự kiện kết thúc cho mọi người trong tenant; route chỉ trả mã
  bước, mã sự kiện kết thúc, không trả biến, mã hồ sơ hay người xử lý. Biến lọc phải là biến người lập được xem: lọc
  theo trường của bước (quyết định, ý kiến) hay biến lõi bị từ chối, cùng luật với lọc hồ sơ (ADR 0068).
- Danh mục khai `list.status`: tiêu đề cột, quy trình, biến chứa khóa của dòng, chữ và màu cho dòng chưa có hồ sơ
  (`none`), cho từng bước (`steps`) và từng sự kiện kết thúc (`ended`). Cột đứng ngay sau cột đầu của bảng và thẻ; trang
  đọc một lần cho mọi dòng đang hiện. Không tìm, lọc, sắp hay xuất theo cột này vì nó không có trong bảng. `make
  check-fast` kiểm quy trình, mã bước, mã kết thúc với BPMN của gói, và đòi một nút của cùng loại đối tượng chép khóa
  vào đúng biến đó.
- Bật cho phiếu công tác (Chưa giao, Chờ cho phép, Chờ tiếp nhận, Đang làm, Chờ khóa phiếu, Chờ kiểm tra, Đã khóa,
  Không cho phép) và văn bản đến (Chưa trình, Chờ bút phê, Đang xử lý, Đã xử lý).

## Hệ quả

- Gói khai `type: datetime` cho cột `timestamptz`; danh mục hiện cột đó bằng `type: datetime` như trước.
- Người ở múi giờ khác thấy và nhập giờ Việt Nam. Bản cài cho nơi có múi giờ khác cần thêm cấu hình múi giờ; chưa làm.
- Bản cài đã có phiếu công tác nhận giờ ở lần `make app-install APP=field-ops` sau, dữ liệu giữ nguyên.
- Ô là một nút mở hộp chọn, không gõ tay được; bài e2e muốn điền ô này phải bấm chọn trên lịch.
- Mỗi trang danh sách có cột tiến độ thêm một yêu cầu tới workflow-api, workflow-api gọi Flowable một lần cho mỗi dòng
  và một lần nữa cho mỗi hồ sơ còn mở; trang 20 dòng là tới 40 lời gọi trong máy chủ. Chưa đo thời gian.
- Người trong tenant biết dòng nào đã có hồ sơ và đang ở bước nào, kể cả khi không làm bước nào của quy trình; điều đó
  đã có qua mã hồ sơ, nay xem được theo dòng.
- Chưa lọc, sắp danh sách theo tiến độ; muốn vậy thì trạng thái phải nằm trong CSDL (phương án thứ ba ở trên).
