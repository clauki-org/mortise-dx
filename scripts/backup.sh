#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Sao lưu toàn bộ trạng thái của lõi vào một thư mục có dấu thời gian:
#   postgres.sql.gz.enc  mọi CSDL và vai trò (Keycloak, Flowable, mortise kèm metadata Hasura)
#   scorpio.sql.gz.enc   CSDL riêng của Scorpio, gồm CSDL của từng tenant (ADR 0012)
#   mqtt-auth.tar.gz.enc tài khoản và quyền MQTT của thiết bị (băm mật khẩu, không phải mật khẩu)
#   seaweed.tar.gz.enc   dữ liệu lưu trữ đối tượng, gồm kho metadata của filer giữ khóa của từng khối tệp
#   env.enc              bản sao .env (mật khẩu vai trò CSDL trong bản dump khớp với tệp này)
#   MANIFEST, SHA256SUMS bản rõ: image, commit, băm cuối của nhật ký, dấu của khóa; checksum của các tệp trên
# Tệp .enc mã hóa bằng khóa ở scripts/backup-key.sh, nằm ngoài thư mục sao lưu (ADR 0083). Khôi phục bằng
# scripts/restore.sh. Thư mục mặc định nằm ngoài repo để bản sao lưu chứa bí mật không bao giờ lọt vào git. Trong lúc sao lưu, các dịch vụ ghi dữ liệu (scripts/writers.sh) dừng, kể
# cả cổng: người dùng và thiết bị không gọi được lõi cho tới khi sao lưu xong.
set -euo pipefail
cd "$(dirname "$0")/.."
# shellcheck source=scripts/writers.sh
source scripts/writers.sh
# shellcheck source=scripts/backup-key.sh
source scripts/backup-key.sh

root="${BACKUP_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/mortise-dx/backups}"
dest="$root/$(date -u +%Y%m%dT%H%M%SZ)"

if [[ ! -f .env ]]; then
  echo "Không thấy .env: lõi chưa được dựng bằng 'make up' trong thư mục này." >&2
  exit 1
fi
# `--profile ocr`: dịch vụ ocr (scripts/writers.sh) ghi CSDL mà nằm ngoài profile mặc định; thiếu cờ này thì
# compose không thấy nó để dừng.
running=$(docker compose --profile ocr ps --status running --services)
for service in postgres scorpio-db; do
  if ! grep -qx "$service" <<<"$running"; then
    echo "$service không chạy. Chạy 'make up' trước khi sao lưu." >&2
    exit 1
  fi
done

umask 077
backup_key_ensure
mkdir -p "$dest"
echo "Sao lưu vào $dest"

# Mỗi pg_dumpall nhất quán riêng, nhưng PostgreSQL, Scorpio và kho tệp được chép lần lượt: dịch vụ còn chạy thì tệp
# tải lên giữa hai lần chép chỉ có ở một bên (đối tượng không có dòng core.files, hay dòng không có nội dung), số đo
# ghi giữa hai lần dump chỉ có ở một CSDL. Dừng mọi dịch vụ ghi trước khi chép, bật lại cả khi sao lưu lỗi giữa chừng;
# chỉ bật lại dịch vụ đã chạy trước đó.
stopped=()
for service in "${writers[@]}"; do
  if grep -qx "$service" <<<"$running"; then stopped+=("$service"); fi
done
restart() {
  [[ ${#stopped[@]} -eq 0 ]] || scripts/compose.sh up -d --wait --no-recreate "${stopped[@]}" >/dev/null ||
    echo "Không bật lại được ${stopped[*]}; chạy 'make up' để dựng lại lõi." >&2
}
trap restart EXIT
echo "Dừng dịch vụ ghi dữ liệu trong lúc sao lưu: ${stopped[*]}"
[[ ${#stopped[@]} -eq 0 ]] || docker compose --profile ocr stop "${stopped[@]}" >/dev/null

# Băm cuối của nhật ký thay đổi, đọc trước khi dump nên chắc chắn có trong bản dump; khôi phục xong
# audit-verify đối chiếu với nó (ADR 0009). Dòng cuối đã chuyển sang kho lạnh và xóa khỏi CSDL thì lấy băm cuối
# của đoạn cuối (core.audit_segments), cũng nằm trong bản dump.
audit_head=$(docker compose exec -T postgres psql -qAtX -U postgres -d mortise \
  -c "SELECT t.id || ':' || encode(t.hash, 'hex') FROM (
        (SELECT id, hash FROM core.audit_log ORDER BY id DESC LIMIT 1)
        UNION ALL (SELECT last_id, last_hash FROM core.audit_segments ORDER BY last_id DESC LIMIT 1)
      ) t ORDER BY t.id DESC LIMIT 1")

docker compose exec -T postgres pg_dumpall -U postgres --clean --if-exists | gzip | backup_encrypt \
  >"$dest/postgres.sql.gz.enc"
echo "  PostgreSQL: xong"

# Scorpio tạo một CSDL cho mỗi tenant, nên dump cả cụm thay vì một CSDL.
docker compose exec -T scorpio-db pg_dumpall -U scorpio --clean --if-exists | gzip | backup_encrypt \
  >"$dest/scorpio.sql.gz.enc"
echo "  Scorpio: xong"

# Mosquitto và SeaweedFS đã dừng: chép volume bằng đúng image của dịch vụ để không thêm image mới chỉ để chạy tar.
docker compose run --rm --no-deps -T --entrypoint tar mosquitto czf - -C /mosquitto/auth passwd acl |
  backup_encrypt >"$dest/mqtt-auth.tar.gz.enc"
echo "  Tài khoản MQTT: xong"

docker compose run --rm --no-deps -T --entrypoint tar seaweedfs czf - -C /data . | backup_encrypt \
  >"$dest/seaweed.tar.gz.enc"
echo "  SeaweedFS: xong"

trap - EXIT
restart
echo "Đã bật lại dịch vụ."

backup_encrypt <.env >"$dest/env.enc"
{
  echo "created_utc=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "git_commit=$(git rev-parse --short HEAD 2>/dev/null || echo unknown)"
  docker compose config --images | sort | sed 's/^/image=/'
  [[ -z "$audit_head" ]] || echo "audit_head=$audit_head"
  echo "backup_key_sha256=$(backup_key_id)"
} >"$dest/MANIFEST"
(cd "$dest" && sha256sum postgres.sql.gz.enc scorpio.sql.gz.enc mqtt-auth.tar.gz.enc seaweed.tar.gz.enc env.enc \
  MANIFEST >SHA256SUMS)

echo "Hoàn tất. Bản sao lưu đã mã hóa bằng $backup_key; khôi phục cần đúng khóa này."
echo "Khôi phục: make restore FROM=$dest"
