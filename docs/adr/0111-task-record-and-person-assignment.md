<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0111. Bản ghi của gói trên màn hình việc, giao việc cho một người cụ thể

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

Việc của quy trình chỉ đến một nhóm ứng viên (vai trò); ai trong nhóm bấm hoàn thành thì người đó nhận. Đơn vị muốn
lãnh đạo chỉ định người làm (người cho phép có tên trên phiếu công tác, cán bộ xử lý một văn bản đến) thì không làm
được. Flowable có sẵn người nhận (`assignee`) và nhóm, người ứng viên (`candidateUsers`); workflow-api đã đọc task theo
nhóm chưa ai nhận và theo người nhận, và danh bạ đơn vị `core.users` (ADR 0097) có vai trò của từng người.

| Câu hỏi | Lựa chọn | Đánh giá |
|---|---|---|
| Cách giao | Đặt `assignee` của task đang chờ qua workflow-api | Chọn: bảng việc đã đọc theo người nhận; việc rời bảng của cả nhóm, chỉ người được giao thấy và làm |
| | `candidateUsers` | Phải đổi truy vấn bảng việc, thông báo và quy tắc hoàn thành; không cần cho một người |
| Ai nhận được | Người trong `core.users` của đơn vị, tài khoản mở, có vai trò của một nhóm ứng viên, không phải người lập hồ sơ ở bước bật người lập không tự duyệt | Chọn: đúng những người hoàn thành được task; giao cho người khác thì việc nằm lại không ai làm |
| Ai giao được | Người giữ việc, người có vai trò của bước khi việc chưa ai nhận, lãnh đạo (`manager`) của đơn vị | Chọn: người trong nhóm tự nhận hay chuyển cho đồng nghiệp; lãnh đạo điều phối lại việc đã giao |
| | Chỉ lãnh đạo | Người trong nhóm không tự nhận việc được |
| Bước sau giao cho người được chọn ở bước trước (lãnh đạo bút phê chọn người xử lý) | Biến của bước trước làm `assignee` của bước sau | Hoãn: cần thuộc tính BPMN mới, kiểm người được chọn lúc hoàn thành bước trước theo vai trò của bước sau (bước sau còn tùy nhánh rẽ), ô chọn người trong biểu mẫu bước đọc người của một bước chưa tới, và bước kiểm của `make check-fast` |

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

**Giao việc cho một người.** `GET /v1/workflow/tasks/{id}/people` trả người đang giữ việc và người nhận được việc;
`PUT /v1/workflow/tasks/{id}/assignee` với `{"assignee": "<sub>"}` giao, với `null` trả về nhóm
(contracts/workflow-api.openapi.json, docs/api.md). Quy tắc nằm ở `core/workflow-api/app/assignment.py`:

- Người giao được: người đang giữ việc; người có vai trò của bước khi việc chưa ai nhận; lãnh đạo (`manager`) của
  đơn vị. Lãnh đạo và bước theo bảng phân cấp cần OTP như khi hoàn thành.
- Người gửi yêu cầu không giao được bước bật người lập không tự duyệt của hồ sơ mình (chọn người duyệt cho mình), và
  không có trong danh sách người nhận của bước đó. Quy tắc người lập không tự duyệt giữ nguyên.
- Người nhận phải có trong danh sách người nhận được việc lúc giao. Việc chưa ai nhận thì giao bằng lệnh `claim` của
  Flowable: hai người giao cùng lúc thì người sau nhận 409. Đổi người hay trả lại dùng `PUT` task.
- Hoàn thành việc đã giao: người được giao mất vai trò của bước sau lúc giao thì không còn hoàn thành được (403), như
  người ngoài vai trò; lãnh đạo giao lại cho người khác.
- Bước của tenant con gán cho tenant cha (ADR 0029) không giao được: 404 như task của tenant khác.
- Người được giao nhận thông báo ngay (cùng `event_key` với thông báo việc mới, nên không trùng), vì lần quét thông
  báo chỉ báo task mới tạo (ADR 0073).

Màn hình việc có phần "Người làm": ai đang giữ việc, ô "Chuyển việc này cho" chọn trong danh sách người nhận được, nút
"Chuyển", "Nhận việc" và "Trả về nhóm". Nhãn tránh "Giao cho", chữ mà biểu mẫu bút phê dùng cho vai trò xử lý bước sau. Người không được giao việc đó nhận 403 nên phần này không hiện. Giao cho người khác thì về lại "Việc
của tôi" kèm dòng "đã giao cho người khác".

Bước sau giao cho người được chọn ở bước trước chưa làm (bảng trên). Với văn bản đến, lãnh đạo bút phê theo vai trò rồi
giao việc xử lý cho một người ở phần "Người làm": lãnh đạo có vai trò `user` nên thấy việc của cán bộ.

## Hệ quả

- Người cho phép đối chiếu phiếu và số đo trên cùng màn hình với nút "Cho phép vào làm việc".
- Màn hình việc đọc thêm menu của gói (đã có trong bộ nhớ đệm của urql vì thanh menu cùng đọc) và một truy vấn chi
  tiết dòng khi bước khai `show`.
- Thông tin hồ sơ (`details`) và chi tiết dòng có thể lặp một số trường; gói bỏ bớt `details` khi muốn.
- Việc đã giao chỉ hiện ở bảng việc của người được giao. Lãnh đạo giao lại việc đó được qua API, nhưng giao diện chưa có
  đường tới việc đang ở bảng của người khác (bảng việc chỉ liệt kê việc của người xem); chưa có giao lại tự động khi
  tài khoản bị khóa.
- Hai lần đổi người cùng lúc trên việc đã giao thì lần sau thắng: `PUT` của Flowable không so phiên bản.
- Giao việc đọc `core.users`; danh bạ lệch với Keycloak (sửa thẳng trên Keycloak mà chưa `make users-sync`) thì danh
  sách người nhận lệch theo.
