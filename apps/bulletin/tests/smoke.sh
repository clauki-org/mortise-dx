#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm tra gói bảng tin qua cổng APISIX sau khi `make app-install APP=bulletin`: tenant do token quyết định, user không
# đăng được tin, CSDL từ chối xác nhận hai lần, xác nhận tin không phải đọc, xác nhận không đánh dấu và hết hạn trước
# ngày diễn ra; không ai xác nhận hộ người khác; "Tin cần đọc" của mỗi người theo sub của token; số của bảng điều hành;
# menu theo tenant. Chạy bằng tài khoản xã Thanh Đông, đối chứng bằng xã Thanh Tây; cả hai bản cài đều có hai xã này.
# Tệp này chỉ CI và người phát triển chạy, bộ cài gói không đọc tests/ (ADR 0022). Tự dọn dữ liệu đã tạo. Cần lõi đang
# chạy và đã `make seed`.
#
# SC2016: biến GraphQL ($id) phải nằm trong nháy đơn để shell không mở rộng; giá trị đi qua trường variables.
# shellcheck disable=SC2016
set -euo pipefail
cd "$(dirname "$0")/../../.."
# .env do `make env` sinh ra và không có trong repo, nên shellcheck không đọc theo.
set -a
# shellcheck source=/dev/null
source .env
set +a

base="${MORTISE_PUBLIC_URL:-http://localhost:9080}"
fail=0

check() {
  if [[ "$2" == "$3" ]]; then echo "PASS  $1"; else echo "FAIL  $1 (muốn: $3, nhận: $2)"; fail=1; fi
}
token() {
  curl -fsS "$base/auth/realms/mortise/protocol/openid-connect/token" \
    -d grant_type=password -d client_id=mortise-test \
    -d "username=$1" -d "password=$DEMO_USER_PASSWORD" ${2:+-d "totp=$2"} | jq -r .access_token
}
otp_token() { token "$1" "$(uv run --quiet --no-project python scripts/otp.py next "$1")"; }
gql() {
  jq -cn --arg q "$2" --argjson v "${3:-{\}}" '{query: $q, variables: $v}' |
    curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $1" -H "X-Hasura-Role: ${4:-user}" \
      -H 'Content-Type: application/json' -d @-
}
errors() { jq 'has("errors")' <<<"$1"; }
pick() { jq -r ".data.$1"; }

user_a=$(token user.a)
# admin.a cũng có vai trò user (vai trò mặc định của realm): người thứ hai của xã Thanh Đông đọc "Tin cần đọc".
admin_a=$(token admin.a)
manager_a=$(otp_token manager.a)
user_b=$(token user.b)
tag="smoke-$(date +%s)-$RANDOM"

post='mutation($title: String!, $ack: Boolean!, $event: date, $expires: date) {
  insert_app_bulletin_posts_one(object: {title: $title, body: "Nội dung kiểm thử", category: "announcement",
    must_ack: $ack, event_on: $event, expires_on: $expires}) { id tenant_id author_name } }'
out=$(gql "$manager_a" "$post" "{\"title\":\"$tag phải đọc\",\"ack\":true,\"event\":\"2026-12-07\"}" manager)
must=$(jq -r '.data.insert_app_bulletin_posts_one.id' <<<"$out")
check "Lãnh đạo đăng tin phải đọc; tenant và tên người đăng lấy từ token" \
  "$(jq -r '.data.insert_app_bulletin_posts_one | "\(.tenant_id) \(.author_name)"' <<<"$out")" "xa-a manager.a"
plain=$(gql "$manager_a" "$post" "{\"title\":\"$tag thường\",\"ack\":false}" manager |
  pick insert_app_bulletin_posts_one.id)
check "Cán bộ không đăng được tin" \
  "$(errors "$(gql "$user_a" "$post" "{\"title\":\"$tag cán bộ\",\"ack\":false}")")" true
check "Hết hạn trước ngày diễn ra bị CSDL từ chối" "$(errors "$(gql "$manager_a" "$post" \
  "{\"title\":\"$tag hạn\",\"ack\":false,\"event\":\"2026-12-07\",\"expires\":\"2026-12-06\"}" manager)")" true
check "Xã Thanh Tây không thấy tin của xã Thanh Đông" "$(gql "$user_b" 'query($id: uuid!) { app_bulletin_posts_by_pk(id: $id) { id } }' \
  "{\"id\":\"$must\"}" | pick app_bulletin_posts_by_pk)" null

