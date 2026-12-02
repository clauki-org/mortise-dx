<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# 0095. Kho dữ liệu: bảng tổng hợp trên kho lạnh và đường đọc lake-api theo tenant

- Trạng thái: Chấp nhận
- Ngày: 2026-12-01

## Bối cảnh

Kho lạnh ([ADR 0014](0014-cold-audit-archive.md), [ADR 0087](0087-scheduled-cold-archive.md)) chuyển nhật ký, bản
ghi đã đóng và số đo thiết bị sang Parquet mỗi đêm, nhưng chỉ người vận hành đọc được, bằng `make cold-query` với
tài khoản postgres. Người của đơn vị không xem được số theo tháng đã chuyển sang kho lạnh; lãnh đạo tỉnh không xem
được số của các xã trên dữ liệu đó.

Ràng buộc:

- Tệp kho lạnh của nhật ký và của dữ liệu đã đóng chứa dòng của mọi tenant. Khóa S3 của SeaweedFS là khóa chung.
- Tenant cha chỉ đọc số tổng hợp của tenant con trực tiếp, không đọc dòng gốc
  ([ADR 0016](0016-parent-tenant-rollup.md)); ADR đó đã bác cách cho một dịch vụ giữ khóa đọc mọi tenant.
- Lõi không biết nghiệp vụ: lõi không biết "diện tích vượt" hay "tỉnh".
- Không cho câu SQL tùy ý qua cổng.

## Quyết định

**Bảng tổng hợp cố định.** Sau mỗi lần chạy kho lạnh (lịch đêm hay `make cold-run`), cold-archive dựng ba bảng, mỗi
bảng mỗi tenant một tệp Parquet `lake/<bảng>/<tenant>/<thời điểm>.parquet`, ghi vào `core.lake_files` (chỉ thêm) kèm
SHA-256 của tệp và của nội dung. `make lake-build` chỉ dựng lại ba bảng, không xuất hay xóa gì.

| Bảng | Kỳ | Cột | Nguồn |
|---|---|---|---|
| `readings_daily` | ngày | thiết bị, số đo, số lần đo, nhỏ nhất, trung bình, lớn nhất | `readings_all`: tệp kho lạnh và lịch sử Scorpio sau mốc |
| `closed_monthly` | tháng | gói, nguồn, số bản ghi | `closed_all`: mỗi bản ghi một lần, nóng hay chỉ còn trong kho lạnh |
| `audit_daily` | ngày | bảng, thao tác, số thay đổi | đếm trong PostgreSQL cho dòng còn nóng, cộng đếm trên tệp của các đoạn |

- Chỉ số đếm và số đo đã gộp. Không có người làm, khóa bản ghi hay giá trị của dòng: bảng nào cũng có thể đến tay đơn
  vị cấp trên, và theo ADR 0016 thêm một cột là mở thêm dữ liệu. Thêm bảng hay cột là sửa danh sách trong
  `core/cold-archive/app/lake.py`, `app/api_policy.py` và ràng buộc của `core.lake_files`, review như đổi quyền.
- Danh sách cố định thay cho khai báo của gói: số của một gói (ví dụ diện tích vượt theo tháng của gói cơ sở vật chất)
  đã có view tổng hợp riêng của gói qua Hasura (ADR 0016, ADR 0033); khai báo bảng tổng hợp trong `app.yaml` cần một
  quyết định riêng về quyền của từng cột.
- Số đo chỉ tính giá trị đọc được thành số; giá trị chữ bị bỏ. Ngày và tháng theo giờ lệch `COLD_LAKE_UTC_OFFSET`
  (mặc định 7, giờ Việt Nam), vì tính theo UTC thì số đo buổi sáng rơi vào ngày hôm trước.
- Phần nhật ký còn nóng đếm trong PostgreSQL rồi nạp số đếm vào DuckDB, không qua `postgres_query`: ADR 0087 đã gặp
  lỗi đọc lệch cột khi DuckDB đẩy điều kiện vào câu đó. Danh sách đoạn và đếm nóng đọc trong một ảnh chụp
  (`REPEATABLE READ`), nên `make archive` chạy chen giữa không làm đếm hai lần.
- Nội dung của một tenant không đổi so với tệp mới nhất thì không ghi tệp mới; tenant chưa từng có số thì không có tệp.
- Mỗi bảng là một mục trong báo cáo của lần chạy (`lake.<bảng>`); bảng lỗi không chặn bảng khác.

**Đường đọc `lake-api`.** Dịch vụ mới trong compose, cùng mã với cold-archive (`app/api.py`), image riêng như
`cold-scheduler`, sau APISIX tại `/v1/lake/*`, chỉ `GET`, kiểm token lần nữa như context-api.

- Vai trò CSDL `lake_api` (mật khẩu `LAKE_DB_PASSWORD`) chỉ đọc `core.lake_files`, `core.cold_exports`,
  `core.cold_sources`, `core.audit_concealed` và cột `id`, `parent_id` của `core.tenants`. Dịch vụ không có mật khẩu
  postgres, không gắn PostgreSQL vào DuckDB, không đọc bảng nghiệp vụ nào: mọi số trả về đọc từ tệp mà danh mục chỉ ra.
