<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0096. Trình thiết kế biểu mẫu: lưu ở lớp ghi đè, thêm năm loại phần chỉnh trên trường

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01
- Sửa đổi: [ADR 0060](0060-config-overrides.md) (danh sách `kind`)

## Bối cảnh

Quản trị org cần sắp lại biểu mẫu của gói mà không sửa tệp: thêm trường tùy chỉnh vào biểu mẫu, chia phần, đặt hai
trường chung một dòng, thêm bắt buộc, gợi ý, đổi kiểu ô, và xem trước trước khi lưu. Chế độ Chỉnh sửa (ADR 0070) chỉ
đổi nhãn, ẩn và thứ tự của trường gói; trường tùy chỉnh (ADR 0059) luôn đứng cuối biểu mẫu và không chỉnh được.

Các cách đã xét:

- **Lưu cả cấu hình biểu mẫu của org.** Gói lên bản mới thì bản của org giữ trường gói đã bỏ hay đổi tên; ADR 0060 đã
  loại cách này cho mọi thành phần.
- **Một dòng phần chỉnh chứa cả bố cục** (danh sách phần, mỗi phần các dòng tên trường). Ghi một lần, nhưng là một bản
  sao nhỏ của cấu hình: gói thêm trường thì bố cục không biết đặt nó ở đâu, và trigger phải kiểm cả cây.
- **Mỗi thuộc tính của một trường là một dòng phần chỉnh, đích là tên trường.** Cùng cách với ADR 0060: trường gói bỏ
  đi thì dòng của nó bị bỏ qua, trường mới không có dòng nào thì hiện như gói khai.

## Quyết định

Chọn cách thứ ba.

- **Năm loại mới** trong danh sách đóng của `platform.config_overrides`, chỉ áp cho trường của biểu mẫu:
  - `section`: tên phần (chữ 1–200 ký tự). Các trường liền nhau cùng tên vào một khung có tiêu đề.
  - `width`: `full` hay `half`. Hai trường nửa dòng liền nhau đứng chung một dòng trên màn hình rộng.
  - `required`: chỉ `true`. Thêm bắt buộc, không bỏ: trường gói đặt bắt buộc thường là cột NOT NULL hay biến quy trình
    cần có. Bỏ bắt buộc đã thêm là xóa dòng.
  - `help`: dòng gợi ý dưới nhãn (1–200 ký tự).
  - `widget`: `text`, `textarea` với trường chữ; `select`, `radio` với trường lựa chọn có danh sách cố định. Trường số,
    ngày, ô đánh dấu, danh sách đọc từ bảng chỉ có ô mặc định.
- **Trường tùy chỉnh là đích `custom.<mã>`** trên biểu mẫu thêm dòng (`submit.insert`) vào bảng đã bật. Dấu chấm không
  có trong tên cột nào nên không trùng trường gói. Đích nhận `label`, `hidden`, `order` và năm loại trên.
- **Trigger kiểm** (migration `20261206160000_form_designer_overrides.sql`): mọi phần chỉnh trên trường của biểu mẫu đi
  qua `platform.config_override_form_problem()`.
  - Dạng của giá trị theo loại.
  - Trường có trong cấu hình gốc, hay mã có định nghĩa ở tenant gốc cho đúng bảng của biểu mẫu.
  - Không ẩn trường bắt buộc (của gói, của định nghĩa, hay do phần chỉnh `required`); không đặt bắt buộc cho trường đang
    ẩn hay ô đánh dấu.
  - Kiểu ô hợp với kiểu trường.
  - Loại mới trên thành phần khác bị từ chối. Loại lạ vẫn bị từ chối như trước.
- **Hợp đồng biểu mẫu** (`contracts/form.schema.json`) có thêm `section`, `width`, `widget` trên trường và `custom_fields`
  (cách hiện trường tùy chỉnh theo mã). Gói khai được các khóa này; phần chỉnh của org trộn vào đúng các khóa đó, nên
  `make overrides-check` đưa kết quả qua cùng schema và bộ kiểm của gói.
