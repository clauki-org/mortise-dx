<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0080. Tìm đoạn theo nghĩa bằng pgvector, lọc quyền ngay trong câu tìm

- Trạng thái: Chấp nhận
- Ngày: 2026-11-29

## Bối cảnh

Trợ lý hỏi văn bản ([ADR 0021](0021-document-assistant.md)) tìm đoạn căn cứ theo từ khóa: đọc mọi đoạn được phép
của các văn bản được hỏi qua GraphQL bằng token người hỏi, rồi xếp hạng trong tiến trình. Lượt đo 2026-11-28
([assistant-eval.md](../assistant-eval.md)) cho thấy cách này trượt khi câu hỏi dùng từ khác chữ của văn bản: 6 câu
dùng từ thường ngày bị từ chối ở bước tìm. Đọc mọi đoạn mỗi câu hỏi cũng tăng theo số đoạn. ADR 0021 đã ghi điểm
chuyển: khi thêm tìm bằng véc-tơ thì chuyển sang hàm SQL mà Hasura theo dõi.

Ràng buộc không đổi: trợ lý chỉ thấy đoạn người hỏi được phép xem, không vai trò dịch vụ, không khóa quản trị, không
đi qua tenant khác; mô hình chạy trên máy chủ của tổ chức; `make test` và CI chạy không cần mô hình.

Nơi lưu véc-tơ đã xét:

| Lựa chọn | Đánh giá |
|---|---|
| pgvector trong PostgreSQL đang chạy (image `pgvector/pgvector:0.8.7-pg17-trixie`) | Không thêm dịch vụ; véc-tơ nằm cạnh đoạn, lọc tenant và tìm gần đúng trong một câu truy vấn; sao lưu và khôi phục đi cùng CSDL |
| Kho véc-tơ riêng (Chroma, Qdrant) | Thêm một dịch vụ để chạy, sao lưu, cấp quyền; quyền theo tenant phải viết lại ở kho đó, lệch với Hasura là lộ dữ liệu |

Chỗ lọc quyền đã xét:

| Lựa chọn | Đánh giá |
|---|---|
| Hàm trả SETOF `knowledge_passages`, để Hasura áp quyền đọc lên kết quả | Hasura lọc sau LIMIT của hàm; bộ cài chép mỗi đoạn cho mọi tenant, nên k đoạn gần nhất có thể toàn là bản chép của tenant khác và người hỏi nhận gần như không gì; không có cột độ tương đồng |
| Dịch vụ đọc bảng véc-tơ bằng vai trò CSDL riêng | Đi vòng qua quyền Hasura, như đã loại ở ADR 0021 |
| Hàm nhận phiên của token (`session_argument`), lọc tenant trước LIMIT, Hasura áp thêm quyền đọc lên kết quả | Lọc trong câu tìm; quyền khai báo vẫn là lớp thứ hai; người gọi không truyền được phiên |

Mô hình embedding đã xét:

| Mô hình | Giấy phép (đọc ngày 2026-11-29) | Ghi chú |
|---|---|---|
| `bge-m3` (BAAI), qua Ollama | MIT: thẻ mô hình `BAAI/bge-m3` trên Hugging Face (`license: mit`) và lớp giấy phép của `bge-m3:567m` trên registry của Ollama | Đa ngôn ngữ, véc-tơ 1024 chiều; chạy trên Ollama đã có ở profile `ai`; lượt đo 2026-11-19 của ADR 0021 đã dùng |
| `bkai-foundation-models/vietnamese-bi-encoder`, qua Hugging Face Text Embeddings Inference | Apache-2.0: thẻ mô hình trên Hugging Face | Riêng cho tiếng Việt, 768 chiều; thẻ mô hình ghi chữ đầu vào phải tách từ trước, `max_seq_length` 256; cần thêm một dịch vụ |

Thư viện tách từ tiếng Việt cho mô hình thứ hai, giấy phép đọc ngày 2026-11-29 từ tệp LICENSE trên GitHub và PyPI:
pyvi MIT; RDRsegmenter Apache-2.0 (Java); VnCoreNLP GPL-3.0 (Java); underthesea: GitHub nhận tệp LICENSE ở nhánh chính là
Apache-2.0, PyPI không ghi giấy phép, nên phải đọc tệp LICENSE của đúng bản định dùng trước khi chọn. Chưa thêm thư viện nào.

## Quyết định

**Lưu.** Bảng `platform.knowledge_passage_embeddings`, một dòng cho mỗi đoạn, khóa là khóa của đoạn, xóa theo đoạn;
kèm tên mô hình, digest trọng số, băm của chữ đã tính (nhãn và nội dung, hàm `platform.passage_content_sha256`) và số
chiều. Đổi mô hình thì tính lại và ghi đè. Cột `vector` không cố định chiều vì mỗi mô hình một số chiều; HNSW cần
chiều cố định, nên có một chỉ mục HNSW cosine từng phần trên biểu thức ép kiểu cho mỗi số chiều đã xét (1024, 768).
Bảng không gắn nhật ký thay đổi ([ADR 0009](0009-tamper-evident-audit-log.md)): đây là dữ liệu dẫn xuất tính lại được,
người dùng không sửa.

