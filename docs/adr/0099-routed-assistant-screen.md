<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0099. Một màn hình trợ lý cho văn bản và dữ liệu, chọn đường theo ý định

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01

## Bối cảnh

Trợ lý có hai mục menu riêng: hỏi văn bản ([ADR 0021](0021-document-assistant.md)) và hỏi dữ liệu ([ADR
0027](0027-data-assistant-guarded-graphql.md), [ADR 0034](0034-model-written-guarded-graphql.md), [ADR
0084](0084-data-assistant-intents.md)). Người dùng phải biết trước câu hỏi của mình thuộc mục nào; câu như "xã mình vượt
bao nhiêu và luật bắt xử lý thế nào" cần cả hai. Bước 3 của ADR 0084 hẹn một mục "Trợ lý" chọn đường theo `kind` của ý
định; schema ý định đã có `documents` và `both` khi mục hỏi cả văn bản.

Ràng buộc:

- Mục hỏi văn bản gửi danh sách văn bản trong thân yêu cầu (`POST /v1/assistant/questions`). Màn hình mới không được
  mở thêm chỗ cho trình duyệt chọn văn bản: danh sách phải đọc từ mục menu, như bảng được phép của hỏi dữ liệu.
- Mặc định bản cài chạy `ASSISTANT_DATA_MODE=graphql`, không dịch ý định; CI và e2e không có mô hình.
- Mỗi lượt đã có nhật ký câu hỏi và dòng giám sát theo loại `documents`, `data` ([ADR 0091](0091-assistant-monitoring-screen.md)).
- Chọn đường không được thành chỗ nới quyền: phần dữ liệu vẫn phải qua đủ bộ luật của ADR 0084.

Các lựa chọn:

| Lựa chọn | Đánh giá |
|---|---|
| Giao diện gọi lần lượt hai đường cũ rồi ghép | Không có ai chọn đường; mỗi câu tốn hai lượt mô hình; danh sách văn bản vẫn đi trong thân yêu cầu |
| Mục mới trỏ tới hai mục cũ bằng mã mục | Không chép cấu hình, nhưng dịch vụ đọc ba mục và kiểm quyền vai trò của từng mục; bộ cài phải kiểm thêm tham chiếu |
| Mục khai cả `documents` lẫn `data`; một route mới đọc mục, chọn đường, gọi đúng đường cũ | Chọn: hợp đồng cấu hình chỉ bỏ một ràng buộc, mọi bước kiểm sẵn có (văn bản có thật, guard) chạy nguyên |
| Chọn đường bằng từ khóa khi không dịch ý định | Loại: "bao nhiêu", "mấy" có ở cả câu hỏi văn bản (thời hạn, diện tích) lẫn câu hỏi số liệu |

## Quyết định

**Cấu hình.** `contracts/assistant.schema.json` nhận mục khai cả `documents` lẫn `data`; `examples` (câu mẫu văn bản)
vẫn chỉ dùng cùng `documents`. Mục như vậy mở màn hình hỏi chung; mục chỉ khai một trong hai chạy như trước. Gói trỏ
menu của mình tới màn hình hỏi chung bằng cách thêm một mục như vậy (gói cơ sở vật chất xã: mục `ask`, nhãn "Hỏi chung";
nhãn không là "Trợ lý" vì thanh bên đã gom mọi mục trợ lý dưới nhóm tên đó); khối `data` được chép vì tệp cấu hình không
trỏ được sang tệp khác.

**Route.** `POST /v1/assistant/routed-questions` nhận `question`, `app`, `item`, tùy chọn `route` (`documents`,
`data`, `both`: nút đổi đường người hỏi bấm) và `pin` (nút hỏi lại K1). Dịch vụ đọc cấu hình mục bằng token người hỏi;
văn bản được hỏi lấy từ `documents` của mục, thân yêu cầu không có trường đó. Đường chọn theo thứ tự:

| Điều kiện | Đường | `routed_by` |
|---|---|---|
| Có `pin` | dữ liệu | `user` |
| Có `route`; mục không có đường đó là 400 | đường đã bấm | `user` |
| Mục chỉ có một đường | đường đó | `item` |
| `ASSISTANT_DATA_MODE=intents` và gói có lớp ngữ nghĩa | `kind` của ý định: `documents`, `data`, `both`; `unclear` hay ý định sai dạng là `unclear` | `intent` |
| Còn lại | văn bản | `fallback` |

Theo ý định, mô hình dịch một lần với schema có `documents` và `both`, prompt thêm một đoạn nói nghĩa hai giá trị đó
(prompt của `/data-questions` không đổi); cùng bản dịch đi vào phần dữ liệu, không dịch lại. `both` chỉ thêm đường văn
bản: phần dữ liệu đổi `kind` thành `data` rồi qua đúng bộ luật. `unclear` vẫn chạy phần dữ liệu, bộ luật trả K1 (luật
V3) hay K3 (luật V1). Phần dữ liệu chạy trước. Mọi lượt mô hình của một câu hỏi chung một hạn
`ASSISTANT_TIMEOUT_SECONDS` tính từ lúc nhận câu: đã dịch ý định hay đã chạy phần dữ liệu thì phần văn bản chỉ nhận phần
còn lại, hết hạn thì 504 (có dòng nhật ký như mọi lỗi 5xx), để hai lượt mô hình không vượt thời gian chờ của cổng.

