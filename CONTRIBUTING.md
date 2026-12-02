<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Đóng góp

Tài liệu này nói cách làm việc trong repo; quy tắc code chi tiết ở [AGENTS.md](AGENTS.md).

## Trước khi bắt đầu

- Lỗi: mở issue từ mẫu Báo lỗi, ghi commit, hệ điều hành, lệnh đã chạy và nguyên văn kết quả.
- Tính năng: mở issue từ mẫu Tính năng; việc đã lên kế hoạch dùng mẫu Công việc.

Mỗi pull request ứng với một issue. Việc lớn tách thành nhiều issue.

## Làm việc ở máy

Cần Docker Engine 24+ với Compose v2, GNU Make, `curl`, `jq`, `openssl`, và [`uv`](https://docs.astral.sh/uv/)
(để chạy REUSE, shellcheck, yamllint mà không phải cài riêng); sửa giao diện cần thêm Node.js 26. Sau khi clone, chạy `make hooks` một lần để lỗi bị
chặn trước khi push.

```bash
make up           # dựng lõi
make seed         # tài khoản demo và quyền dữ liệu
make smoke        # kiểm tra đầu-cuối qua cổng
make test         # kiểm thử đơn vị dịch vụ tự viết
make check-fast   # giấy phép, cú pháp compose, shell, YAML, Python, hợp đồng API, ghim và giấy phép phụ thuộc; CI chạy đúng lệnh này
make secrets-scan RANGE=origin/main..HEAD  # bí mật lọt vào commit của nhánh (gitleaks); CI chạy đúng lệnh này
make contracts    # xuất lại OpenAPI sau khi đổi route hay model của dịch vụ tự viết
make help         # mọi lệnh
```

Đổi lược đồ CSDL của lõi: `make migrate-new NAME=<ten_ngan>`, viết cả phần `up` và `down`, rồi `make up`. Không sửa
migration đã merge vào `main`; muốn đổi thì viết migration mới ([ADR 0005](docs/adr/0005-schema-migrations.md)).

## Nhánh, commit và pull request

Tên nhánh, tiêu đề và thân pull request, cỡ pull request, mục CHANGELOG: theo
[AGENTS.md mục 4](AGENTS.md#4-git-nhánh-pull-request). Ví dụ tiêu đề: `feat(workflow): add BPMN engine to the core`.
Type: `feat`, `fix`, `refactor`, `docs`, `chore`, `test`, `ci`. Scope hay dùng: `platform`, `core`, `web`, `app`, `ai`,
`ops`, `adr`, `deps`.

- Commit trong nhánh viết thế nào cũng được; chúng được squash khi merge.
- CI phải xanh và có một thành viên khác duyệt. Nhánh tự xóa sau khi merge.

## Quyết định

Thay đổi kiến trúc, phạm vi, thành phần hay quy ước đi kèm một bản ghi trong [docs/adr/](docs/adr/README.md) ở cùng
pull request. Câu hỏi còn mở là issue gắn nhãn `needs-decision`.

## Giấy phép

Đóng góp của bạn phát hành theo [Apache License 2.0](LICENSE), như phần còn lại của dự án. Thành phần bên thứ ba mới
phải có giấy phép OSI và được ghi vào bảng giấy phép
([ADR 0002](docs/adr/0002-core-components.md)).
