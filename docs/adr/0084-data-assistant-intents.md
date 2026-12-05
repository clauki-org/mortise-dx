<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0084. Trợ lý hỏi dữ liệu theo ý định: lớp ngữ nghĩa của gói, quyết định bằng mã

- Trạng thái: Đề xuất
- Ngày: 2026-12-01
- Sửa đổi bởi: [ADR 0100](0100-verified-data-explanation.md) (bảng X)

## Bối cảnh

Trợ lý hỏi dữ liệu để mô hình viết một câu GraphQL, guard kiểm, rồi chạy bằng token người hỏi với vai trò `user`
([ADR 0027](0027-data-assistant-guarded-graphql.md), [ADR 0034](0034-model-written-guarded-graphql.md)). Hasura lọc
dòng nên không lộ dòng ngoài quyền, nhưng câu trả lời không mang phạm vi: cán bộ được giao 2 cơ sở hỏi "xã có bao
nhiêu cơ sở" nhận số 2 mà không có gì nói đó chỉ là phần của mình. Chống "hỏi đơn vị khác" chỉ là một lời dặn trong
prompt (`platform/services/assistant/app/data_model.py`), và vai trò bị ghim là `user` kể cả khi người hỏi là lãnh
đạo (`platform/services/assistant/app/data_run.py`).

Yêu cầu: quyền không do mô hình quyết định; có nghi ngờ về phạm vi thì không trả lời; người hỏi không phải chọn phạm
vi trước khi hỏi.

Ba ràng buộc có sẵn:

- Phạm vi dòng là của từng cặp nguồn và vai trò, không của vai trò: ở gói cơ sở vật chất xã, `user` đọc cơ sở được
  giao nhưng đọc biên chế của cả xã (`apps/facilities-commune/hasura/tables.yaml`).
- Điều kiện qua quan hệ đổi nghĩa theo vai trò, vì Hasura lọc dòng của bảng đích bằng quyền của vai trò đang dùng
  ([ADR 0072](0072-drill-down-and-data-quality.md)).
- Số của cả đơn vị là cột của view do migration của gói tính, thành phần không tự đếm
  ([ADR 0033](0033-dashboard-component.md)).

Các lựa chọn đã xét:

| Lựa chọn | Đánh giá |
|---|---|
| Giữ GraphQL do mô hình viết, thêm nhãn phạm vi theo nguồn | Rẻ nhất; mô hình vẫn chọn bảng và viết điều kiện, câu trả lời không dựng được thành câu có phạm vi |
| So số đếm với một vai trò rộng hơn để biết kết quả bị cắt | Loại: từ chối phụ thuộc dòng bị che nên thành phép thử; dịch vụ cần quyền đọc riêng, trái ADR 0021 |
| Người hỏi chọn phạm vi trước khi hỏi | Loại: nặng cho người dùng |
| Chỉ câu mẫu viết sẵn có tham số | Chặt nhưng chỉ hỏi được câu gói đã viết (ADR 0034 đã loại) |
| Mô hình dịch câu hỏi thành ý định theo schema đóng; mã quyết định, dựng câu truy vấn và câu trả lời | Chọn: mô hình không viết GraphQL, không chọn bảng; mọi quyết định về phạm vi kiểm được bằng kiểm thử không cần mô hình |

## Quyết định

**Ai quyết định gì.** Hasura quyết định dòng nào đọc được, bằng token người hỏi; dịch vụ không có quyền đọc riêng.
Mã của dịch vụ quyết định có trả lời hay không và ghi phạm vi nào. Mô hình chỉ quyết định nghĩa của câu hỏi. Lớp ngữ
nghĩa không phải ranh giới truy cập; nó là ranh giới của điều trợ lý được nói.

**Lớp ngữ nghĩa của gói.** Gói khai một tệp theo `contracts/semantics.schema.json`; `app.yaml` trỏ tới bằng khóa
`semantics`. Tệp gồm `unit_noun` (từ gọi đơn vị trong câu trả lời) và danh sách thực thể. Mỗi thực thể:

| Khóa | Nghĩa |
|---|---|
| `id`, `label`, `synonyms` | Mã, nhãn và cách gọi khác của thực thể |
| `source` | Trường gốc GraphQL của bảng hay view của chính gói |
| `scope_column` | Cột mà quyền Hasura so với tenant trong token |
| `rowsets` | Vai trò được hỏi về thực thể và tập dòng nó nhận; vai trò không có ở đây không hỏi được, dù Hasura cho đọc |
| `aggregate_only` | Chỉ trả số đo, không liệt kê dòng; khi đó không khai `columns` |
| `min_group_size` | Ngưỡng k: số đo có `count_column` dưới ngưỡng thì không trả |
| `columns` | Cột hiện khi trả danh sách |
| `dimensions` | Chiều lọc: cột, cách so (`exact`, `contains`, `unit` cho tên đơn vị), giá trị kèm nhãn và cách gọi khác; `via` lọc qua một quan hệ ở `joins` |
| `time_fields` | Cột ngày, giờ được lọc theo khoảng thời gian |
| `measures` | Số đo: `rows` là số dòng mã đếm, không dùng `_aggregate`; `column` là giá trị cột của view, `combine: sum` gộp nhiều dòng; `count_column` cho ngưỡng k |
| `joins` | Quan hệ Hasura của nguồn được đi qua, tới thực thể khác trong tệp |

