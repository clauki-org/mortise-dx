<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0119. Quản trị đơn vị tải văn bản Word lên cho trợ lý

- Trạng thái: Chấp nhận
- Ngày: 2026-12-05

## Bối cảnh

Trợ lý hỏi văn bản ([ADR 0021](0021-document-assistant.md)) chỉ trích từ văn bản trong `platform.knowledge_documents`
và `platform.knowledge_passages`. Tới nay chỉ bộ cài gói ghi hai bảng đó, từ văn bản gói khai ở `knowledge` đã soát
trước ([ADR 0082](0082-legal-documents-from-official-sources.md)), véc-tơ tính bằng `make assistant-embed`
([ADR 0080](0080-semantic-retrieval-pgvector.md)). Quy chế, kế hoạch, hướng dẫn riêng của một xã không nằm trong gói
nào, nên quản trị xã không có cách đưa chúng cho trợ lý mà không cần người vận hành.

Các lựa chọn đã xét:

- Dùng chữ nhận dạng của tệp tải lên (`app = files`, [ADR 0092](0092-ocr-for-scanned-uploads.md)): đường đó cho ảnh và
  PDF scan, chữ nhận dạng không có cấu trúc điều, khoản, và cần profile `ocr`.
- Ghi văn bản qua Hasura bằng token quản trị: phải mở quyền ghi bảng văn bản cho vai trò người dùng, và việc tách đoạn,
  tính véc-tơ vẫn phải chạy ở một dịch vụ.
- Một dịch vụ mới cho văn bản: thêm một container cho việc dịch vụ trợ lý đã có sẵn đủ phần (tách đoạn, embedding).

## Quyết định

- Văn bản đơn vị tải lên nằm ở cùng hai bảng, `app = 'unit'`; mã văn bản là `unit-` cộng 12 ký tự ngẫu nhiên. Mọi đường
  đọc (Hasura bằng token người hỏi, hàm tìm theo nghĩa) áp như văn bản của gói. `unit` thành mã dành riêng mà gói không
  được dùng (`scripts/check-app-manifest.py`), như `core` và `files`. Bảng văn bản có thêm `file_id`, `uploaded_by`,
  `created_at`.
- Dịch vụ trợ lý nhận các đường `/v1/assistant/documents` (danh sách, tải lên, xóa, tính lại véc-tơ), chỉ cho
  `tenant_admin`; đơn vị luôn lấy từ token, thân yêu cầu không có trường đơn vị. Vai trò CSDL `assistant` được thêm
  quyền đọc, thêm, xóa văn bản, thêm đoạn, ghi véc-tơ; mọi câu lọc theo tenant đã kiểm trong token, câu ghi và xóa văn
  bản ghim `app = 'unit'`, nên dịch vụ không sửa được văn bản của gói. Ghi trong một giao dịch có `mortise.actor` là
  người tải, nên "Nhật ký thay đổi" ghi đúng người. Cổng có route riêng 120 yêu cầu mỗi phút, không dùng chung giới
  hạn 20 câu hỏi.
- Chỉ nhận .docx, kiểm theo nội dung, không theo đuôi: gói ZIP của Office Open XML với phần chính là văn bản Word thường;
  định dạng OLE (.doc cũ, tệp có mật khẩu), macro, ActiveX, đối tượng nhúng, XML có DOCTYPE bị từ chối; tổng cỡ giải nén
  và số phần có trần để chặn zip bomb. Cỡ tệp tối đa `ASSISTANT_DOCUMENT_MAX_BYTES`, mặc định 10 MB. Đọc chữ bằng
  `zipfile` và ElementTree của Python, không thêm thư viện: giữ tiêu đề, đoạn, số thứ tự tự động của Word, mỗi hàng
  bảng một dòng.
- Tách đoạn: văn bản theo "Điều", "khoản" đi qua đúng `scripts/knowledge_split.py` của bộ tải văn bản gói, gắn chỉ đọc
  vào container; văn bản khác tách theo tiêu đề Word rồi theo độ dài.
- Bản gốc lưu qua `/v1/files` bằng token người tải, nên được quét mã độc và gán đơn vị như mọi tệp. Thứ tự: kiểm và tách
  đoạn (không ghi gì), lưu bản gốc, ghi văn bản và đoạn, rồi tính véc-tơ ở nền trong tiến trình dịch vụ. Đoạn tìm được
  theo từ khóa ngay; trang hiện "Chưa tính véc-tơ" tới khi xong, và nút "Tính lại chỉ mục tìm kiếm" chỉ tính đoạn thiếu
  hay lỗi thời theo cùng phép thử của `make assistant-embed`.
- Trang "Văn bản của trợ lý" trong nhóm "Chung" cho mọi quản trị đơn vị, biểu tượng mới `library`. Bản gốc vẽ ngay trên
  trình duyệt bằng docx-preview 0.4.1 (Apache-2.0; jszip 3.10.2 dùng theo MIT, pako 1.0.11 MIT và Zlib), chỉ nạp khi mở
  hộp xem. CSP không đổi: ảnh thành `data:` URL, bỏ phông nhúng, không vẽ khối HTML nhúng (altChunk); liên kết trong tệp
  chỉ giữ địa chỉ web và thư. Không có màn hình xem từng đoạn đã tách. Văn bản của gói hiện liên kết nguồn công bố.
- Bản cài trả lời bằng mô hình qua API ngoài thì danh sách trả tên máy của API đó, trang nhắc không tải văn bản mật vì
  đoạn trích được gửi ra ngoài khi trả lời.

## Hệ quả

- Quản trị xã tự đưa văn bản của xã cho trợ lý, không cần người vận hành; mọi lần tải và xóa có trong nhật ký.
- Mục trợ lý khai `documents: unit` ([ADR 0021](0021-document-assistant.md)) hỏi cả văn bản `unit` cùng văn bản của các
  gói đang bật; mục khai danh sách văn bản cụ thể thì chỉ hỏi đúng danh sách đó.
- Vai trò CSDL `assistant` có thêm quyền ghi; cách ly đơn vị dựa vào việc dịch vụ luôn lọc theo tenant trong token,
  `make smoke` và kiểm thử của dịch vụ kiểm xã khác không thấy, không xóa được.
- Xóa văn bản không xóa bản gốc trong kho tệp: `/v1/files` chưa có đường xóa. Bản gốc vẫn tải được bằng mã tệp, trong
  đơn vị đó.
- Trạng thái "đang tính" và lỗi lần tính gần nhất chỉ sống trong tiến trình; dịch vụ khởi động lại giữa chừng thì đoạn
  còn thiếu vẫn hiện "Chưa tính véc-tơ" và bấm lại là tính tiếp.
- Chưa nhận PDF hay ảnh; tệp chỉ có ảnh bị từ chối vì không có chữ.
