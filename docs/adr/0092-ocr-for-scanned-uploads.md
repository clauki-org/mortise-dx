<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0092. Nhận dạng chữ (OCR) ảnh và PDF scan tải lên, làm căn cứ cho trợ lý hỏi văn bản

- Trạng thái: Đề xuất
- Ngày: 2026-12-01

## Bối cảnh

Văn bản ở đơn vị thường đến dưới dạng bản scan: ảnh chụp hay PDF chỉ có ảnh. Tệp tải lên qua `/v1/files` (ADR 0010)
được quét mã độc rồi lưu, nhưng không ai tìm được chữ trong đó, và trợ lý hỏi văn bản (ADR 0021) chỉ đọc văn bản gói
khai ở `knowledge`. Không gian [I] của đề có "Động cơ nhận dạng và bóc tách văn bản (OCR)".

Ràng buộc: chạy tại chỗ, nội dung tệp không rời máy chủ; giấy phép OSI; phiên bản ghim; lỗi nhận dạng không được chặn
việc tải lên; chữ tách theo tenant như tệp.

Đã xét:

- **Động cơ.** Tesseract 5 (Apache-2.0) có dữ liệu tiếng Việt `vie` trong bộ `tessdata_fast` (Apache-2.0, theo tệp
  copyright của gói Debian `tesseract-ocr-vie` 1:4.1.0-2). Debian trixie, hệ của image Python mà các dịch vụ tự viết đã
  dùng, đóng gói cả hai. Thử ngày 2026-12-01 trên máy phát triển (Tesseract 5.5.0, `vie` 4.1.0): ảnh một câu tiếng
  Việt cỡ 14pt vẽ bằng `text2image` được đọc lại đúng từng dấu, kết quả đã ở dạng NFC. Chưa đo trên văn bản scan thật.
- **PDF.** Tesseract không đọc PDF. Thư viện Python chuyển PDF thành ảnh chạy chung tiến trình với mã của dự án nên phải
  qua bộ kiểm giấy phép thư viện (ADR 0039); Pillow, thư viện ảnh thường đi kèm, ghi `License-Expression: MIT-CMU`
  (đọc trong METADATA của Pillow 13.0.0 ngày 2026-12-01), mã mà danh sách SPDX không đánh dấu OSI. Chọn `pdftoppm` và
  `pdfinfo` của Poppler (GPL-2.0 hay GPL-3.0), chạy thành chương trình riêng bằng lệnh, không liên kết mã, như ClamAV.
  Pillow chỉ có trong nhóm dev của dịch vụ, để bài kiểm dựng PDF ảnh; image không cài nó.
- **Chỗ chạy.** Trong files-api thì tải lên phải chờ nhận dạng, hay files-api phải tự giữ hàng chờ và tiến trình con;
  một dịch vụ riêng thì lõi không đổi. Chọn dịch vụ riêng ở `platform/services/ocr`, đúng chỗ AGENTS.md đã ghi là kế
  hoạch.
- **Nơi trợ lý đọc chữ.** Ghi chữ vào `platform.knowledge_documents` và `knowledge_passages` thì không phải sửa trợ lý,
  nhưng bộ cài gói xóa văn bản theo chủ sở hữu, dịch vụ nhận dạng phải có quyền ghi lên kho văn bản đã soát, và câu
  trích không còn phân biệt được văn bản đã soát với chữ máy đọc. Chọn bảng riêng, trợ lý đọc thêm nguồn này.

## Quyết định

1. Dịch vụ `ocr` (Python, chỉ boto3 và pg8000) trong profile compose `ocr`, bật bằng `make ocr-up`. Profile riêng như
   `ai`: nhận dạng tốn CPU, lõi chạy đủ khi không có nó. Image dựng từ `python:3.13.18-slim-trixie`, cài `tesseract-ocr`
   5.5.0-1+b1, `tesseract-ocr-vie` 1:4.1.0-2, `poppler-utils` 25.03.0-5+deb13u4 và `fonts-liberation` 1:2.1.5-3
   (OFL-1.1) từ kho Debian, ghim đúng bản. Phông Liberation chỉ để `text2image` vẽ ảnh mẫu cho bước smoke. Dịch vụ không
   mở cổng nào.
