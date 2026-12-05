<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Định hướng phát triển

Các năng lực đề thi nêu mà Mortise DX chưa có, hay mới có một phần; mục "Vận hành" ghi hướng vận hành ngoài danh sách
năng lực của đề. Mỗi dòng ghi phần đã chạy và hướng làm tiếp. Cột "Hướng làm" là kế hoạch, chưa có mã. Tên phần mềm trong cột "Hướng làm" chỉ là ứng viên; trước khi dùng sẽ có ADR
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
| Tìm toàn văn trong bảng con và mọi tệp | Ô tìm chung tìm trên bảng gói khai, hồ sơ, tên tệp và chữ nhận dạng của ảnh, PDF scan ([ADR 0093](adr/0093-full-text-search.md)) | Gói khai bảng con vào chỉ mục, kết quả dẫn về dòng cha. Lấy chữ của tệp văn phòng (Word, Excel) để tìm |
| Tự dò cột dữ liệu cá nhân | Gói khai cột cần che và vai trò đọc được bản gốc; kiểm nhanh chặn cột lộ ([ADR 0094](adr/0094-personal-data-masking.md)) | Kiểm nhanh dò cột có dạng số điện thoại, số định danh, email mà gói chưa khai, báo để gói khai hay ghi rõ là không cần che |
| Xóa số đo cũ khỏi kho nóng | Số đo thiết bị cũ được xuất sang kho lạnh mỗi đêm nhưng vẫn ở lại Scorpio ([ADR 0087](adr/0087-scheduled-cold-archive.md)) | Sau khi kiểm băm tệp đã xuất, xóa số đo cũ hơn hạn giữ khỏi Scorpio |

## Không gian [H] Con người số

| Năng lực | Hiện có | Hướng làm |
|---|---|---|
| Cổng giao tiếp tập trung, trao đổi hai chiều | Chuông thông báo, email và thông báo đẩy một chiều; bảng tin có xác nhận đã đọc | Bình luận theo hồ sơ, việc và tin, nhắc tên người; tin nhắn trong đơn vị, theo quyền của đơn vị |
| Kho tri thức | Mục "Sổ tay" của gói Bảng tin nội bộ; văn bản pháp quy gói đưa cho trợ lý | Gói kho tri thức: trang có mục lục, liên kết giữa các trang, lịch sử sửa; trợ lý tìm và trích trong các trang theo quyền người hỏi |
| Làm việc ngoại tuyến trên điện thoại | Giao diện cài được lên màn hình chính; mất mạng chỉ hiện trang báo ([ADR 0090](adr/0090-installable-web-app.md)) | Lưu tạm phiếu công việc hiện trường trên máy khi mất mạng, gửi lại khi có mạng, báo dòng bị trùng |

## Không gian [P] Quy trình số

| Năng lực | Hiện có | Hướng làm |
|---|---|---|
| Thanh toán và đối soát | Chưa có | Gói thanh toán nối cổng thanh toán qua API; đối soát hằng ngày bằng quy trình BPMN |
| Hóa đơn điện tử | Chưa có | Gói hóa đơn nối nhà cung cấp hóa đơn điện tử; lưu bản hóa đơn và mã tra cứu theo hồ sơ |
| Giải mã tài liệu chỉ trên RAM | Tệp được mã hóa lúc lưu trong SeaweedFS, bản sao lưu mã hóa riêng ([ADR 0083](adr/0083-https-proxy-and-encryption-at-rest.md)) | Tài liệu mật được mã hóa bằng khóa riêng từng tệp, khóa lấy từ két. files-api giải mã khi gửi xuống, không ghi bản rõ ra đĩa |
| Nhân sự và KPI | Chưa có | Gói nhân sự: hồ sơ cán bộ, chỉ tiêu theo kỳ. Bảng điều hành đọc chỉ tiêu theo quyền |
| Quản lý dự án | Gói "Giao việc": bảng Kanban, nhận việc, lịch | Thêm dự án, mốc, tiến độ và phụ thuộc giữa các việc |
| Văn phòng điện tử (e-Office) | Ba gói văn phòng: giao việc, bảng tin có xác nhận đã đọc, ổ đĩa giữ một bản hiệu lực cho mỗi số văn bản ([ADR 0074](adr/0074-general-office-packages.md)); quy trình duyệt có quy tắc người lập không tự duyệt và OTP; gói "Công văn": sổ văn bản đến, đi, bút phê giao xử lý kèm hạn, phát hành người lập không tự duyệt ([ADR 0106](adr/0106-correspondence-package.md)) | Cấp số tự động, chọn người xử lý ngay trong biểu mẫu bút phê (bước sau giao cho người được chọn ở bước trước, ADR 0111), trạng thái xử lý trên dòng của sổ; ký số theo dòng "Chữ ký số" ở trên |