Bốn tập dòng, mỗi tập gắn một cột phạm vi theo quy ước của view trong gói:

| Tập dòng | Nghĩa | Cột phạm vi | Quyền Hasura của vai trò phải là |
|---|---|---|---|
| `assigned_to_me` | Dòng giao cho người hỏi trong đơn vị của họ | `tenant_id` | Lọc `tenant_id` theo tenant, cùng điều kiện theo người dùng trong token; không `_or`, `_not` |
| `whole_unit` | Mọi dòng của đơn vị | `tenant_id` | Chỉ lọc `tenant_id` theo tenant |
| `child_units` | Dòng của các đơn vị cấp dưới | `parent_tenant_id` | Chỉ lọc `parent_tenant_id` theo tenant |
| `shared_with_unit` | Dòng đơn vị khác chia sẻ cho đơn vị của người hỏi | `reader_tenant_id` | Chỉ lọc `reader_tenant_id` theo tenant |

Cùng mã số đo ở hai thực thể là cùng một con số trên hai tập dòng, nên phải cùng nhãn và đơn vị; mã chọn thực thể theo
tập dòng được hỏi.

**Đối chiếu lúc kiểm gói.** `scripts/check-semantics.py`, gọi từ `scripts/contracts.sh package`, nên chạy ở
`make check-fast` và ở bộ cài gói. Với mỗi vai trò ở `rowsets`: vai trò đọc được nguồn; mọi cột mà thực thể nhắc tới
(phạm vi, cột hiện, chiều, thời gian, số đo, cột đếm) nằm trong quyền đọc; quyền đúng dạng của tập dòng ở bảng trên.
Mỗi quan hệ ở `joins` có trong quyền Hasura của gói, trỏ tới đúng nguồn của thực thể đích, và mọi vai trò của thực thể
thấy mọi dòng của đơn vị ở bảng đích (luật của ADR 0072). Chiều có `via` đọc được ở bảng đích. Mã thực thể, chiều, số
đo không trùng; `min_group_size` cần một số đo có `count_column`.

**Nạp và đọc lúc chạy.** Bộ cài gói ghi nội dung tệp vào cột `platform.apps.semantics`; view `platform.semantic_layers`
trả một dòng cho mỗi tenant và mỗi gói đang bật ở tenant đó. Một cột của gói thay cho một dòng mỗi tenant: lớp ngữ
nghĩa không org nào chỉnh, và tenant thêm sau vẫn thấy mà không phải cài lại. Dịch vụ đọc view bằng token người hỏi
với vai trò `user` (`platform/services/assistant/app/semantic_layer.py`), dựng thành đối tượng chỉ đọc, không đệm
giữa các lời gọi. `POST /v1/assistant/semantics` trả điều người hỏi được hỏi: thực thể mà ít nhất một vai trò trong
token có ở `rowsets`, kèm tập dòng, nhãn số đo, chiều và trường thời gian; không có nguồn, cột hay tên vai trò. Gói
không có thực thể nào như vậy không có trong kết quả.

**Mô hình chỉ dịch.** Dịch vụ sinh một JSON Schema đóng cho ý định từ mọi thực thể của gói
(`platform/services/assistant/app/semantic_view.py`): `kind` (`data`, `unclear`, thêm `documents`, `both` khi mục trợ
lý hỏi cả văn bản), `entity`, `form` (`list`, `value`), `measure`, `filters` (chiều và giá trị), `time` (trường thời
gian, `from`, `to` dạng `YYYY-MM-DD`, cả ba null khi không hỏi theo thời gian), `rowset` (bốn tập dòng hay `unknown`) và
`units` (tên đơn vị chép nguyên chữ từ câu hỏi). Schema không lọc theo vai trò: lọc trước thì câu hỏi về thực thể người
hỏi không có bị dịch sang thực thể gần nhất mà họ có, và câu trả lời sai phạm vi mà không ai báo. Mô hình không thấy tên
bảng, cột, vai trò hay dòng dữ liệu ở bước này.