Không dịch ý định thì văn bản đi trước: đường đó từ chối ở bước tìm khi không có đoạn đủ gần mà không cần mô hình, và
câu hỏi số liệu chỉ cần một lần bấm "Hỏi trong dữ liệu". Dòng đường trên màn hình nói rõ điều này.

Phản hồi gồm `route`, `routed_by`, `documents` (đúng `Answer` của hỏi văn bản) và `data` (đúng `DataAnswer` của hỏi dữ
liệu), null khi đường không gồm phần đó. Mỗi phần ghi nhật ký câu hỏi và dòng giám sát của chính đường đó, cùng cách ghi
lỗi như route riêng; bản dịch lỗi (mô hình chưa chạy, quá giờ) ghi như một câu hỏi dữ liệu lỗi. Không có bảng hay cột
mới.

**Hội thoại và lời giải thích.** Route nhận `conversation_id` ([ADR 0101](0101-assistant-conversation-memory.md)):
câu hỏi tiếp được viết lại thành câu đầy đủ trước khi chọn đường, nên bản dịch ý định, cả hai phần và nhật ký đều thấy
câu đó; phản hồi có `understood_as`, màn hình hiện "Hiểu là: ...". Bảng trí nhớ chỉ có hai loại `documents`, `data`,
nên hội thoại của màn hình hỏi chung nằm ở loại `data` của gói; mã cuộc hội thoại riêng của màn hình giữ câu trước của
nó tách khỏi màn hình khác. Nút hỏi lại K1 và nút đổi đường gửi lại câu đầy đủ đó; câu kèm `pin` không được viết lại
hay nhớ thêm lần nữa. Phần dữ liệu theo ý định mang lời giải thích đã kiểm
([ADR 0100](0100-verified-data-explanation.md)) như ở `/data-questions`, dùng nốt hạn bắt đầu từ lượt dịch.

**Màn hình.** Ô hỏi, câu mẫu văn bản (hỏi thẳng đường văn bản) và câu mẫu dữ liệu (chạy câu viết sẵn qua
`/v1/assistant/data-queries`, không cần mô hình). Kết quả:

- Một dòng "Đã hỏi trong ...: vì sao" kèm nút đổi sang đường khác mà mục có.
- Phần "Số liệu": dòng phạm vi đứng đầu, câu theo mẫu, bảng nếu có. K1 hiện lời hỏi lại và một nút cho mỗi lựa chọn,
  bấm là gửi lại kèm `pin`; K2 chỉ có lời cố định; K3 kèm điều hỏi được. "Cách quyết" đóng sẵn: mã luật kèm nghĩa ngắn,
  nguồn, tập dòng, số đo, điều kiện lọc, câu truy vấn do mã dựng. Câu trả lời không theo ý định hiện như màn hình hỏi
  dữ liệu.
- Phần "Văn bản": câu trả lời, câu trích kèm tên văn bản, vị trí và ghi chú chữ nhận dạng (ADR 0092). Đứng cạnh số
  liệu thì có dòng "Đây là quy định chung, không phải số liệu của đơn vị bạn."
- Hỏi cả hai mà một phần bị từ chối, phần kia có câu trả lời: phần bị từ chối thu thành một dòng có nút hỏi lại riêng
  đường đó.

## Hệ quả

- Một mục hỏi được cả hai loại câu.
- Ở chế độ mặc định không có chọn đường thật: câu hỏi số liệu gõ tay cần một lần bấm. Chọn đường theo ý định cần
  `ASSISTANT_DATA_MODE=intents` và gói có lớp ngữ nghĩa; mục mẫu của lõi không có lớp đó nên luôn đi văn bản trước.
- Đúng đường chưa đo: bộ câu hỏi theo vai trò (ADR 0084) chưa ghi đường đúng cho từng câu. Chọn đường theo ý định mới
  chạy với mô hình giả trong kiểm thử đơn vị, chưa chạy với mô hình thật.
- Câu trả lời một con số chưa có nút mở dòng nguồn; "Cách quyết" ghi nguồn, tập dòng và câu truy vấn.
- Theo ý định, câu hỏi văn bản chịu thêm một lượt dịch trước khi tìm đoạn.
- Lịch sử của màn hình hỏi chung lẫn với hội thoại hỏi dữ liệu gõ qua API của cùng gói trong danh sách "Xem lịch sử";
  một loại riêng cần đổi ràng buộc của bảng trí nhớ.

## Bổ sung 2026-12-02 (#323): mục cũ chuyển sang màn hình hỏi chung

