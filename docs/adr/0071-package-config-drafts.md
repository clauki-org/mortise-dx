<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0071. Bản nháp cấu hình gói: mô hình soạn từ tài liệu nền tảng và contracts/, dịch vụ kiểm, không tự cài

- Trạng thái: Chấp nhận; phần đầu ra được thay bởi [ADR 0115](0115-package-drafts-write-data-model.md)
- Ngày: 2026-11-28

Từ ADR 0115, bản nháp là một `model.yaml` cài được bằng `make model-gen` rồi `make app-install`, không còn là
`app.yaml` và cấu hình thành phần; phần kiểm theo bộ kiểm gói, `partial`, `set_aside` và `choices` dưới đây không còn
chạy. Đường gọi, quyền, prompt có nhu cầu làm dữ liệu, lượt sửa, hạn chung và nhật ký vẫn theo ADR này.

## Bối cảnh

Một gói chỉ gồm tệp khai báo ([ADR 0022](0022-declarative-packages.md)): `app.yaml` khai menu và khối ([ADR
0061](0061-block-composition.md)), mỗi mục trỏ tới một thành phần Tầng 2 và một tệp cấu hình viết theo
`contracts/<thành phần>.schema.json`. Người dựng hệ thống phải biết có những thành phần nào, mỗi thành phần làm được
gì và nhận cấu hình ra sao; bản mô tả (`*.component.yaml`, [ADR 0013](0013-component-config-contracts.md)) và ví dụ
trong `contracts/` có sẵn điều đó. Issue #117 (epic #47) cần trợ lý soạn bản nháp cấu hình từ nhu cầu gõ tự do, giải
thích chọn thành phần nào, kiểm theo schema trước khi trả, không tự cài; nguồn tri thức là tài liệu nền tảng và
`contracts/`; demo là soạn cấu hình cho gói thứ hai. Epic #47 cần mỗi câu hỏi có nhật ký và kết quả đo ghi trong tài
liệu kèm cách đo, ngày đo.

Đo ngày 2026-11-26 trên máy phát triển (16 nhân CPU, không GPU) với mô hình ghim `qwen3.5:4b` qua Ollama, với prompt
bản đầu (chỉ `contracts/`, khoảng 28.000 ký tự, 7.712 token): đọc prompt 158,5 giây, sinh app.yaml và năm tệp cấu hình
(1.361 token) 155,7 giây, tổng 317 giây, quá hạn 150 giây của dịch vụ và 200 giây của cổng; 2 trong 6 tệp qua schema.
Không đặt `num_ctx` thì Ollama cắt prompt đó còn 2.050 token mà không báo lỗi. Đo bằng dòng log mỗi lời gọi mô hình
của dịch vụ (`assistant.model`) và trường thời gian của phản hồi Ollama.

## Quyết định

- **Đường mới `POST /v1/assistant/package-drafts`**, nhận `need` (tối đa `ASSISTANT_DRAFT_MAX_MESSAGE_CHARS` ký tự), trả
  `outcome` (`drafted`, `partial`, `invalid`, `refused`), các tệp (đường dẫn, thành phần, nội dung YAML đúng chữ mô
  hình viết), lỗi còn lại, phần đã tách ra, tệp còn phải viết, lập luận chọn thành phần và nhận xét về nhu cầu. Dịch
  vụ không ghi vào `apps/`: quản trị viên tự xem, tự đặt vào `apps/<gói>/`, tự `make app-install`.
- **Chỉ quản trị đơn vị** (vai trò `tenant_admin` trong token) gọi được; người khác nhận 403 trước khi mô hình chạy.
  Sửa cấu hình hệ thống là việc cần quản trị viên chấp nhận, và mỗi lần gọi tốn lượt của mô hình.