2. Hàng chờ là chính `core.files`: tệp trạng thái `clean` (chỉ có dòng sau khi quét sạch), kiểu khai là ảnh hay PDF,
   chưa có dòng trong `platform.file_texts`. Tải lên không biết tới dịch vụ này, nên dịch vụ chết hay chưa bật thì tệp
   vẫn lưu được; tệp tải lên lúc chưa bật được nhận dạng khi bật. Dịch vụ đọc nội dung từ SeaweedFS bằng khóa
   `<tenant>/<id>`, xác định loại tệp từ các byte đầu (kiểu khai do trình duyệt đặt) rồi gọi Tesseract, Poppler bằng
   subprocess, không qua shell, có thời gian chờ, giới hạn số trang và số ký tự. Mọi PDF đều được nhận dạng, kể cả PDF
   đã có lớp chữ: tách PDF scan khỏi PDF có chữ cần đọc lớp chữ và đặt ngưỡng chưa đo, còn nhận dạng lại một PDF có
   chữ chỉ tốn CPU. Lỗi kho tệp hay CSDL thì tệp được trả về hàng chờ và nhận lại sau một phút.
3. `platform.file_texts` (migration `20261206120000`): một dòng mỗi tệp, tenant và tên chép từ dòng của tệp, trạng
   thái `working`, `done`, `skipped` (không phải ảnh hay PDF, không thấy chữ), `failed` (kèm lý do), chữ từng trang
   (`pages`), động cơ đã dùng. Có nhật ký thay đổi (ADR 0009). Vai trò CSDL `ocr` chỉ đọc vài cột của `core.files` và
   đọc, thêm, sửa dòng của bảng này. Tệp làm dở khi dịch vụ dừng được nhận lại, quá `OCR_MAX_ATTEMPTS` lần thì ghi lỗi.
   Người dùng đọc qua GraphQL, lọc theo tenant trong token, không ai ghi qua GraphQL.
4. Chữ được dọn trước khi lưu: chuẩn hóa NFC, nối các dòng trong một đoạn, đoạn cách nhau bằng dòng trống. Trợ lý tách
   câu ở mỗi lần xuống dòng, nên để nguyên dòng in thì một câu thành nhiều mảnh.
5. Trợ lý: câu hỏi có `app` là `files` thì `documents` là mã tệp; trợ lý đọc `platform.file_texts` qua GraphQL bằng
   token người hỏi, mỗi đoạn của mỗi trang thành một đoạn nhãn "Trang N, đoạn M", rồi đi qua đúng bước xếp hạng theo
   từ khóa, bước kiểm câu trích nguyên văn và kiểm số của ADR 0021. Chữ nhận dạng không có véc-tơ nên không qua tìm
   theo nghĩa (ADR 0080). Câu trích mang `ocr: true` và giao diện ghi "chữ nhận dạng từ ảnh, có thể sai so với bản
   gốc". `core` và `files` thành mã dành riêng, gói không đặt được.
6. Giao diện: phần tài liệu đính kèm (ADR 0041) hiện nhãn "Đã nhận dạng chữ", "Đang nhận dạng chữ" hay "Chưa nhận dạng
   được chữ" kèm lý do; "Xem chữ" mở chữ từng trang và ô hỏi trợ lý về riêng tệp đó. Danh sách tự đọc lại mỗi 5 giây,
   tối đa 2 phút, trong lúc có tệp chưa xong.

## Hệ quả

- Văn bản scan có chữ tìm được và trích được, trong quyền của người hỏi; chữ không rời máy chủ.
- Chữ máy đọc có thể sai; câu trích chỉ chứng minh câu có trong chữ đã nhận dạng, không chứng minh có trong bản gốc.
  Giao diện nói rõ điều đó, người dùng đối chiếu với tệp.
- Kho Debian bỏ bản cũ khi có bản vá bảo mật: bản ghim không còn thì dựng image lỗi ở bước `apt-get`, phải nâng bản ghim
  trong Dockerfile. Đổi lấy việc biết đúng bản đang chạy.
- Poppler mang GPL; dùng nguyên gói Debian, gọi bằng lệnh trong container riêng, không liên kết với mã của dự án.
- Giới hạn trang, ký tự, thời gian chờ là điểm xuất phát, chưa đo trên máy chủ thật; thời gian nhận dạng một trang scan
  thật chưa đo.
- Chưa làm: hỏi chung mọi tệp đã nhận dạng từ một mục menu trợ lý (mỗi câu hỏi nêu mã tệp), tìm theo nghĩa trên chữ
  nhận dạng, nhận dạng chữ viết tay, nhận dạng lại khi đổi động cơ.