Gói cơ sở vật chất xã bỏ hai mục "Hỏi dữ liệu cơ sở" (`ask-data`) và "Hỏi văn bản" (`ask-documents`), chỉ giữ "Hỏi
chung" (`ask`); câu mẫu "Cơ sở nào đang dôi dư?" và câu mẫu văn bản của hai mục cũ chuyển vào `assistant/ask.yaml`,
nên khối `data` không còn bản chép nào phải giữ khớp. Nhóm mẫu của lõi bỏ `ask-example` và `ask-data-example`, chỉ giữ
"Hỏi chung mẫu" (`ask-routed-example`). Smoke, e2e và bộ câu đo trợ lý chạy trên các mục còn lại: câu mẫu dữ liệu và
câu gõ tự do vẫn gửi tới `/v1/assistant/data-queries`, `/data-questions` với mục hỏi chung, vì hai route đó nhận mọi
mục có khối `data`.

Thành phần vẫn mở màn hình hỏi văn bản cho mục chỉ khai `documents` và màn hình hỏi dữ liệu cho mục chỉ khai `data`;
`contracts/examples/assistant.example.yaml` và `assistant-data.example.yaml` giữ làm ví dụ của hai dạng đó. Không gói
nào trong repo còn mục dạng đó, nên hai màn hình chỉ còn kiểm thử đơn vị của giao diện. Ý "tắt câu gõ tự do sinh
GraphQL trên mục cũ" của #323 không còn việc để làm: mục cũ đã bỏ, dịch vụ không đổi.

`make app-install` và `make seed` xóa mục menu của gói, của lõi không còn trong tệp khai báo (`scripts/app-deploy.py`,
`MENU_SQL`), nên bản cài cũ mất các mục đó sau khi chạy lại hai lệnh. Phần chỉnh của quản trị org trên mục đã bỏ
(`platform.config_overrides` không có khóa ngoại tới menu) vẫn nằm trong bảng, không hiện ở đâu, nhưng `make
preset-export` vẫn xuất nó và `make install` từ mẫu đó dừng ở dòng chỉnh mục chưa cài. Vì vậy bấm "Về mặc định" trên
mục cũ trước khi nâng cấp; đã nâng cấp rồi thì quản trị org xóa dòng đó qua `delete_platform_config_overrides`
([docs/api.md](../api.md)), lệnh xóa không qua bộ kiểm của bảng.

## Bổ sung 2026-12-05: chọn đường theo nội dung, hỏi thêm đường kia khi không có căn cứ

Mô hình có lúc gửi câu hỏi danh sách ("Xã mình có những cơ sở nào?") sang văn bản, và người hỏi nhận "không tìm thấy
căn cứ". Thêm từ khóa cho từng kiểu câu chỉ vá câu đã gặp, và tên văn bản trùng chữ với dữ liệu ("trụ sở", "cơ sở").

- **Căn cứ cho bước chọn đường.** Prompt đã có thực thể, số đo, chiều lọc của lớp ngữ nghĩa; nay có thêm tên các văn
  bản của mục, đọc từ `platform_knowledge_documents` bằng token người hỏi. Đoạn `DOCUMENTS` bảo chọn theo nơi có câu
  trả lời: bản ghi hay con số của đơn vị là `data`, nội dung văn bản là `documents`, cần cả hai là `both`. Prompt của
  `/data-questions` không đổi.
- **Hỏi thêm một lần.** Chỉ khi mô hình chọn đường (`routed_by` là `intent`, không phải `both`) và đường đó không có căn
  cứ: văn bản không có đoạn đủ gần hay mô hình nói các đoạn không đủ; dữ liệu dừng ở luật V1, V2, V3. Lời từ chối vì
  quyền hay phạm vi (U1, U2, R1, R2, W1, W2, T1, K2) không hỏi thêm: đó là câu trả lời đúng. Hỏi văn bản thêm là một
  lượt mô hình; hỏi dữ liệu thêm là một lần dịch lại chỉ cho dữ liệu, không xin lời giải thích, và không chạy khi bật
  hai lần dịch (T1). Cùng hạn chung; hết hạn, lỗi hay đường kia cũng không có căn cứ thì giữ câu trả lời đầu.
- Phản hồi thêm `fallback_from` (đường đã thử trước), `route` là đường được hỏi thêm, có cả hai phần. Bong bóng ghi
  "Không có trong văn bản; trả lời từ số liệu." (hay ngược lại), lý do của phần đầu nằm trong "Chi tiết". Mỗi phần ghi
  nhật ký và dòng giám sát như trước, không thêm mã lý do.

## Bổ sung 2026-12-05: kho tài liệu chung, mức 1

Mục hỏi chung có thể khai `documents: unit` (ADR 0021, bổ sung cùng ngày): đường văn bản tìm trong mọi văn bản đã nạp
cho đơn vị của người hỏi, và bước chọn đường nhận tên của mọi văn bản đó. Mục "Trợ lý" của gói cơ sở vật chất xã dùng
cách này. Kho tài liệu chung mức 1; mức 2, tệp ở Ổ đĩa và Công văn với quyền từng tệp, là việc sau.
