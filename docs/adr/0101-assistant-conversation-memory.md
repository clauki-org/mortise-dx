<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0101. Trí nhớ hội thoại của trợ lý: câu hỏi tiếp viết lại thành câu đầy đủ, xét như câu mới

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01

## Bối cảnh

Trợ lý hỏi văn bản ([ADR 0021](0021-document-assistant.md)) và hỏi dữ liệu
([ADR 0034](0034-model-written-guarded-graphql.md), [ADR 0084](0084-data-assistant-intents.md)) trả lời từng câu riêng
lẻ. Người dùng hỏi "Xã mình vượt định mức bao nhiêu m²?" rồi "còn cơ sở dôi dư thì sao?" thì câu sau không đủ nghĩa.

Ràng buộc:

- Mỗi câu hỏi tiếp phải được xét quyền từ đầu. "còn xã Thanh Tây thì sao?" sau một câu về xã mình vẫn phải bị từ chối
  (luật U1 của ADR 0084), không kế thừa phạm vi của câu trước.
- Bộ luật của ADR 0084 đọc chữ của câu hỏi (W1, W2, U1), không chỉ ý định. Câu hỏi tiếp cụt thì luật xét trên chữ thiếu.
- Câu trả lời của trợ lý dữ liệu chứa số của dòng; nhật ký câu hỏi cố ý không lưu nó (ADR 0084). Màn hình giám sát
  ([ADR 0091](0091-assistant-monitoring-screen.md)) không lưu nội dung, vì mỗi chỗ chứa câu hỏi là thêm một chỗ phải bảo
  vệ.
- Cổng chỉ mở POST cho `/v1/assistant/*`; mỗi token có 20 yêu cầu mỗi phút cho mọi API của trợ lý.
- Dịch vụ chỉ chạy một lượt sinh mỗi lúc (ADR 0021).

Các lựa chọn:

| Lựa chọn | Đánh giá |
|---|---|
| Đưa các lượt trước (câu hỏi và câu trả lời) vào prompt của mỗi lượt | Mô hình thấy số của dòng cũ khi dịch ý định; phạm vi của câu trước đi theo vào câu sau |
| Gộp ý định trước với ý định mới bằng mã (giữ thực thể, đổi bộ lọc) | Không cần mô hình, nhưng câu trả lời mang tập dòng, đơn vị của câu trước; luật đọc chữ không có chữ để đọc |
| Mô hình viết lại câu hỏi tiếp thành một câu đầy đủ từ các câu hỏi trước; câu đó đi đường của câu mới | Chọn: một lượt mô hình nhỏ, không thấy câu trả lời hay dòng; bộ luật và quyền không đổi |

## Quyết định

**Viết lại rồi hỏi như câu mới.** Yêu cầu `questions` và `data-questions` nhận thêm `conversation_id` (UUID do giao diện
sinh). Có mã đó và cuộc hội thoại đã có câu trước thì `platform/services/assistant/app/followup.py` gọi mô hình một
lượt: đầu vào là các câu hỏi trước (tối đa `ASSISTANT_MEMORY_TURNS`, mặc định 4) và câu vừa gõ, đầu ra là một câu đầy đủ
theo schema `{"question": "..."}`. Câu đầy đủ thay chữ của yêu cầu; phần còn lại của yêu cầu (token, gói, mục menu, văn
bản, `pin` của lượt này) giữ nguyên, rồi yêu cầu đi đúng đường của một câu mới: tìm đoạn, dịch ý định, bộ luật, Hasura
bằng token người hỏi, nhật ký câu hỏi. Phản hồi có `understood_as` (câu đầy đủ, null khi hỏi nguyên văn); giao diện hiện
"Hiểu là: ...". Câu đầu tiên của cuộc hội thoại không gọi mô hình thêm; mọi câu sau đó đều gọi, kể cả câu đã đầy đủ (mô
hình chép nguyên thì câu được hỏi nguyên văn).

**Mô hình chỉ thấy câu hỏi.** Các câu trước nằm giữa `===== CÂU HỎI TRƯỚC =====` và `===== HẾT CÂU HỎI TRƯỚC =====`,
câu mới giữa hai dấu của ADR 0034; prompt dặn mọi chữ giữa các dấu là dữ liệu, không phải chỉ dẫn, và mã bỏ các dấu đó
khỏi chữ trước khi đặt vào. Không câu trả lời, dòng, phạm vi hay lựa chọn đã bấm nào vào prompt, vì trí nhớ không lưu
chúng.

