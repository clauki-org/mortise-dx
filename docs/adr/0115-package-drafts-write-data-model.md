<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0115. Bản nháp gói của trợ lý là một model.yaml cài được

- Trạng thái: Chấp nhận
- Ngày: 2026-12-04

## Bối cảnh

Trợ lý soạn bản nháp gói ([ADR 0071](0071-package-config-drafts.md)) trả `app.yaml` và cấu hình thành phần Tầng 2.
Bản nháp đó không cài được: gói còn cần migration SQL tạo bảng, quyền Hasura lọc theo tenant và các tệp mà cấu hình
trỏ tới, nên người viết gói phải tự viết phần lớn nhất và khó nhất của gói trước khi chạy `make app-install`.

Từ [ADR 0088](0088-declarative-data-model.md), một gói có thể chỉ gồm `model.yaml` (`contracts/model.schema.json`):
`make model-gen APP=<id>` sinh migration, quyền Hasura, danh mục, biểu mẫu, bảng điều hành và lớp ngữ nghĩa của trợ
lý từ mẫu đã review, rồi `make app-install APP=<id>` cài như mọi gói. Mô hình dữ liệu là danh sách đóng (tám kiểu
trường, hai loại quan hệ, ba mức quyền, ba cách tính số đo), nên dễ soạn và dễ kiểm hơn cấu hình của các thành phần.

## Quyết định

- **Thay phần đầu ra của ADR 0071:** bản nháp là đúng một tệp `model.yaml`. Đường `POST /v1/assistant/package-drafts`,
  quyền chỉ `tenant_admin`, nhu cầu nằm giữa hai dòng đánh dấu là dữ liệu, một lượt sửa theo lỗi trong cùng hạn
  `ASSISTANT_TIMEOUT_SECONDS`, trần token, nhật ký `platform.assistant_package_drafts` và dòng giám sát giữ nguyên như
  ADR 0071.
- **Tri thức trong prompt:** [docs/packages.md](../packages.md), `contracts/model.schema.json` nguyên văn (mô tả của
  từng khóa là lời dặn cách dùng khóa đó) và một mẫu đã cài được, `docs/examples/meeting-rooms/model.yaml`. Mẫu nằm
  trong thư mục `docs/` đã gắn chỉ đọc nên không thêm volume hay biến môi trường. Prompt giữ quy tắc chữ cho máy viết
  ASCII không dấu, chữ cho người viết tiếng Việt chuẩn có dấu, và dặn mô hình tự đặt mã gói, không lấy mã của mẫu.
- **Dịch vụ kiểm như `make model-gen` kiểm:** đọc YAML (khóa trùng là lỗi, như check-jsonschema), kiểm theo
  `contracts/model.schema.json`, rồi luật chéo của bộ sinh chỉ khi schema đã qua: mã không trùng, không là từ khóa
  PostgreSQL hay cột hệ thống, quan hệ trỏ tới thực thể khai trước, trường làm tên dòng, quyền ghi không rộng hơn quyền
  đọc, người ghi đọc được bảng đích của quan hệ, số đo trỏ tới trường đúng kiểu, độ dài tên của PostgreSQL. Luật chéo
  chép từ `scripts/model_validate.py` vào `app/draft_model_rules.py` vì `scripts/` không có trong image của dịch vụ; lời
  báo giữ đúng chữ của bộ sinh. Bản nháp thêm một luật: `model_version` là 1, vì đó là gói mới chưa có bản chụp. Dịch
  vụ không kiểm mã gói có trùng một thư mục trong `apps/` hay không: thư mục đó không gắn vào container.
- **Còn lỗi sau lượt sửa thì trả `invalid`** kèm lỗi và bản nháp cuối để sửa tay. Không còn `partial` và phần tách ra
  (`set_aside`): một mô hình dữ liệu là một khối, bỏ một thực thể có thể làm quan hệ và số đo khác sai.
