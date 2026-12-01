#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Khôi phục lõi từ một thư mục do scripts/backup.sh tạo ra. GHI ĐÈ toàn bộ dữ liệu hiện
# tại: CSDL, tài khoản, quy trình, tệp và dữ liệu thiết bị. Trình tự: kiểm checksum, dừng các
# dịch vụ đang dùng CSDL, nạp lại PostgreSQL, CSDL của Scorpio và SeaweedFS, rồi dựng lại cả lõi. Tệp .enc giải mã bằng
# khóa ở scripts/backup-key.sh (ADR 0083); bản sao lưu làm trước khi có mã hóa không có .enc và vẫn nạp được.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/writers.sh
source scripts/writers.sh
# shellcheck source=scripts/backup-key.sh
source scripts/backup-key.sh

src="${1:-}"
if [[ -z "$src" || ! -d "$src" ]]; then
  echo "Cách dùng: make restore FROM=<thư mục sao lưu>" >&2
  exit 1
fi
if [[ "${CONFIRM:-}" != "yes" ]]; then
  echo "Khôi phục sẽ xóa dữ liệu hiện tại của lõi. Chạy lại với CONFIRM=yes để tiếp tục." >&2
  exit 1
fi

echo "Kiểm tra checksum…"
(cd "$src" && sha256sum --quiet -c SHA256SUMS) || {
  echo "Bản sao lưu hỏng hoặc bị sửa: checksum không khớp." >&2
  exit 1
}

# has_part TÊN: bản sao lưu có phần này, mã hóa hay không. read_part TÊN: ghi bản rõ của phần đó ra stdout.
has_part() { [[ -f "$src/$1.enc" || -f "$src/$1" ]]; }
read_part() {
  if [[ -f "$src/$1.enc" ]]; then backup_decrypt <"$src/$1.enc"; else cat "$src/$1"; fi
}

# Kiểm khóa trước khi dừng hay ghi đè bất cứ thứ gì: sai khóa thì openssl không phải lần nào cũng báo lỗi, và lỗi giữa
# lúc nạp có thể để lại CSDL đã xóa mà chưa nạp lại.
if [[ -f "$src/env.enc" ]]; then
  if [[ ! -f "$backup_key" ]]; then
    echo "Không thấy khóa sao lưu $backup_key. Chép khóa đã dùng khi sao lưu vào đó, hoặc trỏ MORTISE_BACKUP_KEY tới" \
      "nó, rồi chạy lại." >&2
    exit 1
  fi
  if ! grep -qx "backup_key_sha256=$(backup_key_id)" "$src/MANIFEST"; then
    echo "Khóa $backup_key không phải khóa đã mã hóa bản sao lưu này (dấu khác backup_key_sha256 trong MANIFEST)." >&2
    exit 1
  fi
fi

# Mật khẩu vai trò trong bản dump là của .env lúc sao lưu. Dùng .env khác thì Keycloak,
# Hasura và Flowable không đăng nhập được vào CSDL sau khi khôi phục.
env_file=$(mktemp)
trap 'rm -f "$env_file"' EXIT
read_part env >"$env_file" || {
  echo "Không giải mã được .env của bản sao lưu bằng $backup_key." >&2
  exit 1
}
if [[ -f .env ]] && ! cmp -s .env "$env_file"; then
  cp .env ".env.before-restore"
  echo "Đã lưu .env hiện tại thành .env.before-restore"
fi
install -m 600 "$env_file" .env

# Mọi dịch vụ ghi (scripts/writers.sh) phải dừng trong lúc nạp, nếu không chúng ghi xen vào dữ liệu đang bị ghi đè:
# bảng và kho tệp lệch nhau, nhật ký thay đổi có dòng không khớp băm sao lưu.
# `--profile ocr`: writers có dịch vụ ocr ngoài profile mặc định; thiếu cờ thì compose báo không có dịch vụ đó và
# không dừng dịch vụ nào. Nạp xong, ocr không tự bật lại; chạy `make ocr-up` nếu cần.
docker compose --profile ocr stop "${writers[@]}" >/dev/null 2>&1 || true
docker compose up -d --wait postgres scorpio-db >/dev/null