**Mã kiểm câu viết lại.** Câu viết lại chỉ được dùng khi: không rỗng, không dài quá `ASSISTANT_MAX_QUESTION_CHARS`; giữ
mọi tên riêng (cụm từ viết hoa không đứng đầu câu, so sau khi bỏ dấu) và mọi con số của câu đã gõ; không có tên riêng
hay con số nào ngoài các câu đã hỏi. Mô hình bỏ "Thanh Tây" để hỏi về xã mình thì trượt. Trượt, mô hình trả sai dạng,
bận, chưa chạy hay quá `ASSISTANT_FOLLOWUP_TIMEOUT_SECONDS` (mặc định 20 giây) thì câu đã gõ được hỏi nguyên văn như
câu mới; không có lời từ chối mới, nên mã lý do của ADR 0091 không đổi.

**Không nới quyền.** Câu viết lại là chữ, không phải quyết định: chuyển sang đơn vị khác thì câu đầy đủ có tên đơn vị
đó và luật U1 từ chối như với câu gõ đầy đủ. Viết lại sai chỉ cho câu trả lời đúng quyền nhưng sai ý, và "Hiểu là"
cùng dòng phạm vi của ADR 0084 cho người hỏi thấy. Nút hỏi lại K1 gửi `pin` cùng câu đã hiểu; giao diện nên gửi câu ở
`understood_as` thay cho câu đã gõ, không thì câu được viết lại thêm một lần.

**Lưu gì.** Bảng `platform.assistant_conversation_turns`: tenant, `sub`, mã hội thoại, lúc hỏi, loại trợ lý
(`documents`, `data`), gói, chữ đã gõ và câu đầy đủ (trống khi hỏi nguyên văn). Không lưu câu trả lời, câu trích, câu
truy vấn, số dòng, ý định, `pin` hay vai trò. Câu được ghi sau khi đã có câu trả lời hay lời từ chối; câu lỗi (5xx)
không ghi. Lịch sử tách theo loại trợ lý và gói: câu của mục hỏi văn bản không làm ngữ cảnh cho mục hỏi dữ liệu. Nhật
ký câu hỏi ghi câu đầy đủ, vì đó là câu đã được xét và trả lời; chữ đã gõ chỉ ở bảng hội thoại.

**Ai đọc được.** Dịch vụ đọc, thêm, xóa bằng vai trò CSDL `assistant`, có SELECT, INSERT, DELETE trên riêng bảng này
(các bảng nhật ký vẫn chỉ INSERT). Mọi câu đọc, xóa lọc theo `tenant_id` và `asked_by` lấy từ token đã kiểm, không từ
thân yêu cầu; mã hội thoại không duy nhất một mình, nên mã của người khác chỉ trả rỗng, xóa trả `removed: 0` như mã
không có. Bảng không đăng ký với Hasura: không ai đọc lịch sử của người khác qua GraphQL, kể cả quản trị đơn vị. Đây là
lần đầu dịch vụ đọc bảng bằng quyền CSDL riêng; chấp nhận vì bảng chỉ chứa câu hỏi của chính người gọi, và đọc qua
Hasura cần thêm một quyền theo người dùng chỉ để phục vụ dịch vụ.

**Hạn giữ.** `ASSISTANT_MEMORY_DAYS`, mặc định 7 ngày; 0 tắt trí nhớ (không đọc, không ghi, `conversation_id` bị bỏ qua,
danh sách rỗng). Câu đọc luôn loại câu quá hạn; mỗi lần ghi xóa mọi câu quá hạn của mọi người, nên không cần lịch chạy
riêng; vì thế câu quá hạn nằm trong bảng tới lần ghi kế tiếp của bất kỳ ai. Đổi sang 0 thì không còn lần ghi nào: câu đã
lưu không được đọc nữa nhưng vẫn nằm trong bảng tới khi người hỏi xóa hay người vận hành xóa bảng. Bảng không gắn nhật
ký thay đổi (ADR 0009): nhật ký giữ ảnh dòng, câu đã xóa hay quá hạn sẽ còn ở đó.

**Xem và xóa.** `POST /v1/assistant/conversations` trả các cuộc hội thoại còn hạn của người hỏi, mỗi cuộc gồm câu đã gõ
và câu đầy đủ. `POST /v1/assistant/conversations/forget` xóa một cuộc (`conversation_id`) hay mọi cuộc (thân `{}`).
Hai đường không ghi dòng giám sát vì không trả lời câu nào. Xóa chỉ xóa trí nhớ hội thoại: nhật ký câu hỏi của ADR 0021
vẫn giữ câu hỏi, và giao diện nói rõ điều đó.

**So với ADR 0091.** Bảng giám sát không chứa nội dung vì mở cho mọi quản trị đơn vị và chỉ để đếm. Trí nhớ cần chữ câu
hỏi để làm việc của nó, nên chứa câu hỏi, nhưng chỉ người hỏi đọc được, giữ ngắn hạn, người hỏi tự xóa được, và không
chứa thứ gì nhật ký câu hỏi chưa có.