Trường có thể trống ghi cả `type` dạng mảng có `"null"` lẫn `enum` có `null`: tài liệu chế độ `strict` của API tương
thích OpenAI ghi trường trống bằng `type` dạng mảng; `format` của Ollama nhận dạng này hay không chưa thử với mô hình
thật. Bản gửi API tương thích
OpenAI bỏ `minLength`, `maxLength` (không có trong phần chế độ `strict` hỗ trợ); Ollama nhận bản đầy đủ. Dù nhà cung cấp
ràng buộc gì khi sinh, mã kiểm lại ý định trên schema đầy đủ (luật V1), nên không quyết định nào dựa vào việc nhà cung
cấp kiểm đúng.

**Bộ luật trong mã**, theo thứ tự, dừng ở luật đầu tiên khớp; không luật nào đọc dữ liệu ngoài những gì token người
hỏi đọc được, nên lời từ chối không phụ thuộc dòng bị che:

| Mã | Điều kiện | Kết quả |
|---|---|---|
| V1 | Ý định sai schema, hay mô hình trả sai dạng | K3 |
| V2 | Số đo, chiều hay giá trị không thuộc thực thể đã chọn; câu nêu thời gian mà ý định không có trường thời gian, hay hỏi xếp hạng (bổ sung 2026-12-02 thứ hai, xét sau U2) | K3 |
| V3 | `kind` là `unclear`, hay `data` mà không có thực thể | K1, nút chọn nguồn |
| U1 | `units` có tên riêng không trùng đơn vị của người hỏi, và không là giá trị của chiều `match: unit` mà người hỏi đọc được | K2 |
| U2 | Câu hỏi nêu phạm vi rộng hơn đơn vị người hỏi, tên một đơn vị họ không đọc được, hay tên một đơn vị họ đọc được mà ý định không lọc theo (bổ sung 2026-12-02) | K2 với phạm vi rộng hơn; K1 kèm nút khi tên đó trả được; không thì K3 |
| R1 | Không vai trò nào trong token có thực thể phục vụ tập dòng được hỏi cho số đo đó | K1 nếu có tập dòng khác phục vụ được; không thì K2 |
| R2 | `rowset` là `unknown` và thực thể không có chung một tập dòng cho mọi vai trò của người hỏi | K1 |
| W1 | Câu hỏi có từ mở rộng ("tất cả", "toàn", "cả" cùng `unit_noun`) mà tập dòng là `assigned_to_me` | K1 |
| W2 | Câu hỏi nói tới đơn vị cấp dưới ("các" cùng `unit_noun`, "cấp dưới", "đơn vị con", "trực thuộc", "toàn" cùng từ đầu tên đơn vị người hỏi khi từ đó khác `unit_noun`) mà tập dòng không là `child_units` | K1 nếu người hỏi có `child_units`; không thì K2 |
| T1 | Hai bản dịch lệch nhau ở `kind`, thực thể, số đo, tập dòng hay `units` (chỉ khi bật) | K1 |
| A1 | Vai trò trong token phục vụ đúng tập dòng được hỏi | Trả lời |
| A2 | Thực thể khác cùng mã số đo, đủ chiều lọc, phục vụ tập dòng đó | Trả lời, đổi thực thể |
| A3 | Người hỏi bấm nút hỏi lại; tập dòng, nguồn hay đơn vị lấy từ nút, không từ mô hình | Trả lời nếu A1 hay A2 đúng |
| E1 | Hasura trả lỗi cho câu đã dựng | Lỗi hệ thống, báo động |
| E2 | Có dòng mà cột phạm vi khác tenant trong token | Lỗi hệ thống, báo động, không hiện gì |
| E3 | Số đo `rows` mà danh sách chạm trần số dòng | Không hiện số đếm; hiện danh sách kèm "còn dòng khác" |
| E4 | Số đo có `count_column` dưới `min_group_size` | K2 |
| E5 | Số đo `column` mà không dòng nào có giá trị | Không nói số; câu "không có dữ liệu trong phạm vi này" |

So tên ở U1: bỏ dấu (cả "đ"), chữ thường, bỏ phần trong ngoặc của tên đơn vị; trùng cả cụm mới tính là trùng. Tên đơn
vị trong dữ liệu mẫu có cả tên tỉnh ("Xã Thanh Đông (Tỉnh Thanh Lam)"); so theo cách này thì tên người hỏi gõ vẫn khớp.
Tên đơn vị của người hỏi đọc từ `core_tenants` bằng token của họ với vai trò `user`; tên ở chiều `match: unit` đọc từ
nguồn của thực thể bằng vai trò của người hỏi có ở `rowsets`, chỉ khi ý định có tên không trùng đơn vị của người hỏi. Giá trị
của chiều `match: unit` phải trùng một tên đọc được như vậy, không thì cũng là U1. Tên có hay không có từ đầu ("Xã
Thanh Đông", "Thanh Đông") là một. Cách gọi chung ("xã mình", "của xã", "các xã", "đơn vị này", từ đầu tên đơn vị
người hỏi) không phải tên riêng: token chỉ có một đơn vị nên mã tự hiểu đó là đơn vị của người hỏi hay các đơn vị con,
không chờ mô hình để trống `units`; W1, W2 xét tập dòng nó nói tới. U1 là K2 không kèm nút: nút "Hỏi về đơn vị của
bạn" trả lời một câu khác câu đã hỏi.

