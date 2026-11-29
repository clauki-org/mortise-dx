#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Sinh danh sách ứng dụng công khai của trang chào (ADR 0077): platform/web/welcome/apps.json
# (contracts/welcome-apps.schema.json), compose gắn thư mục này vào web, nginx phục vụ ở /welcome/apps.json không cần
# token. Khách không có token nên không đọc được Hasura; tệp tĩnh giữ mọi API dưới /v1 đòi token như cũ.
#   welcome-apps.sh          đọc gói từ CSDL đang chạy rồi ghi tệp; gọi từ make seed, app-install, app-uninstall
#   welcome-apps.sh ensure   chỉ tạo tệp rỗng khi chưa có; gọi từ make up, trước khi compose gắn thư mục
# Chỉ tên, mô tả và ý nghĩa biểu tượng lấy từ app.yaml của gói, không có tenant, không có dữ liệu của gói.
set -euo pipefail
cd "$(dirname "$0")/.."

dir=platform/web/welcome
target="$dir/apps.json"
mkdir -p "$dir"

if [[ "${1:-}" == ensure ]]; then
  # Thiếu tệp thì nginx trả 404 và smoke báo lỗi; ghi đè thì make up xóa danh sách mà seed đã sinh.
  [[ -f "$target" ]] || printf '{"apps":[]}\n' >"$target"
  exit 0
fi

# Gói hiện cho khách: đã cài và còn bật ở ít nhất một org (tenant gốc). Một bản cài có thể có nhiều org với lựa
# chọn bật, tắt khác nhau (platform.app_states); gói mọi org đã tắt thì không còn ai dùng, nên không quảng cáo nó.
# Chưa có org nào thì mọi gói đã cài đều hiện.
sql="SELECT json_build_object('apps', coalesce(json_agg(json_strip_nulls(
    json_build_object('name', a.name, 'description', a.description, 'icon', a.icon)) ORDER BY a.name), '[]'))
  FROM platform.apps a
  WHERE NOT EXISTS (SELECT FROM core.tenants WHERE parent_id IS NULL)
     OR EXISTS (SELECT FROM core.tenants t WHERE t.parent_id IS NULL AND platform.app_enabled(t.id, a.app))"
if ! json=$(docker compose exec -T postgres psql -qAtX -v ON_ERROR_STOP=1 -U postgres -d mortise -c "$sql"); then
  echo "Không đọc được danh sách gói từ CSDL; trang chào giữ danh sách cũ. Kiểm lõi đang chạy (make ps)" \
    "rồi chạy lại make seed." >&2
  exit 1
fi
# Ghi tệp tạm rồi đổi tên: nginx đọc thư mục gắn vào, không bao giờ thấy tệp ghi dở.
tmp=$(mktemp "$dir/.apps.XXXXXX")
jq . <<<"$json" >"$tmp"
chmod 644 "$tmp"
mv "$tmp" "$target"
echo "trang chào: $(jq '.apps | length' "$target") ứng dụng trong $target"
