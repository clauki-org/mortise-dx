<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0107. Phiếu công tác an toàn điện: phần cấp phiếu là dòng không sửa được, các phần sau là bước của hồ sơ niêm phong

- Trạng thái: Chấp nhận
- Ngày: 2026-12-02
- Bổ sung: [ADR 0067](0067-field-operations-package.md)

## Bối cảnh

Công ty điện mặt trời hư cấu (tenant `dmt`) cần phiếu công tác cho việc làm trên thiết bị điện, có vai trò tách bạch
và các bước theo đúng thứ tự của quy định an toàn điện hiện hành. Gói `field-ops` chỉ gồm tệp khai báo (ADR 0022):
không viết trigger hay hàm SQL, quy trình không ghi được dòng (ADR 0067).

Ví dụ: `manager.dmt` lập phiếu PCT-001 thay quạt bộ biến tần BT-01 rồi giao phiếu; người cho phép mở phiếu, thấy công
suất mới nhất của công tơ cùng điểm, xác nhận đã cắt điện, tiếp đất, treo biển; `user.dmt` (chỉ huy trực tiếp) nhận
nơi làm việc, làm xong thì rút người và trả nơi làm việc; người cho phép khóa phiếu; người cấp phiếu kiểm tra hoàn
thành. `manager.dmt` bấm "Cho phép" trên phiếu của chính mình thì bị từ chối.

### Văn bản quy định

QCVN 25:2025/BCT, Quy chuẩn kỹ thuật quốc gia về an toàn điện, ban hành kèm Thông tư 41/2025/TT-BCT ngày 22/6/2025
của Bộ Công Thương, hiệu lực từ 08/8/2025, thay QCVN 01:2020/BCT. Nguồn đã đọc ngày 2026-12-02:

- Trang văn bản, trạng thái "Đã có hiệu lực":
  https://moit.gov.vn/van-ban-phap-luat/thong-tu-quy-chuan-ky-thuat-quoc-gia-ve-an-toan-dien.html
- Thông báo ban hành và tệp toàn văn đính kèm (bản Word, chưa đối chiếu với bản PDF có chữ ký):
  https://moit.gov.vn/tin-tuc/thong-bao/bo-cong-thuong-ban-hanh-thong-tu-quy-chuan-ky-thuat-quoc-gia-ve-an-toan-dien.html,
  https://moit.gov.vn/upload/2005517/fck/files/2_1__QCVN_ve_ATD_78b70.doc
- Ngày hiệu lực đối chiếu thêm ở
  https://luatvietnam.vn/dien-luc/thong-tu-41-2025-tt-bct-quy-chuan-ky-thuat-quoc-gia-ve-an-toan-dien-cua-bo-cong-thuong-403895-d1.html

Không mở được thuvienphapluat.vn (trả 403) và không tìm thấy trang của Thông tư này trên vbpl.vn. Chưa thấy văn bản
nào sửa QCVN 25:2025/BCT.

Quy chuẩn đánh số liền trong phần "III. Quy định về quản lý": "III.VI. Phiếu công tác, Lệnh công tác" (mục 42 tới 55),
"III.VII. Thực hiện công tác" (56 tới 62), "III.VIII. Kết thúc công tác" (63 tới 65). Những điều bản thiết kế dựa vào:

