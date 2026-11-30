# shellcheck shell=bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Khóa và lệnh mã hóa bản sao lưu (ADR 0083), backup.sh và restore.sh nạp tệp này. Khóa nằm ngoài thư mục sao lưu: ai
# chỉ lấy được bản sao lưu thì không đọc được CSDL, tệp hay .env. Mất khóa là mất mọi bản sao lưu đã mã hóa bằng nó.

backup_key="${MORTISE_BACKUP_KEY:-${XDG_CONFIG_HOME:-$HOME/.config}/mortise-dx/backup.key}"

# openssl enc không ghi thuật toán, số vòng PBKDF2 hay hàm băm vào tệp, nên lúc giải mã phải dùng đúng các tham số
# này; đổi chúng là bản sao lưu cũ không mở được. `-pass file:` chỉ đọc dòng đầu của tệp khóa.
backup_openssl() {
  openssl enc -aes-256-cbc -pbkdf2 -iter 100000 -md sha256 -pass "file:$backup_key" "$@"
}

# Đọc stdin, ghi bản mã hóa ra stdout.
backup_encrypt() { backup_openssl -salt; }

# Đọc bản mã hóa từ stdin, ghi bản rõ ra stdout. Sai khóa thì openssl thường báo "bad decrypt", nhưng không phải lần
# nào cũng báo, nên restore.sh đối chiếu backup_key_id với MANIFEST trước khi giải mã.
backup_decrypt() { backup_openssl -d; }

# Dấu của khóa ghi trong MANIFEST: băm của khóa ngẫu nhiên 256 bit, không dùng để suy ra khóa.
backup_key_id() { sha256sum "$backup_key" | cut -d' ' -f1; }

# Tạo khóa khi chưa có, quyền 600. Chỉ backup.sh gọi; khôi phục không bao giờ tạo khóa mới.
backup_key_ensure() {
  [[ ! -f "$backup_key" ]] || return 0
  (
    umask 077
    mkdir -p "$(dirname "$backup_key")"
    openssl rand -hex 32 >"$backup_key"
  )
  echo "Đã tạo khóa sao lưu $backup_key. Chép một bản ra nơi khác (két, máy quản trị): thiếu khóa thì không khôi" \
    "phục được."
}
