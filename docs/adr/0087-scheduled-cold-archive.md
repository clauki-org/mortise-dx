<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0087. Kho lạnh theo lịch: nhật ký, dữ liệu nghiệp vụ đã đóng và số đo thiết bị

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01
- Bổ sung: [ADR 0014](0014-cold-audit-archive.md)

## Bối cảnh

ADR 0014 chuyển nhật ký thay đổi cũ sang Parquet khi người vận hành chạy `make archive`. Hai loại dữ liệu khác cũng
chỉ tăng: bản ghi nghiệp vụ đã đóng của các gói, và lịch sử số đo thiết bị trong Scorpio. Cần chuyển cả ba theo lịch,
không chạy tay, không mất dòng nào, và vẫn truy vấn gộp được.

## Quyết định

**Khai báo của gói.** `app.yaml` có mục tùy chọn `archive` (`contracts/app.schema.json`): mỗi mục là một bảng hay
view trong lược đồ của gói chỉ chứa bản ghi đã đóng, cột khóa (mặc định `id`), cột mốc đóng (timestamptz), số ngày
`after_days`, và `delete_hot`. Schema chỉ nhận định danh SQL đơn giản; bộ cài (`scripts/app_archive.py`) kiểm bảng có
thật, có `tenant_id`, cột khóa, cột mốc đúng kiểu, và nếu `delete_hot` thì bảng hay view xóa được, rồi ghi vào
`core.cold_sources`. Gỡ gói xóa khai báo; tệp đã xuất ở lại kho lạnh. Gói `tasks` khai view `closed_tasks` (việc xong
hay hủy quá 365 ngày, mốc là `updated_at`): đây là gói khai báo có bảng riêng với trạng thái đóng rõ ràng, có trong cả
hai mẫu cài. Hồ sơ đã niêm phong (ADR 0053) khai theo cùng cách: gói viết view nối bảng hồ sơ của mình với
`core.case_seals` theo mã hồ sơ, mốc đóng là `sealed_at`, ví dụ `after_days: 365`.

**Dữ liệu đã đóng.** Mỗi dòng xuất thành bản JSON chuẩn của PostgreSQL cùng SHA-256 của nó, nên một cách xuất dùng được
cho mọi bảng của mọi gói. Bản JSON do hàm `core.cold_row_json` dựng, với múi giờ UTC và dạng số cố định, để băm của một
dòng không đổi theo thiết lập của phiên giữa các lần chạy. Dòng nóng đọc bằng pg8000 rồi nạp vào DuckDB, không qua
`postgres_query`: ở lần xuất thứ hai của một nguồn, khi câu DuckDB có thêm điều kiện so với tệp đã xuất, đọc qua
`postgres_query` báo lỗi đọc lệch cột (BIGINT nhận 137 byte), nguyên nhân chưa xác định. Sau khi ghi tệp, công cụ đọc
lại tệp, tính lại băm từng dòng và so với danh sách định ghi; rồi trong một giao dịch: đối chiếu từng dòng với CSDL nóng
theo khóa và băm, xóa nếu gói cho phép, ghi nhận tệp vào `core.cold_exports` (chỉ thêm) với SHA-256 của tệp và SHA-256
của danh sách băm dòng. Một bước không khớp thì không ghi nhận, không xóa gì.

- Mặc định giữ dòng trong CSDL nóng (`delete_hot` bỏ trống là false). Bảng của gói thường có view và bảng điều hành
  đếm cả bản ghi đã đóng (ví dụ số việc đã xong); xóa mà gói không biết thì con số trên giao diện đổi. Kho lạnh khi đó
  là bản sao có kiểm băm; gói nào muốn CSDL gọn thì khai rõ.
- Xóa chỉ đúng những dòng còn nguyên băm như trong tệp (`DELETE ... USING` theo khóa và băm). Số dòng xóa khác số dòng
  trong tệp thì cả giao dịch lùi lại. Bảng có nhật ký (ADR 0009) thì lần xóa cũng vào nhật ký, kèm giá trị cũ.
- Không dùng mốc thời gian để biết dòng nào đã xuất: lần sau chỉ xuất dòng chưa có trong kho lạnh với đúng khóa và
  băm đó (đọc cột khóa và băm của các tệp đã ghi nhận). Dòng sửa sau khi xuất thì xuất bản mới; bảng ảo gộp lấy bản
  mới nhất. Cách này không bỏ sót dòng có mốc đóng nằm trước lần chạy trước, đổi lại mỗi lần đọc lại mọi dòng đóng
  quá hạn còn trong CSDL nóng.