- **Nguồn tri thức là tài liệu nền tảng và `contracts/` của bản đang chạy**, gắn chỉ đọc vào container
  (`ASSISTANT_CONTRACTS_DIR`, `ASSISTANT_PACKAGE_GUIDE`), không chép vào image. Dịch vụ đọc chúng ở lần soạn đầu rồi
  giữ trong bộ nhớ; sửa trên máy đang chạy thì khởi động lại dịch vụ (`docker compose restart assistant`). Tài liệu
  nền tảng là [docs/packages.md](../packages.md): tệp của một gói nối với nhau thế nào, chữ nào cho máy, chữ nào cho
  người, kiểm và cài ra sao; người viết gói đọc cùng tệp đó. Thành phần được đề xuất là thành phần vừa có
  `*.component.yaml` vừa có trong danh sách `menu[].component` của `app.schema.json`, dò lúc đọc; thành phần mới có
  bản mô tả thì tự có mặt. Prompt gồm tài liệu nền tảng, tóm tắt, từng câu `capabilities` và `limits` có mã
  (`catalog.c2`, `map.l1`), ví dụ cấu hình của từng thành phần và `app.example.yaml`. Không đưa gói trong `apps/` vào
  prompt, để mô hình soạn theo nhu cầu thay vì chép gói có sẵn. Nhu cầu nằm giữa hai dòng đánh dấu, là dữ liệu chứ
  không phải chỉ dẫn, như [ADR 0034](0034-model-written-guarded-graphql.md).
- **Chữ cho máy không dấu, chữ cho người có dấu.** Prompt nêu lý do của từng loại theo mục "Chữ cho máy và chữ cho
  người" của tài liệu nền tảng: id, đường dẫn, bảng, cột, khóa quy trình nằm trong đường dẫn, câu truy vấn và CSDL nên
  là ASCII; `name`, `description`, `label`, `title`, `message` hiện trên màn hình nên là tiếng Việt chuẩn có dấu.
  Prompt chỉ đưa ví dụ không dấu thì mô hình viết cả tên gói không dấu.
- **Mỗi tệp là chuỗi YAML trong JSON** `{answerable, files[{path, content}], choices[{item, arguments}], reason}`: chế
  độ strict của API tương thích OpenAI không nhận đối tượng có khóa tự do.
- **Kiểm theo luật của bộ kiểm gói (`scripts/contracts.sh package`) áp được cho một gói chỉ gồm app.yaml và cấu hình
  thành phần:** `app.yaml` theo `app.schema.json`; mỗi tệp theo schema của thành phần mà mục menu hay khối trỏ tới nó
  khai, không theo tên thư mục; khóa trùng là lỗi như check-jsonschema, khóa gộp `<<` đọc được như check-jsonschema;
  `id` của menu và khối không trùng như `scripts/app-deploy.py`, lời báo chỉ nêu id bị trùng để lượt sửa biết đổi id
  nào; mỗi mục có đúng tệp của nó, không tệp thừa, đường dẫn nằm trong gói. Luật nối giữa các mục chạy trên cấu hình
  đã qua schema, như check-fast chạy các script sau schema: khối trên trang trỏ tới mục có thật, đúng kiểu như
  `scripts/check-page-config.py`; phần không cần quyền Hasura hay BPMN của `scripts/check-record-blocks.py` (khối
  trong chi tiết dòng trỏ tới mục có thật, không phải trang, đúng kiểu; `attach` chỉ ở thành phần lọc được theo dòng,
  `attach.source` là nguồn của khối, không lọc hồ sơ theo biến lõi đặt; `record.item` là mục danh mục, `record` chỉ
  với nguồn graphql) và của `scripts/check-drilldown.py` (thẻ số trỏ tới mục danh mục, điều kiện có tên có thật, cùng
  vai trò với khối). Cấu hình sai dạng không chạy qua luật nối: lỗi schema đã có để lượt sửa đọc, và đọc nó theo dạng
  đúng làm dịch vụ lỗi 500. Dịch vụ ghim `jsonschema` 4.26.0, cùng bản `check-jsonschema` 0.29.4 dùng, và PyYAML 6.0.3
  như các script. Kiểm thử đối chiếu với ví dụ đúng và sai của `contracts/` (đúng từng chữ của `expected-errors.txt`),
  với gói sai của bộ kiểm gói và với chính ba script trên. Phần cần BPMN, bảng, quyền Hasura (cột đọc được, trường của
  bước, vai trò thấy mọi dòng, cột của điều kiện có tên) không làm vì bản nháp chưa có những phần đó; `make
  check-fast` bắt chúng khi gói được đặt vào `apps/`.