- Khóa S3 là khóa chung của SeaweedFS, đọc được mọi tệp kho lạnh. Chưa tách được vì SeaweedFS của lõi chỉ có một
  khóa; vì vậy mọi câu đọc dòng lọc theo tenant của token, truyền bằng tham số, và kiểm thử phủ trường hợp tệp chứa
  dòng của tenant khác. Đây là rủi ro còn lại của quyết định: lỗi ở lớp lọc của lake-api lộ dữ liệu của tenant khác.
- Đường cố định, không nhận SQL: `catalog`, `aggregates/{bảng}?scope=own|children&from&to`, `archive/sources`,
  `archive/rows?source&page&size`, `archive/files/{id}/check`. Hợp đồng: `contracts/lake-api.openapi.json`.

**Quyền.**

- Mọi người có tenant đọc `readings_daily` và `closed_monthly` của đơn vị mình. `audit_daily` chỉ quản trị đơn vị và
  `rollup_reader` đọc, như trang nhật ký thay đổi chỉ cho quản trị đơn vị ([ADR 0089](0089-audit-log-screen-and-verification.md)).
- `scope=children` chỉ cho `rollup_reader`, trả số của các đơn vị con trực tiếp theo `core.tenants.parent_id`; không
  có tham số nào chọn tenant.
- Dòng gốc đã lưu trữ chỉ `tenant_admin`, chỉ dòng của đơn vị mình: số đo (chỉ tệp của đơn vị) và bản ghi đã đóng của
  từng nguồn (tệp chung, lọc dòng). Bảng có dòng riêng trong `core.audit_concealed` thì trả khóa, thời điểm, băm và kết
  quả kiểm, không trả nội dung (cùng quy tắc với ADR 0089); gói khai view đã đóng trên bảng có dòng riêng thì gọi
  `core.audit_conceal` cho cả view. Dòng nhật ký đã lưu trữ không có trên đường này: dòng nóng đã có trang nhật ký, chuỗi
  băm chung của mọi tenant vẫn kiểm bằng `make cold-verify`.
- "Chống sửa xóa": kho lạnh không có đường ghi. Mỗi dòng gốc kèm băm và kết quả tính lại băm từ nội dung trong tệp;
  "Kiểm tệp" đọc lại một tệp có dòng của đơn vị, so SHA-256 tệp, băm từng dòng, số dòng và băm danh sách dòng với
  `core.cold_exports`, như `make cold-verify`. Tệp không có dòng của đơn vị trả 404 như tệp không có.

**Giao diện.** Trang "Kho dữ liệu" ở nhóm "Chung" cho mọi người: chọn bảng, phạm vi (khi có đơn vị con), khoảng ngày;
biểu đồ cột dùng `ChartView` của bảng điều hành (cộng theo kỳ, hay theo đơn vị khi xem đơn vị con) và bảng dòng. Quản
trị đơn vị thấy thêm phần "Dữ liệu gốc đã lưu trữ": chọn nguồn, từng trang 50 dòng, danh sách tệp với SHA-256 và nút
"Kiểm tệp".

**Kiểm thử.** `make test`: gộp theo ngày giờ địa phương, bỏ giá trị chữ, nhật ký nóng cộng tệp, không có cột người
làm; tenant chỉ từ token, `children` cần `rollup_reader`, tệp chung chỉ trả dòng của đơn vị, nguồn bị giấu không trả
nội dung, tệp bị sửa bị bắt. `make smoke` có thêm bài đọc qua cổng sau lần chạy kho lạnh sẵn có (`user.a`,
`leader.tinh`, `user.b`, `admin.a`). `make e2e` (`lake.spec.ts`) tự ghi một lần đo vào Scorpio và chạy `cold-archive
run` chỉ cho số đo (nhật ký và dữ liệu đã đóng để 36500 ngày), vì lake-api không có đường ghi và dữ liệu sau seed chưa
có gì trong kho lạnh.

## Hệ quả

- Lõi có thêm một container chạy thường trực và một vai trò CSDL (`LAKE_DB_PASSWORD`, `make up` tự thêm vào `.env`).
- Bảng tổng hợp chỉ mới tới lần dựng gần nhất (thường là đêm qua); số trong ngày vẫn xem trên bảng điều hành của gói.
- Mỗi lần dựng đọc lại toàn bộ nguồn: mọi tệp kho lạnh, nhật ký nóng, bản ghi đã đóng còn nóng và lịch sử số đo Scorpio
  sau mốc. Thời gian và RAM với dữ liệu lớn chưa đo.
- Tệp tổng hợp cũ ở lại bucket (danh mục chỉ thêm); số tệp tăng theo số lần nội dung đổi.
- Đọc dòng gốc quét mọi tệp của nguồn mỗi trang; nguồn có nhiều tệp lớn thì trang chậm, chưa đo.
- Số đo đến muộn, với `observedAt` trước mốc đã xuất (ADR 0087), cũng thiếu trong bảng tổng hợp.