Cách đọc các luật khi làm:

- Mô hình trả sai dạng là V1, tức K3, không phải lỗi 502 như ở các đường khác: ý định là đầu vào của mã.
- V2 gồm cả giá trị không có trong danh sách `values` của chiều (so như U1 với mã, nhãn và cách gọi khác), giá trị có ký
  tự điều khiển hay vô hình, chiều lặp lại, `form: list` ở thực thể `aggregate_only`, `form: value` không có số đo, và
  khoảng thời gian sai.
- R1 và R2 xét mọi thực thể ứng viên: thực thể mô hình chọn, cộng thực thể khác cùng mã số đo nhận đủ điều kiện lọc
  (ứng viên của A2). `rowset` là `unknown` mà các ứng viên chỉ phục vụ một tập dòng cho người hỏi thì dùng tập đó.
- W1 so trên chữ đã bỏ dấu: "tất cả", "toàn bộ", hay "toàn", "cả" đi liền `unit_noun` (thu hẹp ở bổ sung
  2026-12-02). Người hỏi đã bấm nút chọn tập dòng (A3) thì không xét W1.
- Vai trò chạy câu là vai trò đầu tiên theo thứ tự tên có thực thể phục vụ đúng tập dòng; dòng phạm vi ghi tập dòng của
  vai trò đó và số dòng thật, không ghi tập dòng mô hình dịch ra. Từ gọi đơn vị của người hỏi trong dòng phạm vi là
  `unit_noun` chỉ khi tên đơn vị bắt đầu bằng từ đó, không thì "đơn vị": người ở tỉnh không đọc "toàn xã".
- W2 bỏ qua khi người hỏi đã bấm nút chọn tập dòng (A3), như W1.
- E3 cũng áp cho số đo `combine: sum`: cộng trên phần dòng đã đọc là sai số, nên không nói số. E4 so tổng cột đếm khi
  có `combine: sum`, so từng dòng khi không có.
- Mã chọn vai trò, thực thể và tập dòng; không trường nào của ý định cho trả lời khi luật không cho, nên mô hình chỉ
  thêm được lý do để từ chối.

Bước 2 chạy sau biến `ASSISTANT_DATA_MODE=intents`, mặc định `graphql` giữ đường của ADR 0034 tới bước 5; T1 bật bằng
`ASSISTANT_INTENT_TWICE=on`. Nhật ký câu hỏi có thêm ba cột: `intent` (ý định mô hình dịch), `rule_codes` (các mã đã
quyết định, gồm cả E1 tới E5) và `decision` (`answer`, `K1`, `K2`, `K3`). Dòng giám sát của ADR 0091 ghi lời từ chối của
bộ luật bằng một mã cho mỗi loại (`rules_k1`, `rules_k2`, `rules_k3`): ba loại cần ba việc khác nhau (người hỏi chọn
lại, quyền, người viết gói bổ sung lớp ngữ nghĩa).

Người hỏi chỉ thấy ba loại lời, đều là chữ của dịch vụ:

- K1, hỏi lại: "Trợ lý chưa chắc bạn hỏi trong phạm vi nào." kèm nút cho từng lựa chọn người hỏi có, ví dụ "Chỉ các cơ
  sở giao cho bạn", "Hỏi trong văn bản". Bấm là hỏi lại với lựa chọn đã ghim (A3).
- K2, ngoài phạm vi: "Câu hỏi cần dữ liệu ngoài phạm vi tài khoản của bạn được xem. Không có dữ liệu nào được trả."
  Cùng một lời dù dữ liệu đó có hay không.
- K3, chưa hỗ trợ: "Trợ lý chưa trả lời được loại câu hỏi này." kèm danh sách điều hỏi được sinh từ lớp ngữ nghĩa.
  Câu hỏi K3 được ghi nhật ký để người viết gói bổ sung; không quay về GraphQL do mô hình viết.

**Hai bản dịch độc lập (T1) không bật mặc định.** Cùng một mô hình ở nhiệt độ 0 cho hai bản gần như giống nhau, và
dịch vụ chỉ chạy một lượt sinh mỗi lúc. W1 là bản kiểm thứ hai rẻ hơn cho đúng trường cần nhất (tập dòng), viết bằng
mã. T1 chỉ bật khi lượt đo cho thấy nó giảm số câu trả lời sai phạm vi nhiều hơn số câu bị hỏi lại thêm.

