#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Cài, gỡ, kiểm và xem trạng thái một gói Tầng 3 trên lõi đang chạy. Đọc apps/<gói>/app.yaml
# (contracts/app.schema.json) để biết lược đồ, thư mục migration và thư mục metadata Hasura.
# Migration chạy bằng dbmate với thư mục và bảng theo dõi riêng của gói (ADR 0005); metadata
# Hasura áp bằng scripts/hasura-metadata.py như bảng của lõi; quy trình, khai báo bước và menu nạp bằng
# scripts/app-deploy.py cho mọi tenant đang có. Cài: migrate, áp metadata, nạp. Gỡ: xóa phần đã nạp, bỏ đăng ký
# metadata rồi mới lùi migration, để Hasura không trỏ tới bảng đã xóa. Chạy lại nhiều lần không lỗi; tenant tạo
# sau khi cài gói thì chạy lại app-install để nhận quy trình và menu của gói. Trước khi cài, gói qua đúng bộ kiểm của
# make check-fast (scripts/contracts.sh package); lỗi thì dừng trước khi đụng CSDL. `check` chỉ chạy bộ kiểm đó,
# không cần lõi đang chạy. `migrate` chỉ chạy migration của gói, cho make install nâng cấp bản cài cũ trước seed.
# Gọi qua Makefile: make app-install|app-uninstall|app-status|app-check APP=<gói>.
set -euo pipefail
cd "$(dirname "$0")/.."

app="${1:-}"
action="${2:-}"
manifest="apps/$app/app.yaml"
if [[ ! "$app" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ || ! -f "$manifest" || ! "$action" =~ ^(install|uninstall|status|check|migrate)$ ]]
then
  echo "Cách dùng: make app-install|app-uninstall|app-status|app-check APP=<gói>" \
    "(gói là thư mục trong apps/ có app.yaml)" >&2
  exit 1
fi
# Chỉ kiểm khi cài: gói đang lỗi vẫn phải gỡ được và xem được trạng thái.
if [[ "$action" == install || "$action" == check ]]; then
  if ! scripts/contracts.sh package "$app"; then
    echo "Gói $app chưa cài: sửa lỗi ở trên rồi chạy lại. Chưa có gì được ghi vào CSDL." >&2
    exit 1
  fi
  if [[ "$action" == check ]]; then exit 0; fi
fi
# .env do `make env` sinh ra và không có trong repo, nên shellcheck không đọc theo.
set -a
# shellcheck source=/dev/null
source .env
set +a
# Gỡ gói xóa lược đồ của gói cùng toàn bộ dữ liệu của mọi tenant trong đó, nên phải xác nhận như make restore.
if [[ "$action" == uninstall && "${CONFIRM:-}" != yes ]]; then
  echo "Gỡ gói $app sẽ xóa toàn bộ dữ liệu của gói ở mọi tenant, kể cả hồ sơ đang chạy theo quy trình của gói." \
    "Sao lưu trước (make backup), rồi chạy lại với CONFIRM=yes." >&2
  exit 1
fi

py=(uv run --quiet --no-project --with pyyaml==6.0.3 python)
# Ba dòng: lược đồ, thư mục migration, thư mục Hasura. Khi cài, app.yaml đã qua schema ở trên; gỡ và xem trạng thái
# dựa vào `make check-fast`.
{ read -r id; read -r schema; read -r migrations; read -r hasura_dir; } < <("${py[@]}" -c '
import sys, yaml
app = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
print(app["id"]); print(app["database"]["schema"]); print(app["database"]["migrations"]); print(app.get("hasura", ""))
' "$manifest")
# contracts/app.schema.json yêu cầu id trùng tên thư mục nhưng schema không tự kiểm được; bảng theo dõi
# migration đặt theo tên thư mục, nên lệch nhau là hai bản cài của cùng một gói có hai lịch sử migration.
if [[ "$id" != "$app" ]]; then
  echo "$manifest: id '$id' phải trùng tên thư mục '$app'." >&2
  exit 1
fi
# Bảng theo dõi nằm ngoài lược đồ của gói (ADR 0005). Tên gói dùng gạch nối, tên bảng không.
table="public.${app//-/_}_schema_migrations"
declarations=()
if [[ -n "$hasura_dir" ]]; then declarations=("apps/$app/$hasura_dir"/*.yaml); fi

# Dùng lại dịch vụ `migrate` của compose (cùng image, cùng DATABASE_URL), chỉ đổi thư mục và
# bảng theo dõi. Mount vào đường dẫn khác vì /migrations đã bị chiếm bởi migration của lõi.
dbmate() {
  docker compose run --rm --no-deps -T \
    -v "$PWD/apps/$app/$migrations:/app-migrations:ro" \
    -e DBMATE_MIGRATIONS_DIR=/app-migrations -e "DBMATE_MIGRATIONS_TABLE=$table" \
    migrate --wait --no-dump-schema --migration-lock "$@"
}

metadata() { "${py[@]}" scripts/hasura-metadata.py "$1" "${declarations[@]}"; }

deploy() { "${py[@]}" scripts/app-deploy.py "$1" "apps/$app"; }

applied() { dbmate status 2>/dev/null | awk '/^Applied:/ {print $2}'; }

case "$action" in
  status)
    dbmate status
    ;;
  migrate)
    dbmate up --strict
    ;;
  install)
    dbmate up --strict
    if ((${#declarations[@]})); then metadata apply; fi
    deploy install
    scripts/welcome-apps.sh
    echo "Gói $app đã cài (lược đồ $schema). Kiểm: make app-smoke APP=$app"
    ;;
  uninstall)
    deploy remove
    if ((${#declarations[@]})); then metadata untrack; fi
    # dbmate rollback lùi một migration mỗi lần (ADR 0005), nên lặp tới khi gói không còn gì.
    while [[ "$(applied)" != "0" ]]; do dbmate rollback; done
    # Sau khi gỡ xong: bước này lỗi thì gói đã gỡ trọn, chỉ danh sách của trang chào còn cũ tới lần seed sau.
    scripts/welcome-apps.sh
    echo "Gói $app đã gỡ. Kiểm lõi còn chạy: make smoke"
    ;;
esac
