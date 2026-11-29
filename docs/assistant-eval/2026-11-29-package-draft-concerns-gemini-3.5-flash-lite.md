<!--
SPDX-FileCopyrightText: 2026 Mortise DX contributors
SPDX-License-Identifier: Apache-2.0
-->

# Lượt đo nhận xét về nhu cầu của bản nháp cấu hình gói 2026-11-29

Đo phần `concerns` của [ADR 0071](../adr/0071-package-config-drafts.md): mô hình có chỉ ra đúng đoạn khi nhu cầu mâu
thuẫn, và có để trống khi nhu cầu rõ không, tức là không đổ lỗi cho người viết nhu cầu khi họ viết đúng.

## Cách đo

- Mã nguồn: pull request thêm tệp này, dựng trên `main` ở commit 2e40585; `make reset`, dựng lại image, `make seed`.
- Mô hình: `gemini-3.5-flash-lite` qua API tương thích OpenAI, khai trong `.env`; `ASSISTANT_DRAFT_NUM_PREDICT=4000`,
  `ASSISTANT_TIMEOUT_SECONDS=150`.
- Gọi `POST /v1/assistant/package-drafts` qua cổng bằng token của `admin.a`, mỗi nhu cầu một lần.

## Kết quả

| Nhu cầu | Kết quả | Nhận xét về nhu cầu |
|---|---|---|
| Nhu cầu của gói kho trong [lượt đo 2026-11-28](2026-11-28-package-draft-gemini-3.5-flash-lite.md) | `drafted` sau một lượt sửa, 7 tệp | không có |
| "Cần một danh sách nhân viên có mã, tên, chức vụ. Danh sách nhân viên chỉ quản trị đơn vị được xem. Mọi cán bộ trong xã đều xem được danh sách nhân viên." | `drafted` sau một lượt sửa, 2 tệp | `contradictory`, hai đoạn: "Danh sách nhân viên chỉ quản trị đơn vị được xem." và "Mọi cán bộ trong xã đều xem được danh sách nhân viên." |
| "Cần một bản đồ các điểm của đơn vị, tô màu theo trạng thái." | `drafted` sau một lượt sửa, 2 tệp | không có |

Với bản đầu của luật trong prompt (chỉ định nghĩa hai loại nhận xét), cùng nhu cầu mâu thuẫn trên cho `concerns` rỗng:
mô hình tạo hai mục danh mục, mỗi mục cho một nhóm người xem, mà không nói gì. Luật hiện tại dặn đọc lại nhu cầu trước
khi soạn, cho một ví dụ mâu thuẫn về quyền xem và cấm tách thành hai mục để né; lần gọi thẳng mô hình với luật đó cho
đúng hai đoạn trên, nhu cầu bản đồ vẫn cho `concerns` rỗng.

Mỗi nhu cầu chỉ chạy một lần, nên đây là một mẫu, không phải tỉ lệ. Chưa đo nhu cầu chưa rõ (`unclear`), chưa đo
`qwen3.5:4b`.
