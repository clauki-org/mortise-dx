<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0100. Lời giải thích của mô hình cho câu trả lời dữ liệu, kiểm trong mã trước khi hiện

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01
- Sửa đổi: [ADR 0084](0084-data-assistant-intents.md) (bảng X)

## Bối cảnh

Trợ lý hỏi dữ liệu theo ý định ([ADR 0084](0084-data-assistant-intents.md)) trả câu theo mẫu do mã viết, dòng phạm vi
đứng đầu. Câu đúng nhưng cứng: người hỏi không được nói vì sao phạm vi là như vậy hay con số nghĩa là gì. Bước 4 của
ADR 0084 cho mô hình viết thêm một đoạn ngắn, mã kiểm trước khi hiện, theo một bảng X1 tới X5. Khi làm, bảng đó được
chỉnh lại để mỗi mã chỉ một loại lỗi và mọi điều kiện của bảng cũ vẫn có mã.

Ràng buộc có sẵn:

- Mô hình không được thấy dòng nào hơn những gì câu trả lời đã hiện. Dòng Hasura trả có cột phạm vi và cột đếm mà câu
  trả lời không hiện (`platform/services/assistant/app/intent_query.py`).
- Bước kiểm câu trích của hỏi văn bản ([ADR 0021](0021-document-assistant.md), `app/verify.py`) đã đòi mọi số trong câu
  trả lời có trong câu được trích. Cùng tinh thần áp được cho đoạn giải thích.
- Gói khai `protected_data` ([ADR 0079](0079-login-policy-page.md)) không được gửi dòng ra API mô hình ngoài; vai trò
  `user` chưa đọc được cờ này.
- Nhật ký câu hỏi cố ý không chứa dòng kết quả.

## Quyết định

**Khi nào xin.** Chỉ ở `ASSISTANT_DATA_MODE=intents`, khi `ASSISTANT_EXPLAIN` là `on` (mặc định, khai ở
`compose.yaml`), và chỉ với câu trả lời có dữ liệu. Không xin khi câu trả lời không nói số (E3, E5), khi bị từ chối, và
khi gói khai `protected_data` mà nhà cung cấp mô hình không phải `ollama`. Cờ `protected_data` đọc cùng lớp ngữ nghĩa:
view `platform.semantic_layers` thêm cột đó, vai trò `user` đọc được. Dòng thiếu cờ được coi là gói cần bảo vệ.

**Mô hình thấy gì.** `app/explain.py` dựng prompt từ chính câu trả lời đã dựng: câu hỏi, câu theo mẫu, điều kiện lọc và
tối đa 20 dòng của mỗi bảng đã hiện, theo nhãn cột. Câu hỏi nằm giữa hai dòng ranh như ADR 0034; dòng dữ liệu nằm giữa
hai dòng ranh khác, chữ trong ô bỏ các dòng ranh. Lời gọi dùng chung lượt sinh (`one_turn`) và phần còn lại của hạn
chung với lượt dịch ý định; còn dưới 2 giây thì không gọi.

**Năm luật**, trong `app/explain_check.py`, hàm thuần. Căn cứ là đúng những gì đã gửi cho mô hình, cộng nhãn của lớp ngữ
nghĩa và tên đơn vị của người hỏi. Xét theo thứ tự X1, X3, X2, X4, X5 (X3 trước X2 để tên đơn vị lạ ghi đúng mã):