## Không gian [D] Dữ liệu số

| Năng lực | Hiện có | Hướng làm |
|---|---|---|
| Cổng dịch vụ dữ liệu (DaaS) | API GraphQL qua cổng bằng token người dùng ([api.md](api.md)). Xuất danh sách ra Excel, PDF | Cấp khóa API cho ứng dụng bên ngoài, có phạm vi dữ liệu, hạn mức và nhật ký. Trang danh mục dữ liệu được chia sẻ |
| Bảng tổng hợp do gói khai trong kho dữ liệu | Ba bảng tổng hợp cố định của lõi ([ADR 0095](adr/0095-lakehouse-aggregates-and-cold-reader.md)) | Gói khai bảng tổng hợp của mình: nguồn, chiều, số đo. Lõi dựng mỗi đêm và kiểm quyền như ba bảng hiện có |
| Phòng đọc ảo chống sửa xóa | Quản trị đơn vị đọc dòng gốc đã lưu trữ qua `/v1/lake`, chỉ đọc, kèm kiểm băm ([ADR 0095](adr/0095-lakehouse-aggregates-and-cold-reader.md)) | Xem tài liệu lưu trữ trên trình duyệt mà không tải về, có dấu người xem và nhật ký lượt xem. Kho lạnh không cho xóa, ghi đè trong hạn giữ |
| Cổng đối soát sổ cái bất biến | Nhật ký nối chuỗi băm, hồ sơ niêm phong bằng băm, tệp kho lạnh kiểm băm; quản trị đơn vị tự kiểm trên giao diện ([ADR 0089](adr/0089-audit-log-screen-and-verification.md)) | Ghi băm định kỳ của chuỗi nhật ký ra sổ cái tách khỏi CSDL. Trang cho bên ngoài nhập mã hồ sơ hay tệp để đối chiếu băm |
| Nguồn dữ liệu theo cột | Nguồn từ view tính số tới bảng gốc, đọc từ catalog của PostgreSQL, qua API; giao diện không hiện ([ADR 0081](adr/0081-data-lineage-from-catalog.md)) | Nguồn theo từng cột, qua hàm SQL, và nguồn trước khi vào bảng của gói (biểu mẫu, bộ nạp) |
| Bản sao số | Mỗi thiết bị là một thực thể NGSI-LD giữ số đo mới nhất; màn hình "Số đo thiết bị", trang phòng hiện số đo cảm biến ([ADR 0105](adr/0105-devices-screen.md)) | Thực thể NGSI-LD cho phòng, trạm, tài sản, nối với thiết bị đặt trong đó. Lịch sử số đo trên giao diện |

## Không gian [I] Trí tuệ số

| Năng lực | Hiện có | Hướng làm |
|---|---|---|
| Cổng quản trị và giám sát tác tử AI | Trang "Giám sát trợ lý": số lượt, kết quả, lý do, mô hình, thời gian ([ADR 0091](adr/0091-assistant-monitoring-screen.md)). Trợ lý chạy bằng quyền người hỏi, chỉ đọc | Trang quản trị cho từng tác tử: bật, tắt, vai trò được dùng, hạn mức lượt gọi. Tác tử làm việc thay người (mở hồ sơ, soạn văn bản) phải chờ người duyệt trước khi ghi |

## Vận hành

| Năng lực | Hiện có | Hướng làm |
|---|---|---|
| Triển khai trên Kubernetes | Docker Compose trên một máy chủ; máy chủ tự kéo tag phát hành mới ([ADR 0036](adr/0036-pull-based-gitops-with-compose.md)) | Bộ manifest Kubernetes sinh từ cùng khai báo dịch vụ, cho đơn vị cần chạy nhiều máy và tự co giãn |

## Đang làm, đã có issue

- Bật lại các job chạy trên máy trắng cho mọi pull request sau ngày 06/12 (#332).
