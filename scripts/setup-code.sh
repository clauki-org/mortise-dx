#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Cấp mã thiết lập dùng một lần cho trang /setup (ADR 0109) và in mã cùng địa chỉ ra terminal. CSDL chỉ giữ băm
# SHA-256 của mã (core.setup_state), kèm hạn và số lần nhập sai tối đa; mã gốc không ghi vào tệp, .env hay log nào.
# Cấp lại thì mã cũ hết dùng được và số lần sai về 0. Bản cài đã thiết lập xong thì không cấp gì: /setup khóa vĩnh viễn.
#   scripts/setup-code.sh <tenant gốc>   scripts/install.sh gọi cho mẫu có `setup: true`
#   scripts/setup-code.sh                make setup-code: cấp lại cho tenant đang chờ (mã hết hạn, nhập sai quá lượt)
# Hạn (giờ) và số lần sai trước mỗi lần khóa tạm (1, 2, 4... phút, trần 30 phút) đọc từ SETUP_CODE_HOURS (mặc định
# 24) và SETUP_CODE_ATTEMPTS (mặc định 10).
set -euo pipefail
cd "$(dirname "$0")/.."
set -a
# shellcheck source=/dev/null
source .env
set +a

hours="${SETUP_CODE_HOURS:-24}"
attempts="${SETUP_CODE_ATTEMPTS:-10}"
if [[ ! "$hours" =~ ^[1-9][0-9]{0,2}$ || ! "$attempts" =~ ^[1-9][0-9]?$ ]]; then
  echo "SETUP_CODE_HOURS phải là số giờ 1 đến 999, SETUP_CODE_ATTEMPTS là số lần 1 đến 99." >&2
  exit 1
fi

sql() { docker compose exec -T postgres psql -qAtX -v ON_ERROR_STOP=1 --username hasura --dbname mortise "$@"; }

root="${1:-}"
if [[ -z "$root" ]]; then
  root=$(sql <<<"SELECT root_tenant_id FROM core.setup_state WHERE completed_at IS NULL")
  if [[ -z "$root" ]]; then
    state=$(sql <<<"SELECT core.setup_status()")
    if [[ "$state" == "done" ]]; then
      echo "Bản cài đã thiết lập xong; trang /setup đã khóa, không cấp mã mới."
    else
      echo "Bản cài này không có bước thiết lập: chỉ mẫu có setup: true (make install PRESET=blank) mới có." >&2
    fi
    exit 1
  fi
fi
if [[ ! "$root" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ || "$(sql -v "t=$root" <<<"SELECT count(*) FROM core.tenants WHERE id = :'t' AND parent_id IS NULL")" != 1 ]]; then
  echo "Không có tenant gốc '$root' trong core.tenants; chạy make install PRESET=<mẫu> trước." >&2
  exit 1
fi

# 20 ký tự từ 31 chữ và số không dễ nhầm (bỏ 0, O, 1, I, L), khoảng 99 bit: đoán thử trong số lượt cho phép là vô
# vọng, và băm SHA-256 không muối vẫn đủ vì mã không đoán được. Chuẩn hóa (chữ hoa, bỏ gạch) phải giống
# core/workflow-api/app/setup_rules.py, nếu không mã đúng gõ có gạch sẽ bị tính là sai.
read -r code hash < <(python3 -c '
import hashlib, secrets
alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
raw = "".join(secrets.choice(alphabet) for _ in range(20))
shown = "-".join(raw[i:i + 4] for i in range(0, 20, 4))
print(shown, hashlib.sha256(raw.encode()).hexdigest())
')

# Chỉ băm đi qua dòng lệnh của psql (dòng lệnh thấy được trong ps); mã gốc chỉ in ra dưới đây.
issued=$(sql -v "root=$root" -v "hash=$hash" -v "hours=$hours" -v "attempts=$attempts" <<'SQL'
INSERT INTO core.setup_state (root_tenant_id, code_hash, expires_at, attempts_per_lock)
VALUES (:'root', :'hash', now() + make_interval(hours => :hours), :attempts)
ON CONFLICT (singleton) DO UPDATE SET code_hash = EXCLUDED.code_hash, expires_at = EXCLUDED.expires_at,
    attempts_per_lock = EXCLUDED.attempts_per_lock, failed_attempts = 0, locked_until = NULL
WHERE core.setup_state.completed_at IS NULL
RETURNING to_char(expires_at AT TIME ZONE 'Asia/Ho_Chi_Minh', 'HH24:MI DD/MM/YYYY');
SQL
)
if [[ -z "$issued" ]]; then
  echo "Bản cài đã thiết lập xong; trang /setup đã khóa, không cấp mã mới."
  exit 0
fi
cat <<EOF

Thiết lập bản cài trên trình duyệt: ${MORTISE_PUBLIC_URL:-http://localhost:9080}/setup
Mã thiết lập (dùng một lần, hết hạn lúc $issued giờ Việt Nam, cứ $attempts lần nhập sai thì khóa tạm vài phút):

    $code

Mã không được lưu ở đâu khác. Mất mã, hết hạn hay bị khóa thì chạy: make setup-code

EOF