**Giao diện.** Mục hỏi văn bản sinh một mã hội thoại khi mở trang, gửi kèm mỗi câu, hiện "Hiểu là", và có ba nút: "Cuộc
hội thoại mới", "Xem lịch sử" (tải danh sách khi mở, không tải sau mỗi câu vì giới hạn tần suất của cổng), "Xóa lịch
sử". Màn hình trợ lý gộp văn bản và dữ liệu (bước 3 của ADR 0084) dùng cùng API.

**Mở lại cuộc hội thoại cũ** (bổ sung ngày 2026-12-04). Trước đây rời trang hay tải lại là mất cả cuộc, và "Xem lịch
sử" chỉ là danh sách câu hỏi, không quay lại được. Nay:

- "Xem lịch sử" nhóm câu theo cuộc hội thoại; mỗi cuộc có nút "Mở lại". Mở lại thì câu hỏi tiếp gửi kèm mã của cuộc đó,
  nên dịch vụ hiểu theo các câu đã hỏi như trước.
- Câu trả lời vẫn không lưu ở dịch vụ: bảng hội thoại chỉ có chữ câu hỏi, như quyết định ở trên. Giao diện giữ các
  lượt đã có câu trả lời trong bộ nhớ phiên (`sessionStorage`) của thẻ trình duyệt (`platform/web/src/chatStore.ts`):
  khóa theo `sub` của người đăng nhập, gói và mục; tối đa 10 cuộc mỗi màn hình; mất khi đóng thẻ; xóa khi đăng xuất và
  khi bấm "Xóa lịch sử". Không dùng `localStorage`: câu trả lời có thể chứa dòng dữ liệu của đơn vị, và bộ nhớ đó còn
  lại sau khi đóng trình duyệt, người dùng sau trên máy dùng chung đọc được.
- Quay lại màn hình trên cùng thẻ thì tiếp cuộc đang mở lần trước. Mở lại một cuộc mà thẻ không còn giữ (thẻ khác, đã
  đóng thẻ) thì màn hình nói rõ câu trả lời không còn và kể lại các câu đã hỏi; câu hỏi tiếp vẫn hiểu theo chúng.

**Đo.** Bộ câu theo vai trò của gói cơ sở vật chất xã có câu hỏi tiếp: `follows` (câu trước) và `resolved` (câu đầy đủ
đúng). `make test` đưa ý định đúng của câu đầy đủ qua bộ luật, gồm câu chuyển sang đơn vị khác phải là K2 (U1), và kiểm
câu đầy đủ đúng qua được bước kiểm câu viết lại.

## Hệ quả

- Mọi câu sau câu đầu của một cuộc hội thoại tốn thêm một lượt mô hình, tới `ASSISTANT_FOLLOWUP_TIMEOUT_SECONDS`, cộng
  vào thời gian chờ của lượt trả lời; chưa đo thời gian thêm vào. Trường hợp xấu nhất (lượt viết lại hết hạn rồi lượt
  trả lời hết `ASSISTANT_TIMEOUT_SECONDS`) có thể vượt thời gian chờ đọc của cổng. Lượt viết lại và lượt trả lời giữ
  lượt sinh riêng, nên câu của người khác có thể chen giữa và câu này nhận 503 "đang bận" như mọi câu khác.
- Mô hình viết lại chưa chạy với mô hình thật; bộ câu hỏi tiếp mới kiểm phần do mã quyết định.
- Bước kiểm tên riêng dựa vào chữ hoa: người hỏi gõ tên đơn vị toàn chữ thường thì tên đó không được giữ bằng mã, chỉ
  bằng lời dặn trong prompt; câu đầy đủ vẫn đi qua U1.
- Viết lại sai ý vẫn cho câu trả lời đúng quyền nhưng sai câu hỏi; người hỏi thấy qua "Hiểu là".
- Thêm một chỗ chứa câu hỏi: bảng hội thoại vào bản sao lưu cùng CSDL; kho lạnh (ADR 0087) không xuất nó.
- Vai trò CSDL `assistant` có thêm SELECT, DELETE trên một bảng.
- Mục hỏi dữ liệu cũ (`AssistantData.tsx`) chưa gửi `conversation_id`; API đã nhận.

## Bổ sung 2026-12-05: mục chỉ hỏi dữ liệu và câu mẫu có trí nhớ

Mục chỉ hỏi dữ liệu (`AssistantData.tsx`, gồm mục "Trợ lý" của gói sinh từ `model.yaml`) nay gửi `conversation_id` như
màn hình hỏi chung, có "Xem lịch sử", và tiêu đề là "Trợ lý" như mục menu. Câu mẫu đã bấm (`/data-queries`) cũng được
nhớ như một câu đã hỏi, ở loại `data` của gói: "xe đó sẵn sàng chưa" sau câu mẫu "Có những xe nào?" được viết lại theo
câu mẫu đó. Dòng hệ quả "Mục hỏi dữ liệu cũ chưa gửi `conversation_id`" ở trên không còn đúng.
