<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Kịch bản demo 15 phút

Kịch bản đi theo bốn không gian năng lực [H] [P] [D] [I] và bốn nguyên lý của Tầng 2, đúng thứ tự của bảng "Đề yêu
cầu và bằng chứng" trong [requirements.md](requirements.md). Bốn không gian là Con người số, Quy trình số,
Dữ liệu số, Trí tuệ số. Bốn nguyên lý là tách dữ liệu theo vòng đời, hội tụ IT/OT, quản trị dữ liệu, zero-trust gắn
GitOps. Mỗi bước ghi: ai đăng
nhập, bấm gì, người xem cần thấy gì, bài kiểm tự động đi đúng bước đó, và "Nếu hỏng" để đi tiếp mà không sửa lỗi trước
người xem. Tên bài `*.spec.ts` ở `platform/web/e2e/`, chạy bằng `make e2e`. Màn hình thêm cho lúc còn thời gian nằm ở
mục cuối.

## Chuẩn bị (trước giờ trình bày)

1. Dựng hai bản cài trên một máy theo [README, mục Mẫu cài và hai bản cài](../README.md#mẫu-cài-và-hai-bản-cài-trên-một-máy):
   `chinh-quyen` ở `http://tinh.localhost:9080`, `dien-mat-troi` ở `http://dmt.localhost:9180`. Chạy `make smoke` ở
   mỗi checkout.
2. Ở checkout chính quyền: đặt `ASSISTANT_DATA_MODE=intents` trong `.env` rồi `make up` (trợ lý hỏi dữ liệu theo ý
   định, [ADR 0084](adr/0084-data-assistant-intents.md)); `make ai-up` để tải và chạy mô hình, rồi hỏi trước một câu để
   mô hình đã nạp vào bộ nhớ. Câu gõ tự do ở bước 12 cần cả biến này lẫn mô hình. Tùy chọn: `make basemap` để có nền
   OpenStreetMap; không chạy thì bản đồ dùng nền trơn. Cũng ở checkout này, đặt `SIMULATOR_CONTROL=on` và
   `IOT_HOLD_SECONDS_MAX=30` trong `.env`, chạy `make up` rồi `make seed` cho trang "Giả lập thiết bị" ở bước 16
   ([ADR 0104](adr/0104-simulator-demo-controls.md)); chạy `make smoke` trước khi bật.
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
demo; kịch bản không đi tới bước tỉnh quyết định.

## 0–1 phút: bài toán và kiến trúc

- Tổ chức hay chọn giữa nhiều phần mềm rời rạc (dữ liệu bị chia cắt) và một hệ thống nguyên khối (phụ thuộc một nhà
  cung cấp). Mortise DX tách ba tầng: lõi không giao diện, thành phần dùng chung, gói nghiệp vụ cắm vào được.
- Chỉ sơ đồ trong [README, mục Kiến trúc](../README.md#kiến-trúc), rồi bảng [Đề yêu cầu và bằng chứng](requirements.md): mỗi dòng có
  trạng thái thật và lệnh chứng minh, kể cả phần "Chưa có".
- Nếu hỏng: không cần máy; đọc thẳng từ README và `docs/requirements.md` trên trang repo.

## 1–5 phút: [P] Quy trình số và [H] Con người số

1. **Trang chào, đăng nhập** (cửa sổ A). Trang chào mang tên, khẩu hiệu "Một cổng làm việc chung cho cán bộ các xã" và
   mục "Ứng dụng đang mở", không cần đăng nhập. Bấm "Đăng nhập": trang đăng nhập tiếng Việt mang tên và màu của org.
   Đăng nhập `user.a`.
   - Thấy: "Trang chủ" có một ô cho mỗi gói; thanh trên ghi đơn vị và người đăng nhập.
   - Bài kiểm: `welcome.spec.ts`, `login-page.spec.ts`.
   - Nếu hỏng: trang đăng nhập không lên thì chạy `make smoke` ở checkout đó và nói tiếp bằng ảnh
     [trang-dang-nhap.png](assets/screens/trang-dang-nhap.png).
2. **Lập hồ sơ từ một dòng danh mục** (A, `user.a`). Ở ô "Chọn ứng dụng" đầu menu bên, chọn "Cơ sở vật chất xã"; mở
   "Cơ sở nhà, đất", bấm mã `TS-A1`. Bấm "Lập hồ sơ rà soát", đọc tên cơ sở và phần vượt của xã trong hộp thoại, bấm
   "Gửi".
   - Thấy: danh mục chỉ có cơ sở được phân công cho `user.a`; chi tiết có tòa nhà, phòng, giấy tờ, bản đồ vị trí.
   - Bài kiểm: `record.spec.ts`, `catalog.spec.ts`.
   - Nếu hỏng: không thấy `TS-A1` thì `make seed-demo` chưa chạy; mở một cơ sở khác của danh mục.
3. **Chuông và người lập không tự duyệt** (cửa sổ B, `manager.a`). Chuông trên thanh trên lên số mà không tải lại trang.
   Bấm chuông, bấm dòng mới: màn hình xử lý mở đúng hồ sơ. Nhập "Ý kiến", bấm "Duyệt".
   - Thấy: người lập không tự duyệt được hồ sơ của mình; người duyệt phải đăng nhập có OTP.
   - Bài kiểm: `notifications.spec.ts`, `tasks.spec.ts`.
   - Nếu hỏng: chuông không lên số thì mở "Việc của tôi"; hồ sơ vẫn ở đó. OTP bị từ chối thì chờ sang khung 30 giây
     mới rồi chạy lại `make otp`.
4. **Theo dõi hồ sơ** (A). Mở "Hồ sơ rà soát đã lập", mở hồ sơ vừa lập.
   - Thấy: bước đã qua, bước đang chờ; không có ý kiến hay tên người duyệt.
   - Bài kiểm: `cases.spec.ts`.
   - Nếu hỏng: chỉ ảnh [theo-doi-ho-so.png](assets/screens/theo-doi-ho-so.png) và nói tiếp.

## 5–8 phút: cùng mã nguồn, org khác (Tầng 3 cắm vào, rút ra)

5. **Hai org, một mã nguồn** (cửa sổ D). Trang chào của công ty mang khẩu hiệu "Vận hành điện mặt trời áp mái, từ lắp
   đặt đến bảo trì", màu và logo riêng. Đăng nhập `admin.dmt`. Đặt A và D cạnh nhau, mở ô "Chọn ứng dụng" ở cả hai.
   - Thấy: A có "Cơ sở vật chất xã" và "Kho", D có "Kho" và "Vận hành hiện trường"; cả hai có "Giao việc", "Bảng tin
     nội bộ", "Ổ đĩa đơn vị". Khác nhau chỉ ở `preset.yaml` và `branding.json`.
   - Bài kiểm: `make web-check` (thương hiệu); CI cài mẫu `dien-mat-troi` trên máy trắng rồi `make smoke`.
   - Nếu hỏng: bản cài thứ hai không lên thì mở `presets/dien-mat-troi/preset.yaml` và làm bước 6 bằng `admin.tinh`.
6. **Bật, tắt gói** (D, `admin.dmt`). Nhóm "Chung", "Ứng dụng". Gạt tắt "Vận hành hiện trường", rồi gạt bật lại.
   - Thấy: gói biến mất khỏi ô "Chọn ứng dụng" và trang chủ, bật lại thì hiện như cũ, dữ liệu không mất.
   - Bài kiểm: `apps-page.spec.ts` (cùng hành vi trên bản cài chính quyền).
   - Nếu hỏng: làm ở cửa sổ C với gói "Kho".
7. **Chỉnh trang không cần lập trình** (cửa sổ C, `admin.tinh`). Chọn "Cơ sở vật chất xã", mở "Cơ sở nhà, đất", bấm
   "Chỉnh sửa". Đổi "Nhãn của cột "Địa chỉ"" thành "Địa chỉ trụ sở", nhấn Enter, bấm "Lưu". Ở nhóm "Trường tùy
   chỉnh": "Mã" `cap_cong_trinh`, "Nhãn" "Cấp công trình", "Kiểu" "Lựa chọn", "Các lựa chọn" hai dòng "Cấp III", "Cấp
   IV"; bấm "Thêm trường". Ở cửa sổ A, tải lại "Cơ sở nhà, đất".
   - Thấy: A có cột "Địa chỉ trụ sở" và cột "Cấp công trình". Danh mục của tỉnh trống vì tỉnh không đọc bảng của xã.
   - Bài kiểm: `edit-mode.spec.ts`, `custom-fields.spec.ts`.
   - Nếu hỏng: "Lưu" báo bị từ chối thì đọc lý do trong danh sách thay đổi, bấm "Về mặc định" rồi đi tiếp.
8. **Xuất, nhập cấu hình** (C). Nhóm "Chung", "Ứng dụng", bấm "Xuất cấu hình": trình duyệt tải về
   `cau-hinh-tinh-mau.yaml`. Bấm "Nhập cấu hình", chọn chính tệp đó.
   - Thấy: tệp có phần vừa chỉnh ở bước 7; hộp nhập báo "Không có thay đổi", "Áp dụng" bị khóa. Cùng tệp dán vào
     `preset.yaml` là cấu hình của một bản cài mới.
   - Bài kiểm: `config-transfer.spec.ts`.
   - Nếu hỏng: mở `presets/dien-mat-troi/preset.yaml`, chỉ ba khóa `overrides`, `custom_fields`, `apps`.

## 8–10 phút: [D] Dữ liệu số và nguyên lý quản trị dữ liệu

9. **Số có nguồn gốc** (A, `user.a`). Mở "Bảng điều hành" của "Cơ sở vật chất xã". Dưới khối "Diện tích nhà làm việc
   của xã", bấm "Xem cách tính", rồi "Nguồn dữ liệu".
   - Thấy: câu truy vấn đã chạy; sơ đồ từ view tính số xuống tới bảng cơ sở, tòa nhà, phòng và biên chế.
   - Bài kiểm: `dashboard.spec.ts`, `lineage.spec.ts`.
   - Nếu hỏng: chỉ ảnh [nguon-du-lieu.png](assets/screens/nguon-du-lieu.png).
10. **Bấm số ra dòng nguồn** (cửa sổ B, đăng xuất rồi đăng nhập lại `manager.a` nếu phiên hết). Trên "Bảng điều hành",
    bấm một số khác 0 trong khối "Phân công cơ sở" hay "Dữ liệu cơ sở còn thiếu".
    - Thấy: danh mục mở với đúng các cơ sở tạo nên số đó.
    - Bài kiểm: `drilldown.spec.ts`.
    - Nếu hỏng: số 0 mở danh sách rỗng; chọn khối khác.
11. **Nhật ký không sửa lén được** (C, `admin.tinh`). Nhóm "Chung", "Nhật ký thay đổi". Bấm "Xem trước, sau" ở một
    dòng, rồi "Kiểm chuỗi băm".
    - Thấy: mỗi lần sửa có ai, lúc nào, trước và sau; trang báo "Nguyên vẹn, N dòng". Quản trị chỉ thấy dòng của đơn
      vị mình.
    - Bài kiểm: `audit.spec.ts` (với quản trị xã Thanh Đông), `make smoke` (`audit_reader.sql`).
    - Nếu hỏng: chạy `make audit-verify` ở terminal.

## 10–13 phút: [I] Trí tuệ số và quyền

12. **Trợ lý theo quyền của người hỏi** (A, `user.a`). Mở "Hỏi chung", bấm câu mẫu "Xã mình vượt bao nhiêu m²?":
    phần "Số liệu" có bảng kết quả, mục "Chi tiết" hiện đúng câu đã chạy bằng quyền của `user.a`. Gõ "Xã mình có
    mấy cơ sở dôi dư?", bấm "Hỏi": câu trả lời mở đầu bằng dòng "Phạm vi: …". Gõ "Xã Thanh Tây có bao nhiêu cơ sở?",
    bấm "Hỏi".
    - Thấy: câu cuối bị từ chối trong hộp "Trợ lý không trả lời phần dữ liệu": "Câu hỏi cần dữ liệu ngoài phạm vi tài
      khoản của bạn được xem. Không có dữ liệu nào được trả." Mô hình chỉ dịch câu hỏi; bộ luật trong mã quyết định. Mở
      tab Network của trình duyệt, phản hồi của `routed-questions` có `data.decision` với `kind` `K2` và `codes`
      `["U1"]` (tên đơn vị không đọc được). Lời từ chối giống nhau dù dữ liệu đó có hay không.
    - Bài kiểm: câu mẫu: `assistant-routed.spec.ts` (trên mục mẫu của lõi). Bộ luật: `make test`
      (`test_intent_rules.py`, `test_intent_eval_set.py` với bộ câu `apps/facilities-commune/tests/assistant-intents/user.yaml`, câu
      `other-unit`). Câu gõ tự do chưa có bài e2e, vì CI không có mô hình; hai câu trên là câu đã hỏi với mô hình tại
      chỗ (`live: true` trong bộ câu).
    - Nếu hỏng: mô hình chậm hay báo chưa bật thì dùng câu mẫu (không cần mô hình), mở `user.yaml` chỉ câu
      `other-unit` và mã `U1`, nói đó là điều `make test` kiểm.
13. **Hỏi văn bản có căn cứ** (A). Cũng ở "Hỏi chung", hỏi "Phòng làm việc quy định tại Nghị định là phòng theo
    thiết kế hay theo cơ cấu tổ chức?", rồi câu ngoài văn bản "Lương cơ sở hiện nay là bao nhiêu?".
    - Thấy: câu đầu có câu trích nguyên văn và mã đoạn làm căn cứ, "Chi tiết" ghi "Đã hỏi trong văn bản" và mô hình
      đã trả lời; câu sau hiện "Trợ lý không tìm thấy căn cứ để trả lời câu này.", "Chi tiết" ghi lý do: không tìm
      thấy đoạn nào làm căn cứ. Theo ý định, mô hình chọn đường cho từng câu;
      câu đi đường khác thì bấm "Hỏi trong văn bản". Chỉ hỏi các câu đã trả lời đúng trong [lượt đo ngày 2026-11-28](assistant-eval/2026-11-28-qwen3.5-4b.md).
    - Bài kiểm: `assistant-routed.spec.ts` (câu ngoài văn bản bị từ chối ở bước tìm); trả lời bằng mô hình: lượt đo trên.
    - Nếu hỏng: hỏi câu ngoài văn bản ở mục mẫu "Hỏi chung mẫu" (không cần mô hình; mẫu chính quyền không đưa nó lên
      menu, mở thẳng `/apps/core/ask-routed-example`) rồi mở [docs/assistant-eval.md](assistant-eval.md).
14. **Quản trị chọn cách đăng nhập theo tư vấn** (C, `admin.tinh`). Nhóm "Chung", "Đăng nhập". Bấm "Chọn Xã Thanh
    Đông (Tỉnh Thanh Lam)". Đọc phần "Tư vấn". Chọn "OTP cho mọi người của đơn vị", bấm "Áp dụng", đọc hộp "Đổi cách
    đăng nhập", bấm "Áp dụng".
    - Thấy: "Nên chọn: …" kèm từng lý do và điều đổi lại; tư vấn tính theo luật cố định, không dùng mô hình. Dòng mới
      ở "Nhật ký đổi"; phiên đang mở của `user.a` không bị cắt.
    - Bài kiểm: `login-policy.spec.ts` (cùng luồng khi cho phép Passkey ở Tỉnh Thanh Lam).
    - Nếu hỏng: chỉ ảnh [trang-cach-dang-nhap.png](assets/screens/trang-cach-dang-nhap.png).

## 13–15 phút: lõi, bốn nguyên lý và định hướng phát triển

15. **Zero-trust gắn GitOps** (terminal). `curl -i -X POST http://tinh.localhost:9080/v1/graphql` không token nhận
    401. Console của Keycloak, Hasura chỉ mở ở `127.0.0.1`. CI chạy diễn tập khôi phục trên máy trắng
    (`make restore-drill`, [restore-drill.md](restore-drill.md)), `make heal-check`, phát hành theo tag kèm
    `SHA256SUMS`; quét bí mật trên mỗi pull request, quét lỗ hổng image trước mỗi bản phát hành.
    - Bài kiểm: `make smoke`; CI.
    - Nếu hỏng: không có terminal thì chỉ dòng `make smoke` trong bảng bằng chứng của README.
16. **Hội tụ IT/OT** (cửa sổ C rồi B). Ở C, đăng xuất rồi đăng nhập `admin.a` (quản trị xã Thanh Đông); mở "Giả lập
    thiết bị", bấm "Độ ẩm 78%" trên thẻ `archive-01`. Sau thời gian giữ của bản demo (`IOT_HOLD_SECONDS_MAX`), ở cửa
    sổ B (`manager.a`) mở "Việc của tôi": có việc "Kiểm tra kho lưu trữ". Bấm "Bình thường" để thiết bị gửi lại số đo thường.
    - Thấy: thẻ ghi "Đang gửi giá trị ép" và "78% (ép)"; số đo đi qua MQTT bằng tài khoản của thiết bị, luật của gói
      mở hồ sơ cho đúng xã ([ADR 0104](adr/0104-simulator-demo-controls.md)).
    - Bài kiểm: `device-simulator.spec.ts` (chỉ chạy khi bật), `make smoke` (bộ giả lập, luật mẫu).
    - Nếu hỏng: ở terminal của checkout chính quyền chạy `make simulate ARGS="--set xa-a/archive-01:humidity=78"`.
17. **Hai nguyên lý còn lại**, nói bằng bảng của README: tách dữ liệu theo vòng đời (kho lạnh Parquet có kiểm băm, ghi rõ
    lịch chạy mỗi đêm chưa chạy trên lõi thật); quản trị dữ liệu (bước 9 tới 11).
18. **Định hướng phát triển**: mở [roadmap.md](roadmap.md), chọn hai, ba dòng gần đề nhất. Mỗi dòng ghi phần đã có
    hôm nay và hướng làm.
    - Nếu hỏng: mở `docs/roadmap.md` trên trang repo.

## Nếu còn thời gian

Mỗi màn hình dưới đây có bài kiểm riêng và ảnh trong `assets/screens/`.

- **Thiết kế biểu mẫu** (C, `admin.tinh`): ứng dụng "Ổ đĩa đơn vị", mở "Tạo thư mục của tôi", bấm "Thiết kế biểu
  mẫu"; kéo một trường sang phần mới, xem "Xem trước". Không bấm "Lưu" (`form-designer.spec.ts`).
- **Phân cấp thẩm quyền** (C): "Phân cấp thẩm quyền", ô "Đơn vị" chọn "Xã Thanh Nam (Tỉnh Thanh Lam)"; đọc các dòng
  và vai trò gói cho chọn, không lưu (`authorities.spec.ts`).
- **Tìm trong mọi ứng dụng** (A): gõ "tru so" không dấu vào ô tìm trên thanh trên cùng, nhấn Enter (`search.spec.ts`).
- **Che dữ liệu cá nhân** (A và B): điện thoại liên hệ của cơ sở hiện dạng `09** *** 678` với `user.a`, đủ số với
  `manager.a` (`personal-data.spec.ts`).
- **Kho dữ liệu** (B, đăng nhập `leader.tinh`): nhóm "Chung", "Kho dữ liệu", "Phạm vi" chọn "Các đơn vị con"; số dựng
  mỗi đêm nên bản cài mới có thể chưa có số (`lake.spec.ts`).
- **Người dùng, giám sát trợ lý** (đăng nhập `admin.a` ở B): "Người dùng" tạo tài khoản với mật khẩu tạm hiện một lần
  (`users.spec.ts`); "Giám sát trợ lý" có lượt bị từ chối ở bước 12 với lý do "Ngoài phạm vi tài khoản"
  (`assistant-runs.spec.ts`).
- **Dựng doanh nghiệp mới** (máy trắng riêng, chuẩn bị trước): `make install PRESET=blank` in địa chỉ `/setup` và mã
  thiết lập. Mở `/setup`, nhập mã, đặt tên "Công ty Điện lạnh Bắc Hà", chọn "Kho", "Vận hành hiện trường", "Công
  văn", tạo `admin.bacha`, bấm "Hoàn tất"; đăng nhập bằng mật khẩu tạm, đặt mật khẩu mới, thấy đúng ba gói. Mở lại
  `/setup` thì trang báo đã khóa. Mỗi bản cài trắng chỉ thiết lập được một lần (`setup.spec.ts`).
- **Gói mới từ một tệp khai báo** (terminal ở checkout thứ nhất, cửa sổ A): `cp -r docs/examples/meeting-rooms apps/`,
  mở `apps/meeting-rooms/model.yaml` đọc hai thực thể và quyền, rồi `make model-gen APP=meeting-rooms` và `make
  app-install APP=meeting-rooms` (khoảng 20 giây). Tải lại trang: ô "Chọn ứng dụng" có "Đặt phòng họp" với hai danh mục
  "Phòng họp", "Lượt đặt phòng" và mục "Hỏi dữ liệu", sinh từ tệp đó, không viết mã giao diện (ADR 0088).
- **Điện thoại**: mở bản cài trên điện thoại hay chế độ thiết bị của trình duyệt; menu mở bằng nút góc trái. Cài lên
  màn hình chính cần HTTPS (`pwa.spec.ts` kiểm manifest và service worker).

## Sau buổi demo

Cửa sổ C: đăng xuất, đăng nhập lại `admin.tinh`; ở "Cơ sở nhà, đất", bấm "Chỉnh sửa", "Về mặc định", "Lưu"; ở nhóm "Trường tùy chỉnh", bấm
"Xóa" ở trường "Cấp công trình" rồi xác nhận "Xóa trường". Ở "Đăng nhập", chọn lại "OTP chỉ cho người duyệt (mặc
định)" cho Xã Thanh Đông rồi áp dụng; không trả lại thì `user.a` gặp trang cài OTP ở lần đăng nhập sau. Cửa sổ D: kiểm
mọi gói trên "Ứng dụng" đang bật.
Đã cài gói mẫu "Đặt phòng họp" thì gỡ ở checkout thứ nhất: `make app-uninstall APP=meeting-rooms CONFIRM=yes`, rồi
`rm -r apps/meeting-rooms`.