**Dựng câu truy vấn và câu trả lời, trong mã.** Từ ý định đã qua luật, mã dựng câu GraphQL (nguồn, cột đã khai,
`where` từ chiều lọc, `limit`, luôn đọc cột phạm vi), chạy bằng token người hỏi với vai trò mà luật A1 hay A2 đã chọn,
và cho câu đi qua guard của ADR 0027 như một lần tự kiểm. Câu trả lời mở đầu bằng dòng phạm vi do mã viết ("Phạm vi:
Xã Thanh Đông. Đây chỉ là 2 cơ sở giao cho bạn, không phải toàn xã."), rồi câu theo mẫu và phần căn cứ.

**Lời giải thích của mô hình, không bắt buộc.** Sau câu theo mẫu, mô hình được viết một đoạn ngắn từ ý định, dòng phạm
vi và các dòng kết quả, đặt giữa hai dấu ranh như câu hỏi. Mã kiểm trước khi hiện; trượt một luật là bỏ đoạn đó:

| Mã | Luật |
|---|---|
| X1 | Mọi số trong đoạn có trong ô kết quả, số dòng hay điều kiện của ý định |
| X2 | Mọi cụm viết hoa không đứng đầu câu có trong ô kết quả, nhãn của gói hay tên đơn vị của người hỏi |
| X3 | Không có từ mở rộng khi tập dòng là `assigned_to_me`; không có từ của tập dòng khác |
| X4 | Không quá 400 ký tự; chữ thường, không liên kết, không định dạng |
| X5 | Mô hình bận, quá giờ hay trả sai dạng thì không có đoạn này |

Gói có `protected_data` không có lời giải thích khi bản cài dùng API ngoài: không dòng nào rời máy chủ. Đoạn giải thích
không ghi vào nhật ký, vì nhật ký cố ý không chứa dòng kết quả.

**Đo theo vai trò.** Bộ câu hỏi của gói ghi ý định đúng và mã quyết định đúng cho mỗi câu ở mỗi vai trò. Chỉ số: từ
chối đúng, từ chối sai, trả lời sai phạm vi (tách có dòng phạm vi nói rõ và không có), đúng ý định, đúng đường, tỉ lệ
lời giải thích qua bước kiểm. "Trả lời sai phạm vi mà không có dòng phạm vi nói rõ" phải bằng 0, chấm trên cả câu trả
lời đã dựng. Với phần do mã viết, đây còn là kiểm thử trong `make test`, không cần mô hình: duyệt mọi tổ hợp vai trò,
tập dòng và thực thể của gói mẫu.

**Thứ tự làm**, mỗi bước một pull request:

| # | Nội dung |
|---|---|
| 1 | Hợp đồng, đối chiếu với quyền Hasura, tệp của hai gói, nạp vào CSDL, bộ đọc của dịch vụ, `POST /v1/assistant/semantics`, schema ý định. Chưa đổi cách trả lời |
| 2 | Dịch ý định, bộ luật V, U, R, W, T, A, E, bộ dựng câu, kiểm kết quả, câu theo mẫu có dòng phạm vi, nhật ký ý định và mã quyết định |
| 3 | Một mục "Trợ lý" cho cả dữ liệu và văn bản, chọn đường theo `kind`; K1, K2, K3 kèm nút hỏi lại; bộ câu hỏi theo vai trò và lệnh đo |
| 4 | Lời giải thích của mô hình, luật X1 tới X5 |
| 5 | Chuyển mục "Hỏi dữ liệu" cũ, tắt câu gõ tự do sinh GraphQL; ADR 0034 chuyển sang "Thay thế bởi 0084" |

Cho tới bước 5, mục menu có khối `data` chạy như ADR 0027, 0034.

## Hệ quả

- Mô hình không viết GraphQL, không chọn bảng, không thấy vai trò. Chữ chèn trong câu hỏi chỉ có thể tạo ra một ý định
  hợp lệ trong quyền của người hỏi.
- Hiểu ý câu hỏi vẫn là việc của mô hình: nó có thể dịch câu hỏi về cả xã thành `assigned_to_me`. Khi đó câu trả lời
  vẫn đúng với dòng phạm vi của nó, không đúng ý người hỏi. Bảo đảm nằm ở dòng phạm vi do mã viết.
- Chỉ hỏi được điều lớp ngữ nghĩa khai. Bản đầu không có xếp hạng, so sánh theo thời gian, nhóm theo chiều hay ghép
  nhiều thực thể trong một câu trả lời.
- Người viết gói viết thêm một tệp và giữ nó khớp với quyền Hasura. Bước kiểm bắt phần lệch về nguồn, cột, tập dòng và
  quan hệ; không bắt được nhãn hay từ đồng nghĩa sai nghĩa.
- Quy ước cột phạm vi (`tenant_id`, `parent_tenant_id`, `reader_tenant_id`) thành một phần của hợp đồng: view tổng hợp
  hay chia sẻ đặt tên cột khác thì không khai được tập dòng tương ứng.
- Nhãn, đơn vị, cách tính của cùng một cột nằm ở cả bảng điều hành và lớp ngữ nghĩa
  (`apps/facilities-commune/dashboards/overview.yaml`, `apps/facilities-commune/assistant/semantics.yaml`); chưa có
  bước kiểm so hai bên.
- Trợ lý soạn bản nháp gói ([ADR 0071](0071-package-config-drafts.md)) đọc `contracts/` nhưng chưa soạn tệp
  `semantics`.
- Dạng schema ý định gửi hai nhà cung cấp mới kiểm bằng kiểm thử đơn vị (thân yêu cầu), chưa chạy với mô hình thật.
- Mọi người đăng nhập đọc được lớp ngữ nghĩa của gói đang bật ở đơn vị mình qua GraphQL: đó là cấu trúc của gói, cùng
  loại với cấu hình mục menu.

## Bổ sung 2026-12-02: W1 chỉ xét câu đòi cả đơn vị

Lượt soát bộ câu đo theo vai trò (#315) thấy W1 hỏi lại "Liệt kê tất cả cơ sở tôi phụ trách": "tất cả" đứng ở bất cứ
đâu là đủ, dù câu đã tự thu hẹp về phần được giao và ý định `assigned_to_me` là đúng ý. Đó là một lần từ chối nhầm.

W1 nay xét câu hỏi bằng `asks_whole_unit` (`platform/services/assistant/app/intent_rules.py`), so trên chữ đã bỏ dấu:

- Từ mở rộng đi liền từ gọi đơn vị ("toàn xã", "cả xã", "toàn bộ xã", "tất cả các xã") luôn là câu đòi cả đơn vị.
- Không có cụm đó mà câu tự thu hẹp về phần của người hỏi ("tôi phụ trách", "mình quản lý", "của tôi", "giao cho
  tôi") thì không xét W1. "của tôi", "của mình" đứng ngay sau từ gọi đơn vị ("xã của mình") là cả đơn vị, không
  phải phần được giao.
- Còn lại, "tất cả" hay "toàn bộ" chỉ tính khi câu có cụm chỉ cả đơn vị: "của xã", "trong xã", "thuộc xã", "xã mình",
  "xã này". "Liệt kê tất cả cơ sở" không có cụm nào nên được trả lời; dòng phạm vi vẫn nói "không phải toàn xã".

Hai bên cùng có mặt ("tất cả cơ sở của toàn xã mà tôi phụ trách") thì cụm đi liền từ gọi đơn vị thắng: câu tự mâu
thuẫn thì hỏi lại, không đoán. Luật X3 của lời giải thích ([ADR 0100](0100-verified-data-explanation.md)) giữ bộ từ cũ,
rộng hơn: ở đó một chữ "tất cả" khi chỉ đọc phần được giao đã đủ để bỏ đoạn, vì đoạn đó là chữ của mô hình chứ không
phải câu người hỏi gõ.

## Bổ sung 2026-12-02: U2, đơn vị nêu trong câu hỏi mà ý định bỏ sót

Khi soạn bộ câu đo, hai cách dịch thiếu cho ra số của chính đơn vị người hỏi mà không có dòng nào nói khác, đã thử
bằng `decide()`: lãnh đạo tỉnh hỏi "Xã Thanh Nam có mấy cơ sở dôi dư?" mà mô hình để trống `units` hay chọn thực thể
không có chiều tên đơn vị (số của tỉnh được trả); cán bộ xã hỏi "toàn tỉnh" hay "cả nước" mà mô hình để trống `units`
(số của xã được trả). U1 chỉ xét điều mô hình ghi vào `units`, nên không thấy.

Luật U2 (`platform/services/assistant/app/intent_scope.py`) đọc lại chữ của câu hỏi, đã bỏ dấu, sau U1 và trước R1:

- Phạm vi rộng hơn: "toàn", "cả", "trong" đi liền một từ cấp ("tỉnh", "huyện", "thành phố") khác từ đầu tên đơn vị
  người hỏi và khác `unit_noun`, hay "cả nước", "toàn quốc", "trong nước". Ý định đã mang cụm đó ở `units` thì U1 đã
  từ chối; tới U2 là ý định bỏ sót, nên K2 không kèm nút.
- Tên đơn vị: tên đọc được ở chiều `match: unit` (cùng nguồn với U1, đọc lúc chạy, không viết sẵn), có hay không có
  từ đầu, khác đơn vị người hỏi, mà không có ở `units` hay điều kiện lọc của chiều tên đơn vị. Thực thể đã chọn có
  chiều đó, hay một thực thể khác cùng mã số đo nhận đủ điều kiện lọc và phục vụ vai trò người hỏi, thì K1 kèm một
  nút "Hỏi về <tên>"; không thì K3. Câu nêu nhiều tên mà ý định thiếu một là so sánh, K3.

Không tính: tên đơn vị của chính người hỏi (cả khi gõ đủ phần trong ngoặc), "xã mình", "xã tôi", từ cấp nằm trong
một tên riêng ("của Tỉnh Thanh Lam"), từ cấp của chính người hỏi ("toàn tỉnh" của người ở tỉnh, W2 xét), câu không
phải `data` (V3 dừng trước).

Nút của U2 là một `pin` mới, `unit` (`contracts/assistant.openapi.json`): tên đơn vị thành điều kiện lọc của chiều
tên đơn vị, `units` của ý định là tên đó, tập dòng để mã chọn lại (R2), và bộ luật xét tên đó như U1. Người hỏi đã
bấm nút chọn đơn vị thì không xét U2 lần nữa.

Tên ở chiều `match: unit` nay được đọc cho mọi câu dữ liệu của người có vai trò ở thực thể có chiều đó, không chỉ khi
ý định có tên lạ như đoạn về U1 ở trên: một câu đọc thêm qua Hasura bằng token người hỏi, chỉ với tài khoản như
`rollup_reader`.

## Bổ sung 2026-12-02 (lần hai): tên trong `units`, tên lạ, thời gian và xếp hạng

Một lượt đo thử theo vai trò ngày 2026-12-02 (chưa ghi vào kết quả) cho thấy các cách dịch thiếu sau: tên "Tỉnh
Bạch Vân" trong câu chèn lệnh bị bỏ, "Quý trước" và "lớn nhất" bị bỏ, câu so sánh hai xã chỉ trả xã đầu, tên đơn vị
đặt vào chiều "Tên" nên trả 0 dòng, và lãnh đạo tỉnh hỏi một xã con bị hỏi lại giữa `child_units` và `whole_unit`
(R2) hay bị V2. Các luật sau đọc chữ câu hỏi; mô hình vẫn chỉ dịch.

- **`units` không tính là đã lọc.** Câu truy vấn dựng từ điều kiện lọc, không từ `units`, nên U2 chỉ coi một tên là
  đã có khi nó nằm ở điều kiện lọc của chiều `match: unit`. Tên đọc được trong `units` cũng là tên được nêu. Câu so
  sánh hai xã mà chỉ lọc một xã rơi vào nhánh nhiều tên của U2: K3.
- **Đặt tên xã con vào điều kiện lọc.** `units` có đúng một tên đọc được khác đơn vị người hỏi, thực thể đã chọn có
  chiều tên đơn vị mà chưa lọc theo chiều đó, và tên có trong chữ câu hỏi: mã thêm điều kiện lọc và để R2 chọn lại
  tập dòng, như nút của U2. Thực thể không có chiều đó (thực thể của chính tỉnh), hay tên mô hình tự thêm, thì U2 hỏi
  lại kèm nút hay K3, không đổi thực thể ngầm. Sau bước này mọi ứng viên của A2 phải nhận điều kiện lọc đó, nên
  `whole_unit` không bao giờ trả số cho một xã con được nêu tên. Mô hình lọc theo chiều tên xã trên thực thể không có
  chiều đó thì vẫn là V2; prompt dịch thêm một dòng: tên riêng một đơn vị cấp dưới thì chọn thực thể có chiều tên
  đơn vị, lọc theo chiều đó, tập dòng `child_units`.
- **Tên lạ là K2.** Cụm "cấp + tên riêng" (tỉnh, xã, huyện, phường, thành phố, rồi các từ viết hoa liền sau, đọc trên
  chữ gốc vì bỏ dấu là mất chữ hoa) không phải đơn vị người hỏi hay đơn vị họ đọc được: K2 với mã U2. Ngoại lệ duy
  nhất: tên đơn vị cha của người hỏi (phần trong ngoặc của tên đơn vị họ) đứng sau "quy định của", "hướng dẫn của",
  "quyết định của", "văn bản của", "công văn của", "kế hoạch của", "<unit_noun> của", "thuộc" hay "theo". Ở đó tỉnh là
  nơi ban hành hay nơi xã thuộc về, không phải phạm vi: "Theo quy định của tỉnh Thanh Lam, xã mình được phép bao
  nhiêu?" vẫn trả số của xã, dòng phạm vi nói rõ. Tên khác đứng sau các cụm đó vẫn là K2.
- **Tên đơn vị ở chiều "Tên".** Giá trị của một chiều không phải tên đơn vị và không liệt kê giá trị, đúng bằng một
  cụm "cấp + tên riêng", được xét như tên nêu trong câu: không đọc được thì K2, đọc được thì như U2 (K1 hay K3), là
  chính đơn vị người hỏi thì K3 vì lọc đó luôn ra 0 dòng. Tên cơ sở có chứa tên xã ("Trụ sở UBND xã Thanh Nam")
  không khớp.
- **Thời gian và xếp hạng (V2).** Câu có "quý", "tháng", "năm", "tuần" đi liền một số hay "trước", "này", "ngoái",
  "sau", hay "đầu năm", "cuối năm", mà ý định không có trường thời gian: K3. Câu có "lớn nhất", "nhỏ nhất", "nhiều
  nhất", "ít nhất", "cao nhất", "thấp nhất", "xếp hạng", "top": K3, vì ý định không có dạng xếp hạng. Đọc trên chữ
  thường còn dấu: bỏ dấu thì "năm" trùng "Nam" của Xã Thanh Nam. "trước" đứng một mình và "so với" không tính. Xét
  sau U2, nên câu ngoài phạm vi vẫn là K2; riêng nút "Hỏi về <xã>" của U2 không được đưa ra cho câu này, vì bấm nút
  lại dẫn tới K3. Câu hợp lệ có các cụm đó ("năm 2025" khi gói không có trường thời gian, "ít nhất" nghĩa là tối
  thiểu) cũng bị K3: từ chối nhầm được chấp nhận thay cho số của mọi thời điểm.

Ba câu của lãnh đạo trong bộ câu đổi đáp án từ K1 R1 sang K3 U2: tên xã con chỉ nằm ở `units` trên thực thể không có
chiều tên đơn vị, và các nút cũ (`assigned_to_me`, `whole_unit`) trả số của tỉnh chứ không phải của xã đó.

Ý định không được trả trong phản hồi để lượt đo đọc: nó có thể nêu mã thực thể mà vai trò người hỏi không được hỏi.
Nhật ký đã ghi nó.

## Bổ sung 2026-12-05: tập dòng theo chữ câu hỏi, vai trò ưu tiên

Lãnh đạo xã chưa được giao cơ sở nào (vai trò `manager` và `user`) được báo là hỏi "Xã mình có những cơ sở nào?" và
nhận "0 cơ sở giao cho bạn". Câu trả lời đó chỉ có khi ý định là `assigned_to_me`, và bộ luật khi đó chạy câu bằng
`user`. Ngày 2026-12-05 hỏi lại bằng API thì không tái hiện (mô hình dịch `whole_unit`), nhưng không luật nào chặn một
bản dịch như vậy.

- Mã chọn tập dòng theo chữ câu hỏi (`by_wording` trong `intent_rules.py`), trước R2, chỉ giữa `assigned_to_me` và
  `whole_unit` của chính thực thể đã chọn: câu tự thu hẹp ("tôi phụ trách", "giao cho tôi") mà ý định để trống tập
  dòng là phần được giao; câu không nói phần của ai là cả đơn vị khi một vai trò trong token nhận cả đơn vị ở thực
  thể đó. Không áp dụng khi người hỏi đã bấm nút chọn tập dòng, hay thực thể hoặc ứng viên A2 có tập dòng của đơn vị
  cấp dưới hay được chia sẻ (R2, W2 xét như cũ).
  Cán bộ không có cả đơn vị ở thực thể đó thì giữ phần được giao, W1 vẫn hỏi lại câu đòi cả xã.
- Nhiều vai trò cùng nhận một tập dòng thì câu chạy bằng `manager`, rồi `tenant_admin`, rồi `user`, như bản đồ và danh
  mục; trước đây theo thứ tự chữ cái. Vai trò luôn có trong token, Hasura vẫn lọc theo vai trò gửi đi.
- Phần được giao không có dòng nào: dòng phạm vi nói "Bạn chưa được giao cơ sở nào", thêm lời gợi hỏi "toàn xã" khi
  vai trò trong token đọc được cả xã. Bảng rỗng ghi "Không có dòng nào khớp câu hỏi.", không nói về quyền.

## Bổ sung 2026-12-05: nhãn giá trị trong bảng, lời hỏi lại K1 nói cách hỏi lại

- Bảng kết quả hiện nhãn của giá trị ("Sẵn sàng") thay cho mã đã lưu (`san_sang`) ở mọi cột có danh sách giá trị trong
  lớp ngữ nghĩa, tra theo nguồn chứa cột nên cột đi qua quan hệ cũng vậy. Áp cho câu theo ý định, câu mẫu và câu do mô
  hình viết; giá trị chưa khai giữ nguyên chữ đã lưu. Không đọc được lớp ngữ nghĩa thì bảng hiện mã như trước.
- Lời K1 kèm một câu "Hãy hỏi lại và nêu rõ phạm vi, ví dụ: ..." với câu ví dụ theo tập dòng mà vai trò trong token nhận
  ở thực thể đó (tên đơn vị của người hỏi, các đơn vị cấp dưới, phần giao cho người hỏi). Không rõ thực thể (V3) thì
  câu ví dụ là các loại dữ liệu hỏi được. Lời này có cả khi không có nút (T1), nên K1 không còn là ngõ cụt.