| Mã | Luật |
|---|---|
| X1 | Mọi số viết bằng chữ số có trong căn cứ, so theo cách đọc số của `verify.py` (chấm ngăn nghìn, phẩy thập phân) |
| X2 | Mọi cụm viết hoa có trong căn cứ. Cụm đứng đầu câu: một từ thì bỏ qua; nhiều từ thì cả cụm hay cụm bỏ từ đầu phải có |
| X3 | Tên riêng đứng sau từ gọi đơn vị (`unit_noun` của gói, "đơn vị", từ đầu tên đơn vị người hỏi) là đơn vị người hỏi hay một tên trong ô đã hiện, so như luật U1; không có từ của tập dòng khác: từ mở rộng của W1 khi tập dòng là `assigned_to_me` (trừ cụm phủ định "không phải toàn ..." của dòng phạm vi), từ đơn vị cấp dưới của W2 khi không phải `child_units`, "chia sẻ" khi không phải `shared_with_unit`, "giao cho" khi không phải `assigned_to_me` |
| X4 | Không nói điều cần dòng không trả về: số viết bằng chữ (một tới mười, trừ "năm") phải có trong căn cứ; không xếp hạng, trung bình, so sánh hay xu hướng ("nhiều nhất", "trung bình", "tăng", "so với"...) |
| X5 | Một đoạn, không quá 400 ký tự, không trống; không ký tự điều khiển hay vô hình, không liên kết, không ký tự định dạng; không bảo người đọc làm gì ("hãy", "bấm", "truy cập", "mật khẩu"...) |
| X0 | Không có đoạn để kiểm: mô hình bận, chưa chạy, quá giờ, hết token, trả sai dạng, hay không đủ thời gian để gọi |

So với bảng của ADR 0084: X1 giữ nguyên; X2 giữ nguyên; X3 của ADR 0084 (từ của tập dòng) thành nửa sau của X3 mới, nửa
đầu là đơn vị ngoài phạm vi; X4 mới là nhận định không có căn cứ; X4 cũ (độ dài, định dạng) thành X5; X5 cũ (mô hình
lỗi) thành X0.

**Kết quả.** Qua cả năm luật thì phản hồi có `explanation` (`text`, `numbers`, `names` mà đoạn nhắc tới) và mã quyết
định thêm `X`. Trượt thì `explanation` là null, câu theo mẫu giữ nguyên, mã quyết định thêm mã đã chặn (X0 tới X5); log
của dịch vụ ghi mã, không ghi chữ của đoạn. Mã đi vào cột `rule_codes` của nhật ký, nên tỉ lệ qua kiểm đếm được: số dòng
có `X` trên số dòng có mã bắt đầu bằng `X`. Chữ của đoạn không vào nhật ký. Giao diện hiện đoạn dưới câu theo mẫu, ghi rõ
là chữ của mô hình (`platform/web/src/AssistantExplanation.tsx`).

## Hệ quả

- Mỗi câu trả lời có dữ liệu ở chế độ `intents` gọi mô hình thêm một lần; trên CPU, thời gian trả lời tăng theo. Tắt
  bằng `ASSISTANT_EXPLAIN=off`.
- Luật thiên về bỏ: đoạn diễn đạt lại dòng phạm vi bằng từ mở rộng, hay viết "một số" khi căn cứ không có số 1, bị
  bỏ. Bỏ nhầm chỉ mất đoạn giải thích, câu theo mẫu vẫn đủ.
- Chỗ luật chưa bắt: tên riêng viết thường ("xã thanh tây") không bị X2, X3 bắt; số viết bằng chữ "năm" và số ghép
  ("hai mươi", "một trăm") không bị X4 bắt; một từ viết hoa đứng đầu câu không bị X2 xét. Lời dặn trong prompt là lớp
  duy nhất cho các trường hợp đó.
- Danh sách từ của X4, X5 là danh sách đóng trong mã; câu khẳng định không dùng các từ đó (ví dụ một nhận định về
  nguyên nhân) không bị bắt.
- Tỉ lệ qua kiểm chưa đo: lệnh đo theo vai trò (#315) chưa có. Khi có, lệnh đếm từ `decision.codes` của phản hồi.
- Với API mô hình ngoài, các dòng đã hiện của gói không khai `protected_data` rời máy chủ theo mặc định; gói cài trước
  khi có cột `protected_data` đọc là không khai cho tới khi cài lại. Org không muốn điều đó đặt `ASSISTANT_EXPLAIN=off`.
- Cờ `protected_data` của mọi gói đang bật đọc được bởi mọi người đăng nhập, cùng loại với lớp ngữ nghĩa.