| Nội dung | Mục |
|---|---|
| Người cấp phiếu "lập phiếu công tác ... cho đơn vị công tác"; người cho phép "thực hiện thủ tục cho phép đơn vị công tác vào làm việc khi hiện trường công tác đã đảm bảo an toàn về điện"; người chỉ huy trực tiếp phân công, chỉ huy, giám sát nhân viên | 3.8, 3.11, 3.10 |
| Mỗi đơn vị công tác một phiếu cho một công việc; phiếu viết ra giấy "hoặc qua các phần mềm điện tử" | 42.2, 42.3 |
| Phiếu có hiệu lực từ lúc người chỉ huy trực tiếp ký nhận và thống nhất với người cho phép tới lúc người chỉ huy trực tiếp ký kết thúc; lưu ít nhất 15 ngày kể từ ngày kết thúc | 44.1 |
| Theo phiếu công tác: việc "phải thực hiện các biện pháp kỹ thuật an toàn chuẩn bị chỗ làm việc", gồm làm việc không có điện, ở gần phần có điện, có điện; theo lệnh công tác: làm việc ở xa nơi có điện và "các công việc với điện hạ áp do Thủ trưởng đơn vị quy định" | 45.1, 45.2 |
| Nội dung tối thiểu: số phiếu; họ tên người cấp phiếu, người lãnh đạo công việc (nếu có), người giám sát an toàn điện (nếu có), người cho phép, người chỉ huy trực tiếp; danh sách nhân viên; nội dung, địa điểm, thời gian; điều kiện (cắt điện hay không, gần nơi có điện); phạm vi; biện pháp an toàn; cảnh báo nguy hiểm; kết thúc và giao trả hiện trường; khóa phiếu. Mẫu ở Phụ lục A | 46 |
| Người cấp phiếu "kiểm tra và ký/xác nhận điện tử hoàn thành phiếu công tác" sau khi nhận lại | 48.3 |
| Người cho phép "ký/xác nhận điện tử cho phép vào làm việc và bàn giao nơi làm việc"; ký tiếp nhận lại nơi làm việc khi xong việc và "ký khóa Phiếu công tác" | 50.3, 50.4 |
| Người chỉ huy trực tiếp chỉ phân công nhân viên vào làm sau khi được người cho phép cho phép | 52.3 |
| Trước khi bàn giao: kiểm tra việc đã xong, ra lệnh rút người, tháo biện pháp an toàn của đơn vị công tác, kiểm số người và dụng cụ, cấm quay lại; rồi người chỉ huy trực tiếp ký kết thúc và bàn giao cho người cho phép | 63, 64 |
| Phụ lục A: phần 2 "Thủ tục cho phép công tác", phần 3 "Tiếp nhận nơi làm việc", phần 6.1 người chỉ huy trực tiếp trả nơi làm việc, phần 6.2 người cho phép ký "phiếu công tác đã khóa lúc ...", rồi người cấp phiếu ký "Đã kiểm tra hoàn thành phiếu" | Phụ lục A |
| Tạm dừng: giữ nguyên biện pháp an toàn khi gián đoạn; làm nhiều ngày thì mỗi ngày người cho phép và người chỉ huy trực tiếp kiểm tra lại và làm lại thủ tục cho phép | 60, 61.1, 65.2 |

Kiêm nhiệm: tìm trong toàn văn các cụm "kiêm", "một người", "đảm nhiệm", "đồng thời", "không được", "thay thế" không
thấy điều nào cấm hay cho một người giữ hai trong ba chức danh người cấp phiếu, người cho phép, người chỉ huy trực
tiếp. Chỉ người giám sát an toàn điện "không được làm thêm nhiệm vụ khác" (51.2). Quy tắc người cấp phiếu không tự cho
phép và không tự khóa phiếu của mình là giả định của bản demo theo yêu cầu của #388, không phải trích từ quy chuẩn. Số bản phiếu và ai
giữ bản nào: quy chuẩn không nêu.

### Lựa chọn

| Câu hỏi | Lựa chọn | Đánh giá |
|---|---|---|
| Phiếu nằm ở đâu | Chỉ trong biến của hồ sơ | Biến người lập gửi không vào băm niêm phong (ADR 0053), nên nội dung phiếu không được bảo vệ |
| | Dòng của gói cho phần cấp phiếu, bước của hồ sơ cho các phần sau | Nội dung phiếu ở bảng, mỗi chữ ký sau là một bước có người làm, thời điểm, ý kiến vào băm |
| Phiếu đã khóa không sửa được | Trigger từ chối UPDATE khi hồ sơ đã niêm phong | Gói khai báo không viết được trigger; gói cũng không biết hồ sơ nào là của phiếu nào |
| | Không vai trò nào có quyền sửa, xóa phiếu từ lúc cấp | Khai báo được; sửa phiếu đã ký vốn không đúng thủ tục, sai thì lập phiếu mới |
| Người cấp phiếu không tự cho phép | Bảng phân cấp cho bước cho phép | workflow-api đòi OTP với mọi vai trò ở bước theo bảng phân cấp, tài khoản nhân viên demo không có OTP |
| | Người lập không tự làm bước cho phép và bước khóa phiếu | Có sẵn; chặn đúng người lập hồ sơ |

## Quyết định

- **Bảng `work_permits`** giữ phần 1 của Phụ lục A và mục 46: số phiếu, điểm và thiết bị (khóa ngoại ghép kèm tenant),
  nội dung, phạm vi, điều kiện (ba giá trị theo 45.1.1 tới 45.1.3), biện pháp an toàn, cảnh báo, đơn vị công tác, họ
  tên các chức danh, nhân viên, từ ngày tới ngày, `issued_by` lấy từ token. Chỉ `manager` (người cấp phiếu) và `tenant_admin` (bộ nạp dữ liệu demo) thêm
  được; không vai trò nào sửa hay xóa. CHECK từ chối họ tên người cho phép trùng người cấp phiếu.
- **View `work_permit_list`** cho danh mục, thêm tên điểm và `reading_device`: tên trên MQTT của chính thiết bị nếu nó
  gửi số đo, không thì công tơ đầu tiên của cùng điểm.
