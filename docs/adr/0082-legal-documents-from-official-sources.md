<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0082. Văn bản pháp luật cho trợ lý: tải từ nguồn chính thức thành bản nháp có người soát

- Trạng thái: Đề xuất
- Ngày: 2026-11-29

## Bối cảnh

Trợ lý hỏi văn bản chỉ trả lời từ đoạn đã nạp ([ADR 0021](0021-document-assistant.md)). Thêm một văn bản mới
trước đây là việc tay: tìm bản gốc, băm, OCR, chép từng khoản vào `knowledge/*.yaml`. Văn bản cũng bị sửa đổi, thay
thế theo thời gian, và không có gì báo khi kho đã cũ (#307).

Đã xét cho trợ lý tra internet lúc trả lời. Không chọn, vì:

- câu trích phải là nguyên văn đã có người đối chiếu với bản gốc đã băm; trang tìm được lúc trả lời thì không ai soát;
- câu hỏi của cán bộ sẽ rời máy chủ mỗi lần hỏi;
- cùng câu hỏi cho câu trả lời khác nhau theo ngày, nên không đo lại được (`make assistant-eval`);
- bản cài không có mạng ra ngoài thì trợ lý không dùng được.

## Quyết định

**Trợ lý không tra internet lúc trả lời.** Kho văn bản vẫn là tệp của gói, nạp khi cài gói.

**`make knowledge-fetch APP=<gói> URL=<địa chỉ> ID=<mã> [TITLE=...]`** tải bản gốc và ghi bản nháp
`apps/<gói>/knowledge/<mã>.draft.yaml`:

- Chỉ nhận địa chỉ https có tên máy nằm trong danh sách, giữ ở một chỗ: `OFFICIAL_DOMAINS` trong
  `scripts/knowledge_sources.py` (`datafiles.chinhphu.vn`, `congbao.chinhphu.vn`, `vanban.chinhphu.vn`, `vbpl.vn`,
  `www.vbpl.vn`). So đúng tên máy, không nhận tên miền con. Chuyển hướng ra ngoài danh sách cũng bị từ chối.
- Ghi địa chỉ, ngày tải và SHA-256 của tệp đã tải vào `source`.
- PDF có lớp chữ: `pdftotext -layout`. PDF quét: `pdftoppm` rồi `tesseract -l vie`, và đầu tệp nháp ghi rõ là chữ OCR
  phải soát từng dòng. Trang HTML: lấy chữ bằng `html.parser` của Python, bỏ menu, script.
- Tách theo "Điều N." và khoản "N.", mã `art-N-cl-M`, nhãn "Điều N khoản M", như các tệp đã soát. Chữ giữ nguyên
  văn, chỉ gom khoảng trắng và chuẩn hóa Unicode NFC.

**Bản nháp không bao giờ được nạp.** Bộ cài bỏ qua tệp `*.draft.yaml` và in lý do; `make check-fast` báo lỗi khi
`app.yaml` liệt kê bản nháp hay khi bản nháp bị commit; `.gitignore` có mẫu này. Người soát xong thì đổi tên thành
`<mã>.yaml` và thêm vào mục `knowledge` của `app.yaml`.

**Mô hình tìm nguồn, lệnh tải chữ.** `make knowledge-find QUERY="<tên hay số hiệu>"` và `make knowledge-check
[APP=<gói>]` gọi Gemini qua API gốc với công cụ Google Search (grounding), khóa `GEMINI_API_KEY` trong `.env`, mô
hình `KNOWLEDGE_FIND_MODEL`. Địa chỉ lấy từ `groundingChunks`, đi theo chuyển hướng tới địa chỉ cuối, rồi chỉ giữ
địa chỉ thuộc cùng danh sách của `knowledge-fetch`. Hai lệnh chỉ in danh sách và lệnh `make knowledge-fetch` cho
từng địa chỉ; không tải, không ghi gì vào repo. Số hiệu, ngày, hiệu lực mà mô hình nêu được in kèm nhãn "chưa
kiểm". Chữ trong kho luôn do `knowledge-fetch` tải từ bản gốc, không bao giờ do mô hình viết.

`knowledge-check` hỏi, cho từng văn bản đã soát của gói, văn bản nào ban hành sau sửa đổi, thay thế hay bãi bỏ nó.
Văn bản mà mã gợi ý đã có trong kho được ghi "đã có trong kho". Lệnh chỉ đọc. Mã thoát của
`scripts/knowledge-check.py`: 0 khi không thấy gì mới, 3 khi thấy văn bản chưa có trong kho, 1 khi lỗi, kể cả khi
không đọc được câu trả lời của mô hình; qua `make`
thì lỗi nào cũng là 2, dòng "Error 3" của make cho biết trường hợp thấy văn bản.

**Dữ liệu rời máy chủ** khi chạy hai lệnh này: câu tìm (`knowledge-find`) hay tên kèm số hiệu của từng văn bản
(`knowledge-check`), cùng lời dặn cố định và danh sách tên miền. Không gửi dữ liệu của đơn vị, đoạn văn bản hay câu
hỏi của cán bộ. Khi đi theo chuyển hướng, lệnh chỉ gửi yêu cầu tới máy chuyển hướng của Google
(`vertexaisearch.cloud.google.com`) và máy trong danh sách; gặp máy khác thì dừng và bỏ địa chỉ đó.

**Cập nhật khi văn bản bị sửa đổi:**

1. `make knowledge-check APP=<gói>`.
2. `make knowledge-fetch` văn bản sửa đổi thành bản nháp, soát, đổi tên.
3. Ở văn bản cũ, khai `superseded_by` cho các đoạn đã bị sửa hay bãi bỏ.
4. `make app-install APP=<gói>` nạp lại văn bản; đoạn có `superseded_by` không còn được tìm.

## Hệ quả

- Thêm văn bản còn một lệnh và một lượt soát; lượt soát vẫn là phần chính, nhất là với bản quét.
- Bộ tách dựa vào dòng bắt đầu bằng "Điều N." và "N.": phụ lục, bảng, phần sau chữ ký không được tách; điều trích
  nguyên trong văn bản sửa đổi (trong ngoặc kép) nằm trong khoản chứa nó; OCR đọc sai số điều hay số khoản thì ranh
  giới đoạn sai, người soát sửa.
- Chữ rác do OCR đọc dấu ký, con dấu còn trong bản nháp; người soát xóa.
- Cần `pdftotext`, `pdftoppm`, `tesseract` và dữ liệu `vie` trên máy chạy lệnh; thiếu thì lệnh chỉ cách cài.
- `knowledge-find`, `knowledge-check` cần mạng, khóa Gemini và hạn mức Google Search của khóa; kết quả đổi theo ngày
  và có thể sót văn bản. Không thấy gì không có nghĩa là văn bản còn nguyên hiệu lực.
- Mô hình mặc định `gemini-3.8-flash` là bản API gợi ý ngày 2026-11-29 (`gemini-2.5-flash` trả 404 cho khóa mới).
  Ngày đó mọi lời gọi có Google Search trả 429 (hết hạn mức), với mọi mô hình đã thử, nên chưa có kết quả tìm
  thật: dạng yêu cầu, cách đọc `groundingChunks` và đường chuyển hướng mới được kiểm bằng phản hồi giả.
- Thêm một tên miền chính thức là sửa `OFFICIAL_DOMAINS`, kèm kiểm thử trong `scripts/test_knowledge.py`.
