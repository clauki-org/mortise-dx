<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0102. Trình thiết kế quy trình: danh sách bước sinh BPMN trên máy chủ, sơ đồ chỉ xem

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01

## Bối cảnh

Quy trình là tệp BPMN trong gói (`apps/<gói>/bpmn/`), chỉ người viết gói sửa được. Quản trị org cần thêm, bớt, sắp lại
bước của quy trình trên giao diện, ví dụ thêm bước "Phòng Tài chính xem xét" trước bước duyệt đề nghị cấp vật tư, mà
không sửa tệp. BPMN đi thẳng vào Flowable, nơi tên bước, vai trò, hạn là biểu thức được tính trên máy chủ; mọi kiểm tra
của lõi (tenant, vai trò, người lập không tự duyệt, bảng phân cấp, trường của bước, ADR 0004, 0025, 0028, 0031) đọc từ
chính BPMN.

Các cách đã xét:

- **bpmn-js** (trình vẽ BPMN của bpmn.io). Gói khai giấy phép "SEE LICENSE IN LICENSE": giấy phép riêng, bắt giữ logo
  trên sơ đồ, không phải giấy phép OSI. Loại.
- **Trình vẽ tự do trên sơ đồ, trình duyệt gửi XML.** Máy chủ phải kiểm một tệp BPMN bất kỳ: phần tử lạ, biểu thức trong
  thuộc tính, script task. Bỏ sót một chỗ là mã chạy trên Flowable.
- **Trình sửa danh sách bước, máy chủ sinh BPMN; sơ đồ vẽ từ danh sách để xem.** Tập con đóng, nhỏ, kiểm được hết.

## Quyết định

Chọn cách thứ ba.

- **Tập con** (`core/workflow-api/app/design_model.py`):
  - Bước người làm: vai trò cố định hay theo bảng phân cấp (`${authority_<mã bước>}`), người lập không tự duyệt, hạn,
    trường của bước, câu thông báo đã có, nút Duyệt và Trả lại. Trả lại thì hồ sơ kết thúc ở một điểm riêng.
  - Bước chờ hẹn giờ theo thời hạn ISO 8601.
  - Một nhánh rẽ: so một biến với một giá trị (số, chữ, đúng sai), chạy các bước trong nhánh khi đúng.
  - Điểm kết thúc cuối. Cờ niêm phong (ADR 0053) giữ như bản đang dùng.
- **Trình duyệt chỉ gửi danh sách bước**, không bao giờ gửi XML. Model pydantic từ chối khóa lạ. Mọi chữ đi qua mẫu
  đóng: tên không chứa `${` hay `#{`, vai trò chọn trong danh sách, thời hạn và tên biến theo mẫu. Số so ở nhánh rẽ in
  lại bởi máy chủ.
- **Luật trên cả danh sách**:
  - Mã không trùng; ít nhất một bước người làm.
  - Bước có nút quyết định luôn bật người lập không tự duyệt, và biến quyết định là trường của bước. Thiếu trường thì
    người lập gửi được nó.
  - Biến của nhánh rẽ do người lập gửi, nên nhánh đứng trước mọi bước người làm. Đứng sau thì `decisions.py` coi biến
    là quyết định, người lập không gửi được và hồ sơ không bao giờ vào nhánh. Biến đó không là trường của bước nào.
  - Thiếu biến thì đi nhánh mặc định (bỏ qua các bước trong nhánh).
  - Bước đã có giữ trường và nút quyết định, vì khai báo bước của gói (biểu mẫu, nút) viết theo chúng.
- **Sinh và kiểm** (`design_bpmn.py`, `design_parse.py`): BPMN sinh bằng ElementTree, chỉ gồm các dạng các gói đã viết
  tay. Trước khi deploy, máy chủ đọc lại tệp vừa sinh bằng bộ đọc chặt và đòi ra đúng danh sách. Bảy phần đọc BPMN của
  lõi (quyết định, bảng phân cấp, trường, tên nút, vai trò, niêm phong, câu thông báo) phải đọc được tệp đó.
- **Quy trình viết tay ngoài tập con chỉ xem được.** Bộ đọc chặt từ chối thay vì bỏ qua phần không hiểu. Ví dụ "Rà soát
  diện tích trụ sở": cổng rẽ với điều kiện tự viết, hai nhánh duyệt, bước công khai. Trang hiện lý do và danh sách nút.
  Các quy trình còn lại của các gói và quy trình mẫu của lõi đọc được, sinh lại cho cùng kết quả ở cả bảy phần đọc
  (`test_design_bpmn.py`).