- **Quy trình `work-permit`** (`mortise:seal="true"`), lập từ nút "Giao phiếu cho người cho phép" trên chi tiết phiếu.
  Năm bước theo Phụ lục A: `allow` (phần 2, cho phép hay không cho phép), `receive` (phần 3), `finish` (phần 6.1, rút
  người, trả nơi làm việc), `lock` (phần 6.2, khóa phiếu), `review` (người cấp phiếu kiểm tra hoàn thành). `allow` và
  `lock` có quy tắc người lập không tự duyệt; bốn bước đầu cho vai trò `user`, bước cuối cho `manager`. Hồ sơ kết thúc
  thì workflow-api niêm phong.
- **Hội tụ IT/OT** bằng khối số đo có sẵn (ADR 0105) trên chi tiết phiếu, tiêu đề ghi rõ là "để đối chiếu": số đo
  không chứng minh thiết bị đã cắt điện. Bước cho phép nhắc người cho phép mở phiếu để xem.
- **Mục menu**: "Phiếu công tác" (mọi người), "Lập phiếu công tác" (biểu mẫu, `manager`), "Phiếu công tác đã giao"
  (theo dõi hồ sơ, `manager`).

## Hệ quả

- Nội dung phiếu không đổi qua API từ lúc cấp, và mọi chữ ký sau đó có băm niêm phong khi hồ sơ kết thúc. CSDL chưa tự
  từ chối lệnh UPDATE của người có quyền trên chính CSDL; nhật ký (ADR 0009) ghi lại lệnh đó. Muốn chặn ở CSDL cần một
  hàm của nền tảng kiểu `platform.row_version_attach` cho bảng chỉ thêm.
- Phiếu và hồ sơ nối nhau bằng biến `permitId` do trình duyệt gửi lúc lập hồ sơ, như `excessM2` của gói xã. Người bấm
  nút là người lập hồ sơ: nhân viên khác bấm thay thì quy tắc này bảo vệ người đó, không bảo vệ người cấp phiếu.
  workflow-api chưa giới hạn ai được lập hồ sơ của một quy trình.
- Trạng thái của phiếu (đang chờ cho phép, đang làm, đã khóa) chỉ có ở hồ sơ, không hiện trên danh mục phiếu: quy
  trình không ghi được dòng. Người cấp phiếu xem ở "Phiếu công tác đã giao"; người làm bước xem ở bảng việc.
- Biến chép từ phiếu lúc lập hồ sơ (nội dung, biện pháp, họ tên) không vào băm; bản gốc ở bảng.
- Nền tảng không chặn một người làm hai bước khác nhau, nên người cho phép và người chỉ huy trực tiếp có thể là một tài
  khoản; quy chuẩn cũng không cấm. Bước `review` cho mọi `manager`, không riêng người cấp phiếu.
- Bảng việc chưa vẽ nút mở dòng của bước (`record` trong khai báo bước), nên người cho phép tự mở phiếu ở mục "Phiếu
  công tác" để xem số đo; muốn thấy số đo ngay trên bước cần sửa Tầng 2.
- Một phiếu giao được nhiều lần, mỗi lần thành một hồ sơ riêng: gói không biết phiếu đã có hồ sơ chưa. Người cho phép
  thấy số phiếu trên bước và từ chối hồ sơ thừa.
- Thời gian làm việc trên phiếu chỉ có ngày, trong khi mục 46.10 ghi "giờ, ngày, tháng và năm": biểu mẫu chưa có kiểu
  ngày giờ. Giờ thật của từng bước nằm trong hồ sơ (lúc hoàn thành bước). Đã có giờ từ
  [ADR 0110](0110-datetime-field-and-case-status-column.md).
- Chưa có: lệnh công tác, tạm ngừng, cho phép lại mỗi ngày khi làm nhiều ngày, đổi người trong đơn vị công tác, di
  chuyển nơi làm việc, in phiếu theo mẫu Phụ lục A. Họ tên chức danh là chữ tự do, chưa khai là dữ liệu cá nhân
  (ADR 0094), như người thực hiện của phiếu công việc.
- Phiếu đã cấp không xóa được qua API, nên smoke dọn bằng psql trong máy chủ và e2e để lại phiếu thử của mình. Giữ ít
  nhất 15 ngày (mục 44.1) do người vận hành lo; gói chưa có hạn giữ.
- Dữ liệu demo có ba tài khoản: `manager.dmt` cấp phiếu, `admin.dmt` hay `user.dmt` cho phép (mọi tài khoản có vai trò
  `user`), `user.dmt` chỉ huy trực tiếp.