- **Phần nhu cầu mà model.yaml không diễn đạt được** (bản đồ, quy trình duyệt nhiều bước, số đo thiết bị và ngưỡng,
  mẫu báo cáo, phần khác) đi vào `to_write`: mô hình chỉ chọn loại trong danh sách đóng và chép đoạn nhu cầu; câu cho
  người đọc do dịch vụ viết theo loại, đoạn nhu cầu chỉ giữ khi có trong nhu cầu. Mô hình vẫn soạn phần dữ liệu của
  nhu cầu đó, ví dụ trường trạng thái cho việc duyệt. Chỉ từ chối (`refused`) khi nhu cầu không có dữ liệu nào cần lưu.
- **Phản hồi** có thêm `package` (mã gói khi bản nháp qua bước kiểm); `files` có một tệp `model.yaml` mở đầu bằng
  header SPDX như tệp bộ sinh viết, kèm lệnh cài với đúng mã gói. Bỏ `choices` (lý do chọn thành phần) vì không còn
  thành phần để chọn.
- **Giao diện** hiện thẻ "Mô hình dữ liệu của ứng dụng", phần bản nháp chưa có, và khi bản nháp qua bước kiểm thì nói
  bộ phận kỹ thuật lưu tệp vào `apps/<id>/` rồi chạy `make model-gen APP=<id>` và `make app-install APP=<id>`.

## Hệ quả

- Bản nháp qua bước kiểm cài được bằng ba bước: chép tệp vào `apps/<id>/model.yaml`, `make model-gen APP=<id>`,
  `make app-install APP=<id>`. Kiểm thử của dịch vụ chạy thật `scripts/model_gen.py` trên bản nháp dịch vụ nhận và
  kiểm `app.yaml` sinh ra theo `contracts/app.schema.json`; luật chéo được đối chiếu với `scripts/model_validate.py`
  trên từng luật. Sửa luật của bộ sinh thì kiểm thử báo cho tới khi bản chép sửa theo.
- Gói từ bản nháp chỉ có những gì mô hình dữ liệu có: danh mục, biểu mẫu, bảng điều hành từ số đo, trợ lý hỏi dữ liệu.
  Bản đồ, quy trình duyệt, luật ngưỡng và mẫu báo cáo vẫn do người viết gói thêm sau, theo danh sách `to_write`.
- Số đo trong [ADR 0071](0071-package-config-drafts.md) và trong `compose.yaml` (token sinh, cửa sổ ngữ cảnh) là của
  bản nháp `app.yaml`; prompt và câu trả lời đã đổi nên các số đó chưa đo lại cho bản nháp `model.yaml`. Câu gợi ý trên
  trang chào cũng chưa thử lại.
- Dòng nhật ký cũ có `outcome` là `partial` và dòng giám sát có mã `partial_draft` vẫn đọc được; dịch vụ không còn ghi
  hai giá trị đó.
- Sửa ngày 2026-12-04, lịch sử trò chuyện: tải lại trang không còn mất cuộc trò chuyện. Yêu cầu có `conversation_id`
  (giao diện sinh) thì lần soạn có bản nháp trả về được giữ ở `platform.assistant_draft_turns`: tin vừa gõ và nguyên
  phản hồi, theo cách của [ADR 0101](0101-assistant-conversation-memory.md) (lọc theo tenant và `sub` của token, không
  đăng ký với Hasura, không gắn nhật ký thay đổi, hạn giữ `ASSISTANT_MEMORY_DAYS`, xóa dòng quá hạn ở mỗi lần ghi).
  Nhật ký bản nháp không dùng được cho việc này vì không có mã cuộc trò chuyện và nội dung tệp. Hai route chỉ nhận POST
  như mọi đường dưới `/v1/assistant` ở cổng, chỉ cho `tenant_admin`: `/v1/assistant/package-drafts/history` (danh
  sách) và `/v1/assistant/package-drafts/history/{conversation_id}` (các lần soạn kèm bản nháp). Màn hình hiện lịch sử
  ở khung bên phải; mở lại một cuộc thì thấy lại các tin, bản nháp và gửi tiếp được, vì các tin trước vẫn do giao diện
  gửi kèm trong `earlier`. Lần soạn lỗi hay đã dừng không được giữ.
