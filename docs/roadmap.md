<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Định hướng phát triển

Các năng lực đề thi nêu mà Mortise DX chưa có, hay mới có một phần. Mỗi dòng ghi phần đã chạy hôm nay và hướng làm
tiếp. Đây là kế hoạch, chưa có mã nào. Tên phần mềm trong cột "Hướng làm" chỉ là ứng viên; trước khi dùng sẽ có ADR
riêng và kiểm giấy phép như [ADR 0002](adr/0002-core-components.md). Phần đã chạy và cách kiểm chứng ở
[status.md](status.md).

## Lõi (Tầng 1)

| Năng lực | Hiện có | Hướng làm |
|---|---|---|
| Két sắt quản lý vòng đời khóa và bí mật | Bí mật nằm trong `.env` do `make env` sinh ngẫu nhiên, quyền tệp 600. Khóa sao lưu nằm riêng ngoài repo ([ADR 0083](adr/0083-https-proxy-and-encryption-at-rest.md)) | OpenBao (MPL-2.0) cấp bí mật cho từng dịch vụ lúc chạy, có thời hạn và xoay vòng; `.env` chỉ còn địa chỉ két và cách xác thực |
| Chữ ký số, PKI, HSM | Hồ sơ đã kết thúc được niêm phong bằng băm ([ADR 0053](adr/0053-case-seals-and-timer-deadlines.md)). Nhật ký nối chuỗi băm, quản trị đơn vị tự kiểm được ([ADR 0089](adr/0089-audit-log-screen-and-verification.md)) | Ký số PDF báo cáo và bản niêm phong theo chuẩn PAdES bằng chứng thư của đơn vị; khóa ký nằm trong HSM, gọi qua PKCS#11 |
| Đóng băng số liệu thống kê theo chuỗi thời gian | "Kho dữ liệu" dựng số tổng hợp theo ngày, tháng mỗi đêm từ kho lạnh và CSDL ([ADR 0095](adr/0095-lakehouse-aggregates-and-cold-reader.md)). Mỗi lần dựng tính lại từ đầu, chưa có bước chốt số của một kỳ | Chốt số theo kỳ: lưu bản số của kỳ đã đóng kèm băm, không ghi đè. Sửa số liệu gốc sau khi chốt thì ghi thành bản điều chỉnh có lý do |
| Sinh văn bản, báo cáo từ mẫu | Gói khai mẫu báo cáo bằng YAML. Số đọc bằng quyền người xuất, xem trước rồi tải PDF để trình ký, thiếu số thì không ra PDF ([ADR 0103](adr/0103-report-templates.md)) | Xuất ra Word. Trộn dữ liệu hàng loạt: một mẫu cho nhiều dòng, ví dụ giấy mời gửi từng người |
| Kịch bản tự động hóa ngầm (serverless) | Quy trình BPMN có bước chờ hẹn giờ. Luật ngưỡng thiết bị tự mở hồ sơ | Gói khai hàm nhỏ chạy theo sự kiện hay theo lịch, mỗi lần chạy trong hộp cách ly với quyền của gói |
| API nạp dữ liệu theo lô | Nạp dòng con từ tệp Excel hay CSV trên giao diện, xem trước lỗi theo dòng ([ADR 0064](adr/0064-import-child-rows-from-file.md)). Gói nạp dữ liệu mẫu khi cài | API nạp theo lô qua cổng: nhận tệp, kiểm theo lược đồ của gói, báo lỗi theo dòng, chạy nền |
| Trục truyền phát sự kiện, hàng đợi chống chối bỏ | Thông báo email và đẩy đi qua hàng đợi trong CSDL, tự gửi lại khi lỗi ([ADR 0085](adr/0085-email-and-web-push-notifications.md)). Số đo thiết bị đi qua MQTT. Nhật ký thay đổi nối chuỗi băm | Trục sự kiện chung (ứng viên: NATS JetStream) để gói đăng ký nhận thay đổi dữ liệu. Mỗi sự kiện có mã, người gửi và băm, ghi vào nhật ký để không chối được |
| Tường lửa ứng dụng web (WAF) tại cổng | APISIX chặn yêu cầu không token hay token giả, giới hạn số lượt gọi. ClamAV quét mã độc tệp tải lên | Bộ luật OWASP CRS chạy trước APISIX (ứng viên: Coraza), bật ở chế độ ghi log trước rồi mới chặn |
| Đa ngôn ngữ | Giao diện chỉ có tiếng Việt, chữ viết thẳng trong mã | Tách chữ giao diện ra tệp ngôn ngữ. Gói khai nhãn theo từng ngôn ngữ. Người dùng chọn ngôn ngữ |

## Không gian [P] Quy trình số

| Năng lực | Hiện có | Hướng làm |
|---|---|---|
| Thanh toán và đối soát | Chưa có | Gói thanh toán nối cổng thanh toán qua API; đối soát hằng ngày bằng quy trình BPMN |
| Hóa đơn điện tử | Chưa có | Gói hóa đơn nối nhà cung cấp hóa đơn điện tử; lưu bản hóa đơn và mã tra cứu theo hồ sơ |
| Giải mã tài liệu chỉ trên RAM | Tệp được mã hóa lúc lưu trong SeaweedFS, bản sao lưu mã hóa riêng ([ADR 0083](adr/0083-https-proxy-and-encryption-at-rest.md)) | Tài liệu mật được mã hóa bằng khóa riêng từng tệp, khóa lấy từ két. files-api giải mã khi gửi xuống, không ghi bản rõ ra đĩa |
| Nhân sự và KPI | Chưa có | Gói nhân sự: hồ sơ cán bộ, chỉ tiêu theo kỳ. Bảng điều hành đọc chỉ tiêu theo quyền |
| Quản lý dự án | Gói "Giao việc": bảng Kanban, nhận việc, lịch | Thêm dự án, mốc, tiến độ và phụ thuộc giữa các việc |

## Không gian [D] Dữ liệu số

| Năng lực | Hiện có | Hướng làm |
|---|---|---|
| Cổng dịch vụ dữ liệu (DaaS) | API GraphQL qua cổng bằng token người dùng ([api.md](api.md)). Xuất danh sách ra Excel, PDF | Cấp khóa API cho ứng dụng bên ngoài, có phạm vi dữ liệu, hạn mức và nhật ký. Trang danh mục dữ liệu được chia sẻ |
| Bảng tổng hợp do gói khai trong kho dữ liệu | Ba bảng tổng hợp cố định của lõi ([ADR 0095](adr/0095-lakehouse-aggregates-and-cold-reader.md)) | Gói khai bảng tổng hợp của mình: nguồn, chiều, số đo. Lõi dựng mỗi đêm và kiểm quyền như ba bảng hiện có |

## Vận hành

| Năng lực | Hiện có | Hướng làm |
|---|---|---|
| Triển khai trên Kubernetes | Docker Compose trên một máy chủ; máy chủ tự kéo tag phát hành mới ([ADR 0036](adr/0036-pull-based-gitops-with-compose.md)) | Bộ manifest Kubernetes sinh từ cùng khai báo dịch vụ, cho đơn vị cần chạy nhiều máy và tự co giãn |

## Đang làm, đã có issue

- Đo trợ lý hỏi dữ liệu theo ý định với mô hình thật, theo từng vai trò (#315).
- Bật lại các job chạy trên máy trắng cho mọi pull request (#332).