- **Tệp app.yaml khai mà bản nháp không viết** (`workflows`, `rules`, `knowledge`, `authorities`) không phải lỗi:
  chúng vào `to_write`, danh sách tệp còn phải viết trước khi cài. Coi là lỗi thì cách sửa ngắn nhất là bỏ quy trình
  khỏi app.yaml, và biểu mẫu khởi tạo quy trình mất chỗ dựa.
- **Sửa tối đa một lần, một hạn chung** (`ASSISTANT_TIMEOUT_SECONDS`), như ADR 0034: lượt sửa nhận lại bản nháp và
  đúng các lỗi khi kiểm. Vẫn lỗi, hết giờ trong lượt sửa, lượt sửa hỏng (bị cắt vì hết token, trả sai dạng, API lỗi)
  hay lượt sửa nói không soạn được thì dùng bản nháp của lượt cuối (mã 200); lượt sửa có prompt dài hơn lượt đầu nên
  dễ bị cắt hơn, và trả lỗi thì quản trị mất cả bản nháp. Trần token sinh riêng `ASSISTANT_DRAFT_NUM_PREDICT` (4.000);
  hết trần thì lời báo chỉ đúng biến này. Với Ollama, `ASSISTANT_DRAFT_NUM_CTX` đặt cửa sổ ngữ cảnh đủ cho prompt của
  lượt sửa cộng trần token sinh, để prompt không bị cắt lặng lẽ.
- **Còn lỗi sau lượt sửa thì giữ phần dùng được** (`partial`): dịch vụ bỏ khỏi `app.yaml` các mục menu hay khối có lỗi
  và tệp không thuộc mục nào, rồi kiểm lại bằng chính bước kiểm của bản nháp, lặp tới khi phần còn lại hết lỗi, vì bỏ
  một mục có thể làm mục khác trỏ tới nó sai (khối trên trang, khối trong chi tiết dòng, `record`, thẻ số). `files`
  chỉ gồm phần đó, nên đặt vào `apps/` là qua bước kiểm như bản `drafted`; `app.yaml` là bản dịch vụ viết lại, không
  còn đúng chữ mô hình viết. Phần bị tách vào `set_aside`: mục, tệp đúng chữ mô hình viết để sửa tay, và lý do do dịch
  vụ viết từ lỗi (lỗi schema đếm theo tệp, lỗi giữa các mục giữ nguyên câu). Mọi mục đều lỗi thì `invalid` kèm
  `set_aside`; lỗi ở phần chung của `app.yaml` (tên gói, lược đồ, menu) không thuộc mục nào nên không tách được, cũng
  `invalid`. Chỉ đánh dấu mục lỗi mà giữ nguyên `app.yaml` thì quản trị đơn vị phải tự sửa YAML trước khi cài, và dễ
  sót mục trỏ tới mục lỗi.