pending='query($id: uuid!) { app_bulletin_pending_posts(where: {id: {_eq: $id}}) { id } }'
count_pending() { gql "$1" "$pending" "{\"id\":\"$must\"}" | jq '.data.app_bulletin_pending_posts | length'; }
check "Tin phải đọc nằm trong Tin cần đọc của cán bộ xã Thanh Đông, không của xã Thanh Tây" \
  "$(count_pending "$user_a") $(count_pending "$user_b")" "1 0"
summary='{ app_bulletin_bulletin_summary { ack_count } }'
before=$(gql "$user_a" "$summary" | pick 'app_bulletin_bulletin_summary[0].ack_count')

ack='mutation($post: uuid!, $ok: Boolean!) { insert_app_bulletin_acknowledgements_one(object: {post_id: $post,
  confirmed: $ok}) { user_name } }'
check "Cán bộ xác nhận đã đọc; tên lấy từ token" \
  "$(gql "$user_a" "$ack" "{\"post\":\"$must\",\"ok\":true}" | pick insert_app_bulletin_acknowledgements_one.user_name)" \
  user.a
check "Xác nhận lần hai bị CSDL từ chối" \
  "$(errors "$(gql "$user_a" "$ack" "{\"post\":\"$must\",\"ok\":true}")")" true
check "Tin rời Tin cần đọc của người đã xác nhận, người khác cùng xã vẫn thấy" \
  "$(count_pending "$user_a") $(count_pending "$admin_a")" "0 1"
check "Bảng điều hành: lượt xác nhận tăng một" \
  "$(($(gql "$user_a" "$summary" | pick 'app_bulletin_bulletin_summary[0].ack_count') - before))" 1
check "Xác nhận không đánh dấu bị CSDL từ chối" \
  "$(errors "$(gql "$admin_a" "$ack" "{\"post\":\"$must\",\"ok\":false}")")" true
check "Không xác nhận được tin không phải đọc" \
  "$(errors "$(gql "$admin_a" "$ack" "{\"post\":\"$plain\",\"ok\":true}")")" true
check "Xã Thanh Tây không xác nhận được tin của xã Thanh Đông" \
  "$(errors "$(gql "$user_b" "$ack" "{\"post\":\"$must\",\"ok\":true}")")" true
check "Không xác nhận hộ: cột người xác nhận không ghi được" "$(errors "$(gql "$admin_a" 'mutation($post: uuid!) {
  insert_app_bulletin_acknowledgements_one(object: {post_id: $post, confirmed: true, user_id: "khac",
    user_name: "Người khác"}) { id } }' "{\"post\":\"$must\"}")")" true
check "Cán bộ không sửa được lượt xác nhận" "$(errors "$(gql "$user_a" 'mutation($post: uuid!) {
  delete_app_bulletin_acknowledgements(where: {post_id: {_eq: $post}}) { affected_rows } }' \
  "{\"post\":\"$must\"}")")" true
check "Bỏ dấu phải đọc của tin đã có người xác nhận bị CSDL từ chối" "$(errors "$(gql "$manager_a" 'mutation($id: uuid!) {
  update_app_bulletin_posts_by_pk(pk_columns: {id: $id}, _set: {must_ack: false}) { id } }' \
  "{\"id\":\"$must\"}" manager)")" true

menu='{ platform_menu_items(where: {app: {_eq: "bulletin"}}) { tenant_id } }'
check "Menu của gói: bốn mục, chỉ của tenant mình" \
  "$(gql "$user_a" "$menu" | jq -c '[.data.platform_menu_items[].tenant_id] | [unique, length]')" '[["xa-a"],4]'

# Xóa tin kéo theo lượt xác nhận (ON DELETE CASCADE).
gql "$manager_a" 'mutation($t: String!) { delete_app_bulletin_posts(where: {title: {_like: $t}}) { affected_rows } }' \
  "{\"t\":\"$tag%\"}" manager >/dev/null
check "Dọn dữ liệu kiểm thử" "$(gql "$manager_a" 'query($t: String!) { app_bulletin_posts(where: {title: {_like: $t}})
  { id } }' "{\"t\":\"$tag%\"}" manager | jq -c '.data.app_bulletin_posts')" "[]"
exit $fail