**Số đo thiết bị.** Đọc qua API temporal của NGSI-LD như context-api: mọi kiểu entity của tenant (`/types`), mọi
entity của kiểu đó, lịch sử trong khoảng [mốc lần trước, mốc lần này), mỗi tenant một tệp mỗi lần. Mốc lần này là
`COLD_READINGS_DAYS` ngày trước, và lùi ít nhất một phút so với lúc chạy, vì Scorpio ghi lịch sử sau khi trả lời lệnh
ghi. Biên của khoảng được lọc lại phía công cụ. Scorpio trả một phần (206 hay `Content-Range`) thì tenant đó báo lỗi,
không ghi nhận. Tệp được đọc lại và kiểm băm như dữ liệu đã đóng.

- Chỉ xuất, không xóa khỏi Scorpio. Xóa từng lần đo qua API của Scorpio 6.0.2 chưa được thử, và xóa trong CSDL riêng
  của Scorpio là sửa dữ liệu của thành phần bên thứ ba (ADR 0012). Dung lượng CSDL của Scorpio vì thế chưa giảm.
- Lần đo đến muộn (thiết bị gửi bù với `observedAt` trước mốc đã xuất) chỉ còn trong Scorpio, không vào tệp nào và
  không có trong `readings_all`; vẫn đọc được qua `/v1/context`.

**Lịch.** Dịch vụ `cold-scheduler` trong compose, chạy cùng lõi, cùng image với `cold-archive`: ngủ tới
`COLD_SCHEDULE_AT` (giờ UTC, mặc định 19:00, tức 2 giờ sáng giờ Việt Nam) rồi chạy một lần. Chọn cách này vì nó chạy
như nhau trên máy phát triển, CI và máy chủ, đi theo `make up`, log nằm cùng log lõi, và không cần cron hay quyền root
trên máy chủ. Timer systemd trong `deploy/` chỉ có trên máy chủ demo; vòng lặp trong một container đã có sẵn image
và kết nối. `COLD_SCHEDULE_AT=off` tắt lịch. Máy tắt đúng giờ chạy thì lần đó bị bỏ, lần sau chạy đêm kế tiếp.

- Một lần chạy làm theo thứ tự: nhật ký cũ hơn `COLD_AUDIT_DAYS` (mặc định 90, bằng cách của ADR 0014, kể cả xóa khỏi
  CSDL), từng nguồn trong `core.cold_sources`, số đo cũ hơn `COLD_READINGS_DAYS` (mặc định 30) của từng tenant. Một
  nguồn lỗi không chặn nguồn khác.
- Mỗi lần chạy ghi một dòng `core.cold_runs`: bắt đầu, kết thúc, `ok`, và mỗi nguồn số dòng xuất, số dòng xóa, kết quả
  kiểm, lỗi. `finished_at` trống là tiến trình chết giữa chừng.
- Mỗi lần chạy một kết nối CSDL mới, đóng khi xong: khóa advisory của `make archive` giữ tới hết phiên. Khóa advisory
  riêng cho cả lần chạy, nên lịch và `make cold-run` không chạy chồng.
- `cold-scheduler` nằm trong danh sách dịch vụ ghi (`scripts/writers.sh`), dừng trong lúc sao lưu và khôi phục.

**Truy vấn.** `make cold-query` có thêm `closed_all` (dòng còn trong CSDL cộng dòng chỉ còn trong kho lạnh, `row` là
JSON) và `readings_all` (tệp tới mốc cộng số đo sau mốc đọc từ Scorpio lúc truy vấn). Chỉ đọc tệp đã ghi nhận trong
`core.cold_exports`. `make cold-verify` kiểm thêm mọi tệp xuất: SHA-256 tệp, băm từng dòng, số dòng.

Kiểm bằng `make test` (xuất, đọc lại, tệp bị sửa hay thiếu dòng bị bắt, khoảng thời gian, giờ lịch) và một bài trong
`make smoke`: một lần chạy trên bảng thử khai `delete_hot` và một lần đo của xa-a, so số dòng, băm, truy vấn gộp và lần
chạy thứ hai không xuất lại. Bài smoke và lần chạy theo lịch trên lõi thật chưa được chạy khi viết ADR này.

## Hệ quả

- Lõi có thêm một container chạy thường trực; RAM của nó chưa đo.
- Nguồn giữ dòng trong CSDL nóng thì mỗi đêm đọc lại mọi dòng đóng quá hạn để so với kho lạnh; chưa đo với bảng lớn.
- Tệp của lần xuất bị hủy (kiểm không khớp) nằm lại trong bucket mà không được đọc, như ADR 0014.
- Cột khóa phải duy nhất trong mỗi tenant; trùng khóa thì số dòng xóa lệch và lần xuất bị hủy.
- Khi giữ dòng nóng, bản ghi đã xuất rồi mở lại (ra khỏi view đã đóng) vẫn hiện trong `closed_all` như dòng `cold`
  tới khi nó đóng lại; kho lạnh không biết bản ghi đã mở lại.
- Gói đổi dạng bảng (thêm, bớt cột) thì tệp cũ và mới có JSON khác dạng; `closed_all` vẫn đọc được vì `row` là JSON.
