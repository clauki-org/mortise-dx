#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# `make secrets-scan` và job "Secret scan" của ci.yml (ADR 0098): gitleaks quét các commit tìm khóa API, mật khẩu,
# khóa riêng lọt vào lịch sử git. Không có RANGE thì quét toàn bộ lịch sử; CI đưa RANGE là các commit của pull request
# hay của lần push. Chỉ quét commit, không quét tệp chưa commit: `.env` nằm ngoài git và luôn chứa bí mật thật.
# Báo cáo che giá trị (--redact) nhưng vẫn in từng chỗ tìm thấy (--verbose: luật, tệp, dòng, commit), nên log của CI
# chỉ ra đúng chỗ phải xem mà không lặp lại bí mật.
# Ngoại lệ chỉ cho dương tính giả đã xác minh: tệp `.gitleaks.toml` ở gốc repo (gitleaks tự đọc), mỗi mục kèm lý do.
# Tham số: RANGE=<đầu>..<cuối> (cú pháp của git log), ví dụ RANGE=origin/main..HEAD
set -euo pipefail
cd "$(dirname "$0")/.."

gitleaks=$(scripts/security-tool.sh gitleaks)
args=(git --no-banner --redact --verbose --exit-code 1)
if [[ -n "${RANGE:-}" ]]; then
  echo "Quét bí mật trong các commit $RANGE"
  args+=(--log-opts "$RANGE")
else
  echo "Quét bí mật trong toàn bộ lịch sử git"
fi

if ! "$gitleaks" "${args[@]}" .; then
  echo "gitleaks thấy chuỗi giống bí mật ở tệp và commit nêu trên. Bí mật thật: thu hồi và cấp lại ngay (xóa khỏi" \
    "lịch sử không đủ, nó đã bị đọc), rồi đưa giá trị vào .env. Dương tính giả: thêm ngoại lệ hẹp vào .gitleaks.toml" \
    "kèm lý do (ADR 0098)." >&2
  exit 1
fi