- **Trộn trên trình duyệt** (`mergeForm` trong `configOverrides.ts`): bắt buộc áp trước ẩn. Thứ tự chung của trường gói
  và trường tùy chỉnh có `order` ra `position` của trường tùy chỉnh; `withInputs()` chèn ô vào đúng vị trí khi định
  nghĩa về. Trường bắt buộc theo định nghĩa luôn hiện dù có phần chỉnh ẩn.
- **Giao diện:** nút "Thiết kế biểu mẫu" cạnh nút "Chỉnh sửa" trên trang biểu mẫu, chỉ quản trị org thấy, mở
  `<đường dẫn của mục>/design`.
  - Ba ô: trường có thể thêm (trường đang ẩn) kèm nút "+ Trường tùy chỉnh", khung biểu mẫu chia theo phần, thuộc tính
    của trường đang chọn.
  - Bản xem trước vẽ bằng `FormFields` trên kết quả của chính `mergeConfig()` và `withInputs()` mà biểu mẫu thật dùng;
    bấm nút chỉ kiểm, không gửi.
  - "Lưu" so phần chỉnh bản thiết kế cần với phần đã lưu, rồi xóa, ghi từng dòng qua câu lệnh của chế độ Chỉnh sửa.
  - "Về mặc định" đưa bản thiết kế về cấu hình của gói; "Lưu" sau đó xóa mọi phần chỉnh trên trường của mục. Nhãn, ẩn,
    thứ tự của chính mục trên menu giữ nguyên.
- **Kéo thả bằng `@dnd-kit`** (`core`, `sortable`, `utilities`, MIT, ghim đúng phiên bản). Kanban dùng kéo thả gốc của
  trình duyệt (HTML5 drag and drop); cách đó không nhận thao tác cảm ứng và không kéo được bằng bàn phím. Thư viện này
  có cả chuột, cảm ứng và bàn phím (phím cách nhấc, mũi tên di chuyển), lời đọc cho trình đọc màn hình đặt bằng tiếng
  Việt. Mỗi thẻ còn có nút lên, xuống, thêm; ô thuộc tính có "Phần", "Nửa dòng", "Bỏ khỏi biểu mẫu", nên mọi việc làm
  được mà không cần kéo.
- **Xuất, nhập cấu hình** (ADR 0075): năm loại mới và đích `custom.<mã>` là dòng phần chỉnh như mọi dòng khác. Định
  nghĩa trường tùy chỉnh được ghi trước phần chỉnh, nên đích của nó đã có khi trigger kiểm.
- Gói Ổ đĩa đơn vị mở trường tùy chỉnh cho bảng thư mục, để biểu mẫu "Tạo thư mục của tôi" của vai trò user có trường
  tùy chỉnh.

## Hệ quả

- Quản trị org sắp biểu mẫu mà không có DDL, không sửa tệp của gói. Gói lên bản mới bỏ một trường thì phần chỉnh của
  trường đó bị bỏ qua, báo ở console.
- Giới hạn:
  - Bắt buộc do phần chỉnh chỉ kiểm ở trình duyệt, trên biểu mẫu đó. Muốn CSDL kiểm thì đặt bắt buộc trong định nghĩa
    trường tùy chỉnh.
  - Biểu mẫu khởi tạo quy trình không có trường tùy chỉnh, vì trường tùy chỉnh thuộc một bảng. Ví dụ trong issue (thêm
    trường vào biểu mẫu lập đề nghị) cần một bảng cho đề nghị.
  - Phần chỉ là tên trên trường. Bỏ tên phần mà gói đặt không được; hai đoạn cùng tên không liền nhau là hai khung.
  - Biểu mẫu mở từ danh mục (sửa dòng, thêm dòng con) không thiết kế được, như ADR 0060.
  - Định nghĩa trường tùy chỉnh ghi ngay khi thêm, không qua "Lưu"; "Về mặc định" không xóa định nghĩa.
- `platform/schema/tests/config_overrides.sql` thử từng loại mới ở CSDL. `formDesign.test.ts` và `configOverrides.test.ts`
  thử phía trình duyệt; `e2e/form-designer.spec.ts` chạy từ trình thiết kế tới biểu mẫu của cán bộ xã.