# load_cluster DỊCH_VỤ TÀI_KHOẢN PHẦN [MẪU_LỖI_VÔ_HẠI...]: nạp bản pg_dumpall vào một cụm PostgreSQL.
load_cluster() {
  local service="$1" user="$2" dump="$3" log="$src/restore-$1.log" pattern
  local harmless=(-e 'current user cannot be dropped' -e "role \"$user\" already exists")
  for pattern in "${@:4}"; do harmless+=(-e "$pattern"); done
  # Ngắt mọi kết nối còn sót để DROP DATABASE trong bản dump không bị chặn.
  docker compose exec -T "$service" psql -U "$user" -d postgres -q -c \
    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE pid <> pg_backend_pid() AND datname IS NOT NULL;" >/dev/null
  # ON_ERROR_STOP=0: lỗi của từng câu lệnh SQL không làm psql dừng, nên psql chỉ thoát khác 0 khi hỏng
  # hạ tầng (mất kết nối, dịch vụ không chạy, tệp nén hỏng). Khi đó bản dump --clean có thể đã xóa
  # CSDL mà chưa nạp lại, nên dừng ngay chứ không coi là xong.
  if ! read_part "$dump" | gunzip -c |
    docker compose exec -T "$service" psql -U "$user" -d postgres -q -v ON_ERROR_STOP=0 >/dev/null 2>"$log"; then
    echo "Nạp $service bị ngắt giữa chừng; dữ liệu của $service có thể đã mất. Xem $log rồi khôi phục lại." >&2
    exit 1
  fi
  # Bản dump --clean có câu lệnh xóa và tạo lại vai trò đang đăng nhập; lỗi đó vô hại. Lỗi khác
  # thì dừng để quản trị viên xem log thay vì dựng lõi trên dữ liệu dở dang.
  if grep -v "${harmless[@]}" "$log" | grep -q -e 'ERROR' -e 'FATAL'; then
    echo "Nạp $service có lỗi, xem $log" >&2
    exit 1
  fi
  rm -f "$log"
}

echo "Nạp PostgreSQL…"
load_cluster postgres postgres postgres.sql.gz
# Bản sao lưu làm trước khi có Scorpio không có tệp này; khi đó giữ CSDL Scorpio hiện tại.
if has_part scorpio.sql.gz; then
  echo "Nạp Scorpio…"
  # Image PostGIS dựng sẵn CSDL mẫu template_postgis và schema của tiện ích (tiger, topology) trong
  # mỗi CSDL; bản dump tạo lại chúng nên báo "đã có", không mất dữ liệu.
  load_cluster scorpio-db scorpio scorpio.sql.gz 'cannot drop a template database' \
    'database "template_postgis" already exists' 'schema "tiger" already exists' 'schema "topology" already exists'

fi

# Bản sao lưu làm trước khi có MQTT không có tệp này; khi đó giữ tài khoản thiết bị hiện tại. start.sh của
# Mosquitto chỉnh quyền tệp và đặt lại tài khoản cầu nối theo .env khi dựng lại.
if has_part mqtt-auth.tar.gz; then
  echo "Nạp tài khoản MQTT…"
  read_part mqtt-auth.tar.gz |
    docker compose run --rm --no-deps -T --entrypoint sh mosquitto -c 'tar xzf - -C /mosquitto/auth'
fi

echo "Nạp SeaweedFS…"
read_part seaweed.tar.gz | docker compose run --rm --no-deps -T --entrypoint sh seaweedfs -c \
  'find /data -mindepth 1 -delete && tar xzf - -C /data'

echo "Dựng lại lõi…"
scripts/compose.sh up -d --wait
# Nhật ký thay đổi khôi phục phải nguyên vẹn và khớp băm cuối ghi lúc sao lưu.
if grep -q '^audit_head=' "$src/MANIFEST"; then
  scripts/audit-verify.sh "$src"
fi
# Dòng nhật ký đã chuyển sang kho lạnh chỉ còn trong tệp (ADR 0014): tính lại chuỗi của mọi đoạn từ tệp đã khôi phục.
segments=$(docker compose exec -T postgres psql -qAtX -U postgres -d mortise -c 'SELECT count(*) FROM core.audit_segments')
if [[ "$segments" != 0 ]]; then
  scripts/compose.sh run tools cold-archive verify || {
    echo "Kho lạnh của nhật ký không khớp core.audit_segments trong bản sao lưu này." >&2
    exit 1
  }
fi
# Bản sao lưu phải nhất quán giữa core.files và kho tệp (backup.sh dừng dịch vụ ghi trong lúc chép).
scripts/files-verify.sh || {
  echo "core.files và kho tệp lệch nhau trong bản sao lưu này; xem danh sách ở trên." >&2
  exit 1
}
echo "Khôi phục xong. Kiểm tra bằng 'make smoke'."
