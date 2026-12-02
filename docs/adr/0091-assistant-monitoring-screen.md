<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0091. Màn hình giám sát trợ lý: bảng lượt chạy không có nội dung

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01

## Bối cảnh

Trợ lý có ba việc: hỏi văn bản ([ADR 0021](0021-document-assistant.md)), hỏi dữ liệu
([ADR 0027](0027-data-assistant-guarded-graphql.md), [ADR 0034](0034-model-written-guarded-graphql.md)) và soạn bản
nháp cấu hình gói ([ADR 0071](0071-package-config-drafts.md)). Mỗi lượt đã có một dòng nhật ký
(`platform.assistant_questions`, `platform.assistant_package_drafts`), nhưng quản trị đơn vị chỉ đọc được qua GraphQL,
không có trang nào cho biết trợ lý trả lời bao nhiêu, từ chối bao nhiêu, vì sao, chạy mô hình nào, mất bao lâu.

Ràng buộc:

- Nhật ký câu hỏi giữ nguyên câu hỏi, câu trả lời và câu truy vấn. Một màn hình thống kê không cần chúng; đưa chúng lên
  một trang mở cho mọi quản trị đơn vị là mở thêm một chỗ đọc được câu hỏi của từng người.
- `reason` của nhật ký là chữ tự do: lỗi của bước kiểm có thể chép một phần câu trả lời, lý do của guard nêu bảng và
  cột. Đếm theo `reason` vừa không gộp được, vừa mang nội dung.
- Hasura không có GROUP BY; lõi không có múi giờ cấu hình nên một view gộp theo ngày phải chọn cứng một múi giờ.
- Hai bảng nhật ký có cột khác nhau và đổi theo từng loại trợ lý; màn hình đọc thẳng chúng thì đổi theo mỗi lần đó.

Các lựa chọn:

| Lựa chọn | Đánh giá |
|---|---|
| Đọc thẳng hai bảng nhật ký | Có sẵn dữ liệu, nhưng trang phải đọc bảng có câu hỏi, lý do là chữ tự do, hai bảng khác cột |
| View trên hai bảng nhật ký | Giấu được cột, nhưng mã lý do vẫn phải suy từ chữ, và view đổi theo cột của nhật ký |
| Bảng riêng, ghi từ một hàm bọc quanh route | Chỉ có cột cần đếm, mã lý do là danh sách đóng; không sửa route hay bảng nhật ký |

## Quyết định

- **Bảng `platform.assistant_runs`:** mỗi lượt trợ lý đã xử lý một dòng: tenant, `sub` của người hỏi, loại
  (`documents`, `data`, `drafts`), kết quả (`answered`, `refused`, `error`), mã lý do, mô hình và nhà cung cấp theo cấu
  hình (trống với câu mẫu của hỏi dữ liệu, vốn không qua mô hình), thời gian xử lý (ms), lúc chạy.
- **Không lưu nội dung:** không có câu hỏi, câu trả lời, câu truy vấn, câu trích, tên văn bản hay mục menu, số dòng hay
  dòng dữ liệu đã đọc. Lý do: bảng chỉ để đếm, và mỗi chỗ chứa câu hỏi là thêm một chỗ phải bảo vệ khi sao lưu, xuất
  kho lạnh hay mở quyền. Ai cần xem câu hỏi thì đọc nhật ký câu hỏi, nơi quyền đã có từ ADR 0021. Ví dụ trong issue (lọc
  câu bị từ chối để xem câu hỏi) vì thế chỉ làm được phần lọc; trang không hiện câu hỏi.
- **Mã lý do là danh sách đóng**, CHECK của bảng chặn giá trị khác, suy từ cấu trúc của kết quả chứ không từ chữ:
  - hỏi văn bản: `no_evidence` (không gọi mô hình), `model_declined`, `unverified`;
  - hỏi dữ liệu: `model_declined`, `guard`, `hasura` theo `refused_by`, hay theo lý do chung của Hasura với câu mẫu;
    `rules_k1`, `rules_k2`, `rules_k3` theo loại lời từ chối của bộ luật hỏi dữ liệu theo ý định
    ([ADR 0084](0084-data-assistant-intents.md));
  - bản nháp: `partial` là `answered` kèm `partial_draft`, `invalid` là `refused` kèm `invalid_draft`, `refused` là
    `model_declined`;
  - lỗi phía máy chủ theo mã HTTP: `unexpected` (500), `upstream_error` (502), `unavailable` (503), `timeout` (504).
- **Ghi:** `platform/services/assistant/app/runs.py` bọc bốn route (`questions`, `data-queries`, `data-questions`,
  `package-drafts`) bằng một decorator; thân route không đổi. Lỗi đầu vào (4xx) không có dòng, cùng cách với nhật ký
  câu hỏi. `semantics` không ghi vì không trả lời câu nào. Ghi bằng vai trò CSDL `assistant`, chỉ có INSERT.
- **Ghi lỗi không chặn câu trả lời:** khác nhật ký câu hỏi, không ghi được dòng giám sát chỉ vào log của dịch vụ. Dấu
  vết bắt buộc vẫn là nhật ký câu hỏi; dòng giám sát thiếu thì số đếm lệch một.
- **Không gắn nhật ký thay đổi:** không ai sửa hay xóa được dòng, và mỗi lượt đã có dòng nhật ký nằm trong chuỗi băm.
- **Đọc:** Hasura, chỉ `tenant_admin`, lọc `tenant_id` theo token, có aggregate. Như nhật ký thay đổi
  ([ADR 0089](0089-audit-log-screen-and-verification.md)), tenant cha không đọc lượt của tenant con.
- **Đếm theo ngày:** trình duyệt tính ranh giới ngày theo giờ của mình và gửi một yêu cầu với một câu đếm cho mỗi ngày
  và mỗi kết quả, tối đa 31 ngày cuối của khoảng lọc; khoảng dài hơn thì ô số và bảng chỉ tính 31 ngày đó, trang ghi
  rõ, danh sách vẫn tính cả khoảng. Không cần view hay múi giờ cứng.
- **Giao diện:** trang "Giám sát trợ lý" ở nhóm "Chung" cho mọi `tenant_admin`: bộ lọc loại, kết quả, khoảng ngày
  (mặc định bảy ngày gần nhất); bốn ô số của cả khoảng; bảng số lượt theo ngày; danh sách lượt (lúc, loại, kết quả, lý
  do, mô hình, thời gian, người hỏi), 50 dòng một trang.

## Hệ quả

- Quản trị đơn vị thấy trợ lý từ chối nhiều vì đâu (thiếu văn bản, guard chặn, mô hình chưa chạy) mà không đọc câu hỏi
  của ai.
- Mỗi lượt thêm một lần ghi CSDL. Chưa đo thời gian thêm vào mỗi lượt.
- Người hỏi hiện bằng `sub` của token, như nhật ký thay đổi; chưa đổi thành tên người; danh bạ của
  [ADR 0097](0097-unit-user-admin.md) chưa được nối vào trang.
- Dòng ghi trước bản này không có: bảng bắt đầu trống, không chép lại từ nhật ký câu hỏi.
- Bảng chưa có hạn giữ và chưa được kho lạnh ([ADR 0087](0087-scheduled-cold-archive.md)) xuất; mỗi lượt một dòng nhỏ,
  không có nội dung.
- Thêm mã lý do mới thì sửa cùng lúc `runs.py`, CHECK của bảng (migration mới) và nhãn ở `assistantRuns.ts`; mã chưa
  có nhãn hiện nguyên mã.
