<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Gói công văn (`correspondence`)

Gói Tầng 3 dùng chung, không gắn ngành: sổ văn bản đến và sổ văn bản đi của một đơn vị. Cùng gói cài cho chính quyền
và cho doanh nghiệp. Gói chỉ gồm tệp khai báo ([ADR 0022](../../docs/adr/0022-declarative-packages.md)); lý do của
từng lựa chọn ở [ADR 0106](../../docs/adr/0106-correspondence-package.md). Gói đã qua `make check-fast`; smoke và e2e
chưa chạy trên lõi thật.

## Bố cục

```
app.yaml             khai báo gói: lược đồ, Hasura, quy trình, bảng phân cấp, menu
schema/migrations/   bảng settings, doc_types, incoming, outgoing, tệp của hai sổ; view outgoing_references; tìm toàn văn
hasura/tables.yaml   bảng đăng ký và quyền theo tenant
catalog/             "Văn bản đến", "Văn bản đi", "Loại văn bản và ký hiệu", "Chữ viết tắt của đơn vị"
forms/               vào sổ văn bản đến, lập văn bản đi, thêm loại văn bản, đặt chữ viết tắt
bpmn/, workflows/    quy trình xử lý văn bản đến và biểu mẫu từng bước
authorities/         vai trò bút phê mặc định (manager), đổi được theo đơn vị
cases/               "Văn bản đã trình" cho văn thư
seed/                dữ liệu demo hư cấu: demo.yaml (xã Thanh Đông, xã Thanh Tây), dien-mat-troi.yaml (tenant dmt)
tests/smoke.sh       kiểm qua cổng; bộ cài gói không đọc tests/
```

## Cách dùng

1. Quản trị đơn vị đặt chữ viết tắt của đơn vị (như UBND) và loại văn bản (chữ viết tắt QĐ, TB...; công văn để
   trống).
2. Văn thư vào sổ văn bản đến, đính kèm bản quét, bấm "Trình lãnh đạo".
3. Lãnh đạo mở việc "Bút phê văn bản đến" ở "Việc của tôi", ghi ý kiến, giao cho cán bộ hay lãnh đạo, chọn hạn.
4. Người được giao thấy việc "Xử lý văn bản đến" kèm hạn, mở văn bản, đính kèm kết quả, ghi kết quả, hoàn thành. Hồ
   sơ được niêm phong.
5. Văn bản đi: cán bộ lập bản nháp, đính kèm dự thảo; một lãnh đạo khác người lập bấm "Phát hành", gõ số và ngày. Số
   và ký hiệu hiện ở chi tiết, như `05/QĐ-UBND` hay `12/UBND-VP`.

## Luật

| Ai | Được làm | Chặn ở |
|---|---|---|
| `user` | Vào sổ văn bản đến, sửa dòng mình vào sổ; lập, sửa bản nháp văn bản đi của mình; đính kèm tệp | Quyền Hasura |
| `manager` | Phát hành bản nháp do người khác lập, thành người ký; bút phê (theo bảng phân cấp) | Quyền Hasura, CSDL (`outgoing_four_eyes`), workflow-api |
| `tenant_admin` | Chữ viết tắt, loại văn bản; vào sổ, lập nháp (bộ nạp demo); xóa dòng | Quyền Hasura |
| Mọi vai trò | Số đến không trùng trong năm của ngày đến; số văn bản đi không trùng trong năm ban hành; văn bản đã phát hành không sửa được; tệp đã đính kèm không sửa, xóa được | CSDL, quyền Hasura |
| Người trình | Không tự bút phê, không đặt sẵn vai trò xử lý hay hạn | workflow-api (người lập không tự duyệt, trường của bước) |

Cấu trúc số, ký hiệu theo Nghị định 30/2020/NĐ-CP về công tác văn thư, bản đăng trên
[vanban.chinhphu.vn](https://vanban.chinhphu.vn/default.aspx?pageid=27160&docid=199378): Điều 15 khoản 1 (số văn bản
đi liên tiếp trong năm), Điều 22 khoản 2 (số đến), Điều 23 khoản 4 (ý kiến chỉ đạo, người nhận, thời hạn), Phụ lục I
Phần I Mục II khoản 3 (ký hiệu, kể cả công văn), Phụ lục III (chữ viết tắt tên loại). Nghị định áp dụng cho cơ quan,
tổ chức nhà nước và doanh nghiệp nhà nước (Điều 2); org khác đặt chữ viết tắt theo quy định của mình.

## Chưa có ở bản này

- Cấp số tự động: số do văn thư, lãnh đạo gõ, CSDL chỉ chặn trùng.
- Chọn người xử lý ngay trong biểu mẫu bút phê: bút phê giao theo vai trò (cán bộ, lãnh đạo); sau đó lãnh đạo hay
  người có vai trò của bước giao việc xử lý cho một người trong đơn vị ở phần "Người làm" của màn hình việc (ADR 0111).
  Giao cho một bộ phận chưa có.
- Trạng thái xử lý trên dòng của sổ: quy trình không ghi vào bảng của gói; xem ở "Văn bản đã trình" hay khối cùng tên
  trong chi tiết văn bản (chỉ người trình thấy).
- Ký số, liên kết bấm sang hồ sơ của gói khác (ô "Trả lời văn bản" là chữ tự do).
- Dữ liệu demo không có tệp, hồ sơ bút phê hay văn bản đã phát hành (bộ nạp chỉ ghi bảng bằng quản trị đơn vị).
