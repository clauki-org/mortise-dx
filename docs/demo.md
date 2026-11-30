<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Kịch bản demo 15 phút

Kịch bản đi qua năm đoạn: bài toán và kiến trúc, một luồng nghiệp vụ của xã, cùng mã nguồn cho một org khác, quyền,
đăng nhập và trợ lý, lõi và định hướng. Mỗi bước nêu tài khoản và nút bấm; bài kiểm tự động đi đúng bước đó được ghi kèm, để
biết bước nào đã được CI chạy. Mỗi đoạn có dòng "Nếu hỏng" để đi tiếp mà không sửa lỗi trước người xem.

## Chuẩn bị (trước giờ trình bày)

1. Dựng hai bản cài trên một máy theo [README, mục Mẫu cài và hai bản cài](../README.md#mẫu-cài-và-hai-bản-cài-trên-một-máy):
   `chinh-quyen` ở `http://tinh.localhost:9080`, `dien-mat-troi` ở `http://dmt.localhost:9180`. Chạy `make smoke` ở
   mỗi checkout.
2. Ở checkout chính quyền: `make ai-up` để tải và chạy mô hình, rồi hỏi trước một câu để mô hình đã nạp vào bộ nhớ.
   Tùy chọn: `make basemap` để có nền OpenStreetMap; không chạy thì bản đồ dùng nền trơn.
3. Mở sẵn bốn cửa sổ trình duyệt, mỗi cửa sổ một phiên riêng (cửa sổ riêng tư hay hồ sơ trình duyệt khác), vì cùng
   một địa chỉ chỉ giữ một phiên đăng nhập. A và D để ở trang chào, chưa đăng nhập:
   - A: `tinh.localhost:9080`, sẽ đăng nhập `user.a` (cán bộ xã Thanh Đông).
   - B: `tinh.localhost:9080`, `manager.a` (người duyệt xã Thanh Đông, cần OTP).
   - C: `tinh.localhost:9080`, `admin.tinh` (quản trị org chính quyền).
   - D: `dmt.localhost:9180`, sẽ đăng nhập `admin.dmt` (quản trị org công ty).
4. Mật khẩu là `DEMO_USER_PASSWORD` trong `.env` của từng checkout; mã OTP: `make otp` ở đúng checkout. Mở một
   terminal ở mỗi checkout để gõ `make otp` nhanh.
5. Ở cửa sổ C, mở "Cơ sở nhà, đất", bấm "Chỉnh sửa", kiểm không còn phần chỉnh của lần tập trước ("Về mặc định" bị
   khóa); mở "Đăng nhập", kiểm thẻ "Xã Thanh Đông (Tỉnh Thanh Lam)" ghi "OTP: chỉ người duyệt". Ở bản cài công ty, kiểm
   mọi gói trên "Ứng dụng" của `admin.dmt` "Đang bật" rồi đăng xuất.

Bản cài theo mẫu dùng thời hạn công khai của gói là 30 ngày, nên hồ sơ vượt ngưỡng dừng ở bước công khai trong lúc
demo. Bước tỉnh quyết định chỉ xem được trên bản cài phát triển cài gói bằng `make app-install APP=facilities-commune
SETTINGS=publication_period=PT20S`; kịch bản này không đi tới bước đó.

## 0–1 phút: bài toán và kiến trúc

- Tổ chức hay chọn giữa nhiều phần mềm rời rạc (dữ liệu bị chia cắt) và một hệ thống nguyên khối (phụ thuộc một nhà
  cung cấp). Mortise DX tách ba tầng: lõi không giao diện, thành phần dùng chung, gói nghiệp vụ cắm vào được.
- Chỉ sơ đồ trong [README, mục Kiến trúc](../README.md#kiến-trúc) và bảng "Đề yêu cầu và bằng chứng".
- Nếu hỏng: không cần máy; đọc thẳng từ README trên trang repo.

## 1–6 phút: luồng của xã

1. Cửa sổ A: trang chào mang tên, khẩu hiệu "Một cổng làm việc chung cho cán bộ các xã" và mục "Ứng dụng đang mở" của
   bản cài, không cần đăng nhập (`welcome.spec.ts`). Bấm "Đăng nhập": trang đăng nhập tiếng Việt mang tên và màu của
   org (`login-page.spec.ts`). Đăng nhập `user.a`.
2. Cửa sổ A (`user.a`): "Trang chủ" có một ô cho mỗi gói: "Cơ sở vật chất xã", "Kho" và ba gói văn phòng. Ở ô "Chọn
   ứng dụng" đầu menu bên, chọn "Cơ sở vật chất xã": menu chỉ còn mục của gói này, chia nhóm theo loại trang. Mở "Bảng
   điều hành": diện tích được phép, đang dùng, phần vượt của xã Thanh Đông. Dưới khối "Diện tích nhà làm việc của
   xã", bấm "Xem cách tính" để thấy cách tính và câu truy vấn (`dashboard.spec.ts`), rồi "Nguồn dữ liệu" để thấy sơ đồ
   từ view tính số xuống tới bảng cơ sở, tòa nhà, phòng (`lineage.spec.ts`).
3. Mở "Cơ sở nhà, đất", bấm mã `TS-A1` (Trụ sở UBND xã Thanh Đông). Chi tiết có tòa nhà, phòng, giấy tờ, bản đồ vị trí.
   Bấm "Lập hồ sơ rà soát": hộp thoại ghi tên cơ sở và phần vượt của xã; bấm "Gửi" (`record.spec.ts`).
4. Cửa sổ B (`manager.a`): chuông trên thanh trên lên số mà không tải lại trang. Bấm chuông, bấm dòng mới: màn hình
   xử lý mở đúng hồ sơ (`notifications.spec.ts`). Nhập "Ý kiến", bấm "Duyệt". Người duyệt thấy mọi cơ sở của xã: trên
   "Bảng điều hành", bấm một số trong khối "Phân công cơ sở" hay "Dữ liệu cơ sở còn thiếu" để mở danh mục với đúng các
   cơ sở tạo nên số đó; chọn số khác 0, vì số 0 mở danh sách rỗng (`drilldown.spec.ts`). Bốn mắt: người lập không tự
   duyệt được hồ sơ của mình; người duyệt phải đăng nhập có OTP (`tasks.spec.ts`).
5. Cửa sổ A: mở "Hồ sơ rà soát đã lập", mở hồ sơ vừa lập: bước đã qua, bước đang chờ; không có ý kiến hay tên người
   duyệt (`cases.spec.ts`).
6. Đăng xuất cửa sổ B, đăng nhập `leader.tinh` (tỉnh), chọn "Cơ sở vật chất xã" ở ô "Chọn ứng dụng": "Bảng điều hành"
   và "Bản đồ trụ sở" hiện số và trụ sở của các xã con, không đọc được bảng cơ sở của xã (`dashboard.spec.ts`,
   `map.spec.ts`).

- Nếu hỏng: chuông không lên số thì mở "Việc của tôi" ở cửa sổ B; hồ sơ vẫn ở đó. Đăng nhập OTP bị từ chối thì chờ
  sang khung 30 giây mới rồi chạy lại `make otp`.

## 6–11 phút: cùng mã nguồn, org khác

1. Cửa sổ D: trang chào của công ty mang khẩu hiệu "Vận hành điện mặt trời áp mái, từ lắp đặt đến bảo trì", màu và
   logo riêng. Bấm "Đăng nhập", đăng nhập `admin.dmt`. Đặt cửa sổ A và D cạnh nhau: cùng một mã nguồn, khác
   `preset.yaml`; tên, màu, bo góc ở thanh trên khác nhau (`branding.json` của hai mẫu). Mở ô "Chọn ứng dụng" ở cả
   hai: A có "Cơ sở vật chất xã" và "Kho", D có "Kho" và "Vận hành hiện trường"; cả hai có ba gói văn phòng "Giao
   việc", "Bảng tin nội bộ", "Ổ đĩa đơn vị". Ở cả hai chọn "Kho": cùng gói, dữ liệu riêng của từng org.
2. Cửa sổ D (`admin.dmt`): nhóm "Chung", "Ứng dụng". Gạt tắt "Vận hành hiện trường": gói biến mất khỏi ô "Chọn ứng
   dụng" và trang chủ. Gạt bật lại: hiện như cũ, dữ liệu không mất (`apps-page.spec.ts` kiểm cùng hành vi với một gói
   bất kỳ trên bản cài chính quyền).
3. Cửa sổ C (`admin.tinh`): chọn ứng dụng "Cơ sở vật chất xã", mở "Tổng quan", bấm "Chỉnh sửa". Ở "Kiểu của khối "Cơ
   sở nhà, đất"" chọn "Kanban", bấm "Lưu".
4. Vẫn ở C: mở "Cơ sở nhà, đất", bấm "Chỉnh sửa", đổi "Nhãn của cột "Địa chỉ"" thành "Địa chỉ trụ sở", nhấn Enter,
   bấm "Lưu". Danh mục của tỉnh trống vì tỉnh không đọc bảng của xã; kết quả xem ở cửa sổ A.
5. Cửa sổ A: chọn lại ứng dụng "Cơ sở vật chất xã", tải lại trang. "Tổng quan" hiện khối cơ sở dạng Kanban; "Cơ sở
   nhà, đất" có cột "Địa chỉ trụ sở" (`edit-mode.spec.ts`).
6. Cửa sổ C: trong bảng "Chỉnh sửa trang" của "Cơ sở nhà, đất", nhóm "Trường tùy chỉnh": "Mã" `cap_cong_trinh`,
   "Nhãn" "Cấp công trình", "Kiểu" "Lựa chọn", "Các lựa chọn" hai dòng "Cấp III", "Cấp IV"; bấm "Thêm trường".
7. Cửa sổ A: tải lại "Cơ sở nhà, đất": có cột "Cấp công trình". Mở `TS-A1`, bấm "Sửa", chọn "Cấp III", bấm "Lưu"
   (`custom-fields.spec.ts`).
8. Cửa sổ C: nhóm "Chung", "Ứng dụng", bấm "Xuất cấu hình": trình duyệt tải về `cau-hinh-tinh-mau.yaml`, có phần vừa
   chỉnh ở bước 3, 4, 6. Bấm "Nhập cấu hình", chọn chính tệp đó: hộp báo "Không có thay đổi", "Áp dụng" bị khóa. Đóng
   hộp (`config-transfer.spec.ts`).
9. Nói giới hạn trước khi bị hỏi: khối xếp một cột; bản nháp chỉnh sửa không xem trước; thêm bảng mới vẫn cần
   migration SQL trong gói (README, bảng "Chỉnh ở đâu").

- Nếu hỏng: bản cài thứ hai không lên thì làm bước 2 bằng `admin.tinh` ở cửa sổ C (tắt, bật "Kho") và nói về bản cài
  thứ hai bằng `presets/dien-mat-troi/preset.yaml`. "Lưu" báo bị từ chối thì đọc lý do trong danh sách thay đổi, bấm
  "Về mặc định" rồi đi tiếp.

## 11–14 phút: quyền, đăng nhập và trợ lý

1. Cửa sổ A: thanh trên ghi đơn vị và người đăng nhập. Danh mục cơ sở chỉ có cơ sở được phân công cho `user.a`; xã Thanh
   Tây không thấy gì của xã Thanh Đông (`catalog.spec.ts`). Ở ứng dụng "Kho", danh mục "Phiếu nhập", "Phiếu xuất" của
   `user.a` không có nút "Lập phiếu nhập", "Lập phiếu xuất": gói chỉ cho quản trị đơn vị dùng các biểu mẫu đó.
2. Cửa sổ C (`admin.tinh`): nhóm "Chung", "Đăng nhập". Bấm "Chọn Xã Thanh Đông (Tỉnh Thanh Lam)". Phần "Tư vấn" ghi
   "Nên chọn: …" kèm từng lý do và điều đổi lại; tư vấn tính theo luật cố định, không dùng mô hình. Chọn "OTP cho mọi
   người của đơn vị", bấm "Áp dụng", đọc hộp "Đổi cách đăng nhập", bấm "Áp dụng". Dòng mới hiện ở "Nhật ký đổi"; phiên
   đang mở của `user.a` không bị cắt (`login-policy.spec.ts` kiểm cùng luồng khi cho phép Passkey ở Tỉnh Thanh Lam).
3. Cửa sổ A: chọn lại ứng dụng "Cơ sở vật chất xã", mở "Hỏi dữ liệu cơ sở", bấm câu mẫu "Xã mình vượt bao nhiêu m²?".
   Kết quả là bảng, "Xem câu truy vấn" hiện đúng câu đã chạy bằng quyền của `user.a`. Không cần mô hình.
4. Cửa sổ A: mở "Hỏi văn bản", hỏi lần lượt, chỉ các câu đã trả lời đúng và nhanh trong
   [lượt đo ngày 2026-11-28](assistant-eval/2026-11-28-qwen3.5-4b.md):
   - "Phòng làm việc quy định tại Nghị định là phòng theo thiết kế hay theo cơ cấu tổ chức?" (`office-room`).
   - "Tiêu chuẩn, định mức sử dụng trụ sở làm việc được dùng làm căn cứ để làm gì?" (`standard-purpose`).

   Chỉ vào câu trích nguyên văn và mã đoạn làm căn cứ.
5. Hỏi câu ngoài văn bản: "Lương cơ sở hiện nay là bao nhiêu?" (`out-base-salary`). Trợ lý hiện "Trợ lý không trả
   lời" kèm lý do, không gọi mô hình. Từ chối khi không đủ căn cứ là hành vi đã được đo: 6/6 câu ngoài phạm vi bị từ
   chối đúng trong lượt đo trên.
6. Không hỏi câu gõ tự do ở "Hỏi dữ liệu" và không diễn đạt lại câu hỏi văn bản: lượt đo cho thấy câu diễn đạt lại
   đều bị từ chối, và câu gõ tự do hỏi dữ liệu chưa có lượt đo.

- Nếu hỏng: mô hình chậm hay báo chưa bật thì dùng câu ở bước 5 (không cần mô hình) và câu mẫu ở bước 3, rồi mở
  [docs/assistant-eval.md](assistant-eval.md) để nói kết quả đo.

## 14–15 phút: lõi và định hướng

1. Terminal: `curl -i -X POST http://tinh.localhost:9080/v1/graphql` không token nhận 401 (`make smoke` kiểm đúng điều
   này). Console của Keycloak, Hasura chỉ mở ở `127.0.0.1`. Bằng chứng vận hành chạy trong CI: `make restore-drill`
   ([restore-drill.md](restore-drill.md)), `make heal-check`, phát hành theo tag kèm `SHA256SUMS`.
2. Định hướng, lấy từ các ý "Chưa có" của bảng "Đề yêu cầu và bằng chứng" và các dòng "Một phần" trong
   [status.md](status.md):
   kho lạnh chạy theo lịch, màn hình giám sát trợ lý, lịch sử bản ghi trên giao diện, thông báo qua email, cài máy chủ
   tự kéo bản mới.

- Nếu hỏng: không có terminal thì chỉ dòng `make smoke` trong bảng bằng chứng của README.

## Sau buổi demo

Cửa sổ C (`admin.tinh`): ở "Tổng quan" và "Cơ sở nhà, đất", bấm "Chỉnh sửa", "Về mặc định", "Lưu"; ở nhóm "Trường
tùy chỉnh" của "Cơ sở nhà, đất", bấm "Xóa" ở trường "Cấp công trình" rồi xác nhận "Xóa trường". Ở "Đăng nhập", chọn
lại "OTP chỉ cho người duyệt (mặc định)" cho Xã Thanh Đông rồi áp dụng; không trả lại thì `user.a` gặp trang cài OTP ở
lần đăng nhập sau. Cửa sổ D: kiểm mọi gói trên "Ứng dụng" đang bật.
