<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Lựa chọn công nghệ theo 7 lớp chức năng

Đề thi nêu một giải pháp tham chiếu 7 lớp chức năng làm ví dụ và để các đội tự chọn công nghệ. Bảng dưới giữ đúng tên
lớp và tên cột của đề, ghi công nghệ Mortise DX đang chạy ở mỗi lớp và phần chưa triển khai. Hướng chọn chung: thành
phần nhẹ để mỗi tổ chức cài trên một máy chủ, mọi thành phần có giấy phép nguồn mở được OSI công nhận. Phiên bản và
giấy phép từng thành phần: [README, Thành phần đang chạy](../README.md#thành-phần-đang-chạy); lý do chọn:
[ADR 0002](adr/0002-core-components.md).

| Lớp công nghệ | Công nghệ lựa chọn | Vai trò kiến trúc kỹ thuật | Giá trị vận hành hệ thống | Chưa triển khai |
|---|---|---|---|---|
| Lớp 1: Trải nghiệm & Giao diện Đa kênh | React, Mantine, MapLibre GL JS; ứng dụng web cài được lên màn hình chính; thông báo đẩy Web Push | Giao diện ghép từ các thành phần dùng chung, cấu hình bằng tệp khai báo; dùng được trên máy tính và điện thoại | Mỗi tổ chức có thương hiệu riêng, quản trị tùy chỉnh ngay trên giao diện, không cần dựng lại | Ứng dụng di động riêng; cập nhật trạng thái thời gian thực qua WebSocket |
| Lớp 2: Biên mạng, Cửa ngõ & An toàn thông tin | Apache APISIX, Keycloak, ClamAV, Caddy | Cổng API duy nhất kiểm tra mã truy cập và giới hạn tần suất; đăng nhập một lần, OTP, Passkey; quét mã độc mọi tệp trước khi lưu | Không dịch vụ lõi nào lộ ra ngoài cổng; người duyệt bắt buộc xác thực hai lớp | Két quản lý khóa bí mật; tường lửa ứng dụng web |
| Lớp 3: Tác nghiệp, Logic & Trạng thái Thực thể | PostgreSQL (pgvector), Hasura GraphQL Engine CE, Scorpio (NGSI-LD, PostGIS), Eclipse Mosquitto | Xử lý dữ liệu giao dịch; API GraphQL tự sinh với quyền theo dòng; dữ liệu thiết bị theo chuẩn NGSI-LD | Dữ liệu tách biệt theo đơn vị ngay tại CSDL; bản sao số giữ số đo mới nhất của từng thiết bị | |
| Lớp 4: Tự động hóa, Quy trình & DevSecOps | Flowable (BPMN), GitHub Actions, dbmate; sao lưu mã hóa và diễn tập khôi phục | Số hóa quy trình duyệt theo vai trò, người lập không tự duyệt; kiểm thử và phát hành theo phiên bản; migration lược đồ có kiểm soát | Quản trị tự thiết kế quy trình không cần sửa mã; khôi phục đã diễn tập trên máy trắng | Triển khai tự động lên máy chủ (đã viết, chưa vận hành); kịch bản tự động hóa ngầm |
| Lớp 5: Dữ liệu Siêu hội tụ, Truyền phát & Sổ cái | SeaweedFS, kho lạnh Parquet, nhật ký nối chuỗi băm và niêm phong hồ sơ | Lưu trữ đối tượng tương thích S3; tự chuyển dữ liệu cũ xuống kho lạnh theo lịch; ghi nhận thay đổi chống sửa xóa | Dữ liệu nằm trên máy chủ của tổ chức; tính toàn vẹn kiểm chứng được bằng băm | Trục truyền phát sự kiện; sổ cái bất biến tách khỏi CSDL |
| Lớp 6: Phục vụ Phân tích, Không gian & Trí tuệ | DuckDB, nền bản đồ OpenStreetMap tự lưu trữ, Ollama hoặc API tương thích OpenAI (Gemini), Tesseract | Truy vấn gộp dữ liệu nóng và lạnh; bản đồ 2D, 3D; trợ lý trả lời bằng trích dẫn nguyên văn, chạy bằng quyền người hỏi; nhận dạng chữ tiếng Việt | Số liệu kèm cách tính và dòng nguồn; mô hình AI chạy được ngay trong nội bộ | Truy vấn phân tán quy mô lớn |
| Lớp 7: Quản trị, Tìm kiếm & Giám sát Hệ thống | Prometheus, Grafana, Loki, Jaeger; tìm kiếm toàn văn PostgreSQL; tìm kiếm ngữ nghĩa pgvector | Thu thập số liệu, nhật ký và vết xử lý; phả hệ dữ liệu đọc từ danh mục của CSDL; tìm kiếm trong phạm vi quyền | Theo dõi sức khỏe mọi dịch vụ trên một trang; tra cứu nhanh, không lộ dữ liệu ngoài quyền | Công cụ quản lý siêu dữ liệu riêng |

Phần chưa triển khai và hướng làm: [roadmap.md](roadmap.md). Trạng thái từng năng lực kèm lệnh kiểm chứng:
[requirements.md](requirements.md), [status.md](status.md).