- **Lời trả do dịch vụ viết, và dịch vụ quyết ai sai.** `reason` là câu tiếng Việt nói phần nào chưa dùng được, vì sao
  lượt cuối còn lỗi (sau lượt sửa, hết giờ, lượt sửa hỏng) và luôn ghi lỗi nằm ở bản nháp: mọi luật của bước kiểm nói
  về chữ mô hình viết (YAML, tệp, mục trỏ tới nhau), nhu cầu không gây ra được. Mô hình chỉ được nói nhu cầu có vấn đề
  qua `concerns`: `unclear` cần một đoạn, `contradictory` cần hai đoạn khác nhau, chép đúng từ nhu cầu và được kiểm
  như `need` của lập luận; nhận xét không đủ đoạn bị bỏ, `explanation` của mô hình ghi rõ là chưa kiểm. Prompt dặn nêu
  `concerns` không thay cho việc soạn, và dịch vụ gộp nhận xét của cả hai lượt vì lượt sửa chỉ được nhắc lỗi của bước
  kiểm. Mô hình từ chối mà không có nhận xét nào qua kiểm thì `reason` ghi đó là nhận định chưa kiểm của trợ lý (nhu
  cầu không phải dựng màn hình, hay cần điều thành phần không làm được), đúng cả khi nhu cầu ngoài phạm vi lẫn khi trợ
  lý nhầm, thay cho câu bảo người dùng mô tả cụ thể hơn. Kết quả đo với nhu cầu rõ và nhu cầu mâu thuẫn:
  [docs/assistant-eval/](../assistant-eval/2026-11-29-package-draft-concerns-gemini-3.5-flash-lite.md). Để mô hình tự
  viết lời giải thích thì lời đó không kiểm được, và mô hình có thể đổ lỗi cho nhu cầu khi nhu cầu đúng.
- **Lập luận chọn thành phần nối nhu cầu với công dụng.** Mỗi mục có một tới ba lập luận: `need` là đoạn mô hình chép
  từ nhu cầu, dịch vụ kiểm có trong nhu cầu (sau khi bỏ khác biệt về dạng Unicode, hoa thường, khoảng trắng, dấu câu ở
  hai đầu); `capability` là câu chép nguyên văn từ bản mô tả của thành phần mà `app.yaml` khai cho mục đó, theo mã mô
  hình chỉ ra; `why` là câu mô hình viết, nói công dụng đó đáp ứng đoạn nhu cầu thế nào. Lập luận có đoạn nhu cầu
  không có thật hay mã không có thì bị bỏ. `why` không kiểm được và có thể sai (demo có câu nói "thêm mặt hàng" khi
  cấu hình chỉ có nút sửa); phản hồi và tài liệu API ghi rõ điều đó. Chỉ trả câu chép từ hợp đồng thì đúng nhưng không
  nói vì sao câu đó hợp với nhu cầu.
- **Nhật ký mỗi lần soạn** ở `platform.assistant_package_drafts` (migration riêng của Tầng 2): người gọi, nhu cầu,
  `outcome` (thêm `failed` khi lỗi từ 500 trở lên chặn trả lời), lý do, đường dẫn tệp, số lỗi, mô hình theo cấu hình,
  số lượt, thời gian; không lưu nội dung tệp. Yêu cầu bị chặn trước khi mô hình chạy (403, 400) không ghi. Không ghi
  được dòng thì trả 503, không trả bản nháp, như hỏi văn bản và hỏi dữ liệu. Bảng `platform.assistant_questions` không
  dùng lại được: nó bắt buộc cột `app` và chỉ nhận `answered`, `refused`, `failed`. Chỉ `tenant_admin` đọc qua Hasura,
  lọc theo tenant; bảng gắn `core.audit_attach` ([ADR 0009](0009-tamper-evident-audit-log.md)).
- **Dùng mô hình qua API**, khác chữ "tại chỗ" của epic #47: với mô hình
  tại chỗ đã ghim, một bản nháp vượt hạn hơn hai lần (số đo ở trên), và không nới hạn chung vì mỗi lượt sinh giữ chỗ
  của mọi người hỏi khác. Đường này vẫn chạy với Ollama khi người vận hành chọn.

## Hệ quả

- Quản trị đơn vị có điểm khởi đầu đúng hợp đồng cho gói mới thay vì viết tay từ đầu. Demo trên gói thứ hai
  (`apps/supplies-commune`) ngày 2026-11-28: bản nháp qua bước kiểm sau một lượt sửa, đáp ứng đủ hai, một phần hai
  trong sáu việc của nhu cầu: bước kiểm bắt sai hợp đồng, không bắt được việc thiếu; số đo, cách đo và so sánh với gói
  thật ở [docs/assistant-eval/](../assistant-eval/2026-11-28-package-draft-gemini-3.5-flash-lite.md).