- **Lưu là deploy phiên bản mới** cho mọi đơn vị của org (tenant gốc và tenant con) đang có quy trình đó, qua REST của
  Flowable bằng tài khoản kỹ thuật của workflow-api. Hồ sơ đang chạy giữ phiên bản cũ: Flowable gắn hồ sơ với định nghĩa
  lúc mở, và workflow-api đọc BPMN theo định nghĩa của hồ sơ.
  - Chỉ `tenant_admin` của tenant gốc gọi được, kiểm trước mọi lời gọi ra ngoài.
  - Gửi kèm phiên bản đã mở; lệch thì 409.
  - Mỗi lần lưu hay trả về một dòng trong `core.process_designs` (chỉ thêm, có nhật ký thay đổi của ADR 0009): ai, từ
    phiên bản nào, deployment nào, đơn vị nào đã nhận, lỗi nếu hỏng giữa chừng. Lưu lại thì đơn vị chưa nhận nhận đúng
    bản tenant gốc đang dùng.
- **Bước mới cần khai báo bước** để bảng việc vẽ được (ADR 0031): máy chủ ghi vào `platform.workflow_steps` một khai báo
  sinh sẵn, mượn `title` và `details` của bước đầu đã có. Biểu mẫu là ô "Ý kiến"; nút là "Duyệt", "Trả lại" hay
  "Hoàn thành". Cột mới `designed` đánh dấu các dòng này.
  - Bước mới theo bảng phân cấp cần dòng gốc ở mọi đơn vị, không thì hồ sơ không mở được (409 của ADR 0028). Máy chủ
    thêm dòng còn thiếu với vai trò mặc định người thiết kế chọn, gói `org-design`. Dòng đã có giữ nguyên.
  - Khai báo của bước đã bỏ vẫn còn, vì hồ sơ cũ còn chạy trên nó. Trang không cấp lại mã đó cho bước mới, và máy chủ
    từ chối bước mới mang mã có khai báo khác khai báo sẽ sinh.
  - workflow-api có thêm quyền SELECT, INSERT, UPDATE trên `platform.workflow_steps`, INSERT trên `core.step_authorities`.
- **Bộ cài gói giữ bản của org.** Tên deployment của bản thiết kế là tên bản của gói nó dựa vào, thêm `-org-<băm>`.
  - `make app-install` thấy bản mới nhất mang hậu tố đó trên đúng tệp đang có thì không deploy lại.
  - Không xóa khai báo bước `designed`.
  - Tệp của gói đổi (gói lên bản mới) thì bộ cài deploy bản của gói như cũ, bản của org không còn là bản mới nhất.
  - "Về bản của gói" deploy lại đúng tệp của deployment gốc.
  - Gỡ gói xóa cả dòng bảng phân cấp `org-design` theo quy trình.
- **Giao diện**: trang "Thiết kế quy trình" (`/process-designer`) trong nhóm "Chung", chỉ quản trị org thấy.
  - Trái là danh sách bước: mỗi bước một thẻ có nút lên, xuống, xóa và các ô của bước; dùng được bằng bàn phím.
  - Phải là sơ đồ chỉ xem vẽ bằng React Flow (`@xyflow/react` 12.12.1, MIT). Không kéo, nối hay sửa trên sơ đồ.
  - Dưới là lịch sử triển khai.

## Hệ quả

- Quản trị org đổi quy trình mà không sửa tệp, không có XML đi qua trình duyệt. Hồ sơ mới đi qua bước mới, hồ sơ cũ
  chạy tiếp như trước.
- Giới hạn:
  - Không vòng lặp, không trả về bước trước, không song song, không bước chạy mã. "Trả lại" là kết thúc hồ sơ.
  - Một nhánh rẽ, đặt trước mọi bước người làm, so một biến.
  - Bước mới có biểu mẫu mặc định; muốn biểu mẫu khác thì sửa khai báo bước của gói.
  - Đơn vị tạo sau khi lưu nhận bản của gói khi chạy `make app-install`; lưu lại trên trang để đơn vị đó nhận bản của
    org.
  - Gói lên bản mới với BPMN khác thì bản của org bị thay bằng bản của gói; quản trị org thiết kế lại trên bản mới.
  - Khóa trong tiến trình chỉ đủ khi chạy một bản workflow-api, như ADR 0079.
  - Deploy xong mà không ghi được dòng nhật ký thì không gỡ deployment (hồ sơ có thể đã mở trên nó): workflow-api ghi
    log lỗi kèm nội dung dòng và trả 503 để người vận hành thêm tay.
  - Quy trình mẫu của lõi cũng sửa được. Bản của org trên `core-approval` còn sau `make seed`, và `make smoke` dựa vào
    bản gốc; trả về bản của gói trước khi chạy smoke.
- Kiểm chứng: `make test` (`test_design_bpmn.py`: đọc và sinh lại mọi BPMN trong tập con, từ chối biểu thức và luật
  sai; `test_design_routes.py`: 403 trước mọi lời gọi, 409 khi lệch phiên bản hay quy trình chỉ xem, deploy và nhật
  ký, hỏng giữa chừng rồi lưu lại, trả về bản của gói), `make web-check` (`processDesign.test.ts`), `make e2e`
  (`process-designer.spec.ts`).
