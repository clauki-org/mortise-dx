<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0112. Bề rộng biểu mẫu theo bố cục, hai trường một dòng đo theo phần chứa

- Trạng thái: Chấp nhận
- Ngày: 2026-12-03
- Bổ sung: [ADR 0050](0050-catalog-tones-cards-form-help.md), [ADR 0096](0096-form-designer.md)

## Bối cảnh

ADR 0050 giữ mọi biểu mẫu một cột rộng tối đa 640px để mắt không đi ngang xa giữa nhãn và ô. ADR 0096 thêm phần
(`section`) và hai trường một dòng (`width: half`). Trong khung 640px, hai ô một dòng còn khoảng 300px mỗi ô, và trên
màn hình rộng biểu mẫu nhiều phần như "Lập phiếu công tác" vẫn là một cột hẹp giữa trang. Hộp thoại thêm dòng của danh
mục cố định cỡ `lg`, hẹp hơn trang riêng.

Chỗ chia đôi đang theo bề rộng màn hình (`sm`). Cùng một biểu mẫu nằm ở trang riêng, trong hộp thoại hay ở cột hẹp của
màn hình xử lý việc; theo màn hình thì cột hẹp cũng chia đôi và ô bị ép quá nhỏ.

Biểu mẫu của bước quy trình (rjsf theo schema của bước) chưa có cách đặt hai trường một dòng.

## Quyết định

- Biểu mẫu có phần hay có trường `width: half` rộng theo khung nội dung, tối đa 1040px, ở trang riêng và trong hộp thoại
  của danh mục (`formMaxWidth`). Biểu mẫu chỉ một cột giữ 640px như ADR 0050.
- Hai trường chia đôi khi phần chứa chúng (khung phần hay biểu mẫu) rộng từ 360px, đo bằng container query thay vì bề
  rộng màn hình. Mỗi ô còn khoảng 170px, đủ cho nhãn ngắn và ô ngày; điện thoại 390px xếp chồng.
- Biểu mẫu của bước nhận `"ui:width": "half"` trong `ui` của trường, cùng quy ước và cùng template với biểu mẫu của
  gói. Bước tự đặt `"ui:order"` thì giữ cách vẽ một cột của rjsf.

## Hệ quả

- Biểu mẫu nhiều phần dùng hết bề ngang trên màn hình rộng; biểu mẫu một cột không đổi.
- Trên màn hình 1280px, khung nội dung (trừ thanh bên 260px) hẹp hơn 1040px nên biểu mẫu chiếm hết khung; trần chỉ
  có tác dụng trên màn hình rộng hơn. 1040px là con số chọn, chưa đo với người dùng.
- Bước quy trình muốn hai trường một dòng thì khai trong `workflows/*.yaml` của gói; chưa bước nào của gói mẫu khai.