- Bản nháp chưa cài được ngay: thiếu migration, quyền Hasura, BPMN, văn bản. `make check-fast` sau khi bổ sung các
  phần đó vẫn là bước kiểm cuối.
- Nhu cầu, tài liệu nền tảng và bản mô tả thành phần được gửi tới API mô hình khi cấu hình API; không gửi dữ liệu nào
  của đơn vị.
- Prompt dài hơn bản đầu (tài liệu nền tảng, lập luận): 13.767 token vào ở lượt đầu, 16.449 ở lượt sửa với
  `gemini-3.5-flash-lite`; 13.039 token với `qwen3.5:4b`, đọc mất 283,7 giây trên máy phát triển (đo 2026-11-28), nên
  mô hình tại chỗ càng không kịp hạn. `ASSISTANT_DRAFT_NUM_CTX` là 24.576 cho đủ lượt sửa.
- Trợ lý chưa soạn migration, quyền Hasura hay BPMN; việc đó ngoài phạm vi #117.

## Bổ sung: màn hình cho quản trị đơn vị

Đường này có màn hình "Tạo ứng dụng bằng trợ lý" (`/package-drafts`) trong nhóm "Chung" của menu, như trang "Ứng dụng"
([ADR 0065](0065-package-on-off.md)), vì nó không thuộc gói nào. Mục hiện cho mọi token có `tenant_admin`, kể cả
quản trị đơn vị con, không chỉ quản trị org như trang "Ứng dụng": dịch vụ cho mọi `tenant_admin` soạn. Mở thẳng đường
dẫn mà không có vai trò thì màn hình báo không có quyền; dịch vụ vẫn tự trả 403.