**Tìm trong CSDL.** Hàm `platform.search_passages(query_vector, model, model_digest, app, documents, k)` trả SETOF
`platform.knowledge_passage_matches`, một bảng chỉ làm kiểu kết quả (`CHECK (false)`, không bao giờ có dòng) gồm khóa
của đoạn và độ tương đồng. Hasura theo dõi hàm với `session_argument: hasura_session`, nên hàm đọc tenant từ token.
Trong một câu truy vấn: đúng tenant, gói, văn bản, mô hình, digest, băm còn khớp chữ hiện tại, bỏ đoạn đã bị thay, sắp
theo khoảng cách cosine, LIMIT k (trần 100). `hnsw.iterative_scan = relaxed_order` đặt trên hàm để HNSW quét tiếp khi
điều kiện loại bớt ứng viên; câu ngoài sắp lại. Hasura áp thêm quyền đọc của bảng kết quả (tenant trong token), và nội
dung đoạn chỉ đọc được qua quan hệ `passage`, tức qua quyền của `knowledge_passages`. Phiên không có tenant không nhận
gì. `scripts/hasura-metadata.py` quản lý hàm như bảng (apply, check) và lint đòi mọi hàm khai `session_argument`.

Kế hoạch truy vấn quan sát ngày 2026-11-29 trên container `pgvector/pgvector:0.8.7-pg17-trixie` dùng một lần, dữ liệu
giả: khi điều kiện tenant đã chọn ít dòng, PostgreSQL lọc theo khóa chính rồi sắp chính xác thay vì dùng HNSW, nên kết
quả là chính xác; HNSW chỉ được chọn khi rẻ hơn. Chưa đo trên dữ liệu thật.

**Gọi.** Trợ lý tính véc-tơ câu hỏi, gọi hàm qua `/v1/graphql` bằng token người hỏi, bỏ thêm dòng khác tenant như
`retrieval.fetch`. Điểm trộn trên tập ứng viên hàm trả: `(1 - w) x điểm từ khóa + w x độ tương đồng`, điểm từ khóa
tính như ADR 0021 nhưng chỉ trên các ứng viên, độ tương đồng âm tính là 0. `w` là `ASSISTANT_HYBRID_WEIGHT`; ngưỡng
riêng `ASSISTANT_HYBRID_MIN_SCORE`, vì cosine không cùng thang với điểm từ khóa mà `ASSISTANT_MIN_SCORE` đặt cho;
`w = 1` là chỉ theo nghĩa.

**Mô hình.** Giao diện nhỏ (`app/embedding.py`): tên, digest, `embed(texts, kind)` với `kind` là câu hỏi hay đoạn,
chỗ cho mô hình cần chuẩn bị chữ khác nhau. Nhà cung cấp đầu tiên: `bge-m3:567m` trên Ollama qua `/api/embed`, ghim
digest lớp trọng số trong `core/ollama/models.txt` để `make ai-up` tải và kiểm. Trợ lý chọn mô hình embedding theo tên
(`ASSISTANT_EMBED_MODEL`), dòng đầu của tệp ghim vẫn là mô hình sinh. Mô hình thứ hai (bkai qua Text Embeddings
Inference) là kế hoạch: cần một dịch vụ mới và một thư viện tách từ chưa chọn.

**Khi nào tính.** Bộ cài gói (`scripts/app-deploy.py`) tính sau mỗi lần nạp văn bản (cài gói, `make seed`), qua lệnh
trong container assistant (`python -m app.embed_cli`) vì Ollama không mở cổng ra máy chủ và đoạn phải được tính bằng
đúng nhà cung cấp tính câu hỏi; bộ cài đọc đoạn và ghi véc-tơ bằng psql, vai trò CSDL `assistant` không có thêm quyền.
Mỗi chữ khác nhau tính một lần dù được chép cho nhiều tenant. `make assistant-embed` tính phần còn thiếu hay lỗi thời.
Thiếu mô hình thì cài vẫn xong, đoạn chưa có véc-tơ.

**Mặc định.** `ASSISTANT_RETRIEVAL=keyword`, đường tìm của ADR 0021 không đổi. `hybrid` là lựa chọn bật trong `.env`;
thiếu mô hình, chưa có véc-tơ hay Hasura từ chối hàm thì quay về từ khóa và ghi log. Chỉ đổi mặc định khi lượt đo
theo [assistant-eval.md](../assistant-eval.md) không kém lượt 2026-11-28, nhất là số câu ngoài phạm vi bị từ chối đúng.

## Hệ quả

- Cách tìm theo nghĩa có quyền giống hệt cách tìm theo từ khóa: Hasura quyết định, cộng thêm lọc tenant trong câu tìm.
  `platform/schema/tests/knowledge_search.sql` và `make smoke` kiểm đoạn riêng của tenant này không trả cho tenant khác
  với véc-tơ ghi tay, không cần mô hình.
- Profile `ai` tải thêm một mô hình (lớp trọng số 1.157.671.200 byte theo manifest trên registry của Ollama); RAM khi
  chạy cùng mô hình sinh chưa đo.
- Điểm trộn chỉ thấy k ứng viên theo nghĩa: đoạn khớp từ khóa mà xa nghĩa nằm ngoài k thì không được xét. Lượt đo cho
  biết k và `w` có cần đổi không.
- Ngưỡng 0,5 và trọng số 0,5 là điểm xuất phát, chưa đo.
- Ở cách tìm kết hợp, đoạn chưa có véc-tơ của mô hình đang cấu hình (nạp hay sửa lúc thiếu mô hình) không được tìm
  thấy; trợ lý chỉ quay về từ khóa khi không đoạn nào được hỏi có véc-tơ. Nạp văn bản lúc thiếu mô hình thì chạy
  `make assistant-embed` sau `make ai-up`.
- Câu hỏi chờ tính véc-tơ tối đa `ASSISTANT_EMBED_TIMEOUT_SECONDS`, quá giờ thì tìm theo từ khóa, để tổng thời gian
  vẫn dưới thời gian chờ của cổng.
- Tenant tạo sau khi cài gói nhận đoạn và véc-tơ khi chạy lại `make app-install`, như ADR 0021.