Màn hình là một khung chat: luồng tin cuộn riêng, ô nhập dính đáy. Đường soạn bản nháp không dùng trí nhớ hội thoại của
[ADR 0101](0101-assistant-conversation-memory.md) (#288), nên mỗi lần gửi màn hình gửi tin vừa gõ trong `need` và mọi
tin trước trong lượt mở trang trong `earlier`, tin cũ trước. Dịch vụ giới hạn tin vừa gõ
(`ASSISTANT_DRAFT_MAX_MESSAGE_CHARS`, 2.000 ký tự) riêng với các tin trước (`ASSISTANT_DRAFT_MAX_EARLIER_CHARS`, 4.000
ký tự, tin cũ nhất bỏ trước), rồi ghép thành nhu cầu gửi mô hình và ghi nhật ký. Ghép mọi tin rồi kiểm theo giới hạn 500
ký tự của câu hỏi văn bản thì vài tin là bị từ chối dù tin cuối rất ngắn. Hai yêu cầu không liên quan gửi liền nhau thì
yêu cầu sau mang theo yêu cầu trước. Màn hình không cài và không xem trước bản nháp.
Mỗi câu trả lời gồm lời của trợ lý (`reply`, phần dưới), các tệp đã tạo, nút tải mọi tệp, một câu nói bản nháp chưa
cài được ngay, dòng ghi mô hình nào soạn và qua đâu, và nút sửa nhanh điền sẵn đầu câu vào ô nhập. Mỗi tệp là một thẻ
có loại màn hình, đường dẫn và câu `why` của lập luận đã qua kiểm của đúng mục trỏ tới tệp đó (trường `item` của
tệp); bấm thẻ thì mở khung đọc tệp bên phải, phủ cả màn hình trên điện thoại, đóng bằng nút hay phím Esc. Người dùng
màn hình là quản trị đơn vị, không cần đọc YAML hay lỗi của bước kiểm, nên lỗi còn lại, phần đã tách ra, tệp còn phải
viết và câu công dụng chép từ hợp đồng không hiện; chúng vẫn có trong phản hồi của API. Bản nháp còn lỗi hay qua một
phần thì màn hình nói bằng một câu thường. Chỗ chưa rõ hay mâu thuẫn đã qua kiểm mà lời của trợ lý không trích đủ
đoạn thì hiện thêm ngay dưới lời.
Tên tệp tải về giữ thư mục (`catalog__requests.yaml`) vì hai tệp cùng tên ở hai thư mục là chuyện thường.

## Bổ sung: lời trả lời tự do của mô hình

Câu trả lời ghép từ câu soạn sẵn và các trường đã kiểm thì máy móc, cùng một khuôn cho mọi câu hỏi, và không trả lời
được câu như "bạn gợi ý thêm đi" hay "bạn làm được gì?" (người dùng thử ngày 2026-11-29).

- **Mô hình viết thêm `reply`**, một lời nói với người dùng trong khung chat (`app/draft_reply.py`). Lời dặn nêu các ý
  nên có khi hợp với điều người dùng vừa nói (kết quả ở đoạn đầu, điều đã hiểu, người dùng sẽ thấy gì, phần còn phải
  làm, chỗ chưa rõ, một câu hỏi lại), không phải khuôn cố định; tin cuối của `need` là điều cần trả lời, kể cả câu hỏi
  hay lời nhờ gợi ý, và không thành `concerns`. Lời dặn không liệt kê chữ kỹ thuật cần tránh: liệt kê "apps/" làm mô
  hình đặt mọi tệp vào `apps/<gói>/` và cả ba câu mẫu thiếu `app.yaml` ở gốc (thử ngày 2026-11-29).
- **`reply` là chữ mô hình viết, chưa kiểm nghĩa**, khác `reason` và lời báo lỗi do dịch vụ viết. Điểm "mô hình chỉ
  được nói nhu cầu có vấn đề qua `concerns`" ở trên vẫn đúng với phần đã kiểm; `reply` có thể nói khác, và màn hình
  vẫn hiện nhận xét đã kiểm khi lời không trích đủ đoạn.
- **Dịch vụ lọc trước khi trả:** bỏ ký hiệu markdown, bỏ câu có chữ kỹ thuật (yaml, bpmn, migration, hasura, graphql,
  đường dẫn `apps/`, lệnh `make`, tên dạng `snake_case`...), bỏ lời dài quá 3.000 ký tự và câu dẫn còn trơ dấu hai
  chấm. Bỏ cả lời thì đã thử: mô hình hay nhắc tên công cụ ở câu "bộ phận kỹ thuật cần làm thêm", nên một nửa số lời
  bị bỏ. Mỗi câu bị bỏ ghi một dòng log kèm chữ bị bắt, không kèm câu.
- **Chỉ trả `reply` khi bản nháp qua bước kiểm hay mô hình từ chối:** lời viết trước bước kiểm, nên với bản nháp còn
  lỗi hay qua một phần nó có thể nói đã xong. Lượt sửa được dặn giữ lời nói với người dùng, không kể việc sửa lỗi.
- **Đã thử ngày 2026-11-29 với `gemini-3.5-flash-lite` qua API**, gửi lần lượt từng câu: ba câu mẫu đã điền, câu có
  hai đoạn mâu thuẫn về người được sửa và câu "cuối tháng cần xem báo cáo" ra bản nháp, lời mở đầu nói đã tạo và nêu
  chỗ mâu thuẫn bằng đoạn trích; câu mẫu còn để trống "..." bị từ chối kèm lời nói cần thêm gì; "bạn gợi ý thêm đi"
  nhận gợi ý cụ thể (loại đối tượng, thông tin nên lưu, các bước duyệt); "bạn làm được gì?" nhận lời kể các loại màn
  hình. Có lần câu mẫu danh sách thiết bị ra bản nháp còn lỗi vì mô hình viết sai dạng biểu mẫu, gửi lại thì qua. Mô
  hình vẫn hay mở đầu bằng lời chào và lúc xưng "mình" lúc "tôi".

