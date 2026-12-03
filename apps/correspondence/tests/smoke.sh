#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm tra gói công văn qua cổng APISIX sau khi `make app-install APP=correspondence`:
# - Văn bản đến: tenant và người vào sổ do token quyết định, số đến trùng trong năm bị CSDL từ chối, người khác cùng xã
#   không sửa được dòng của văn thư, xã Thanh Tây không thấy, không sửa được; tệp đính kèm chỉ người cùng xã thấy.
# - Quy trình incoming-handling: người trình không đặt sẵn vai trò xử lý, không tự bút phê; lãnh đạo bút phê giao cán bộ
#   với hạn, việc xử lý hiện ở bảng việc của cán bộ kèm hạn đó, xã Thanh Tây không thấy; hoàn thành thì hồ sơ niêm phong.
# - Văn bản đi: người lập không tự đặt "Đã phát hành"; lãnh đạo không phát hành bản nháp của chính mình
#   (0 dòng); lãnh đạo phát hành bản nháp của cán bộ thì thành người ký và có số, ký hiệu ghép theo cấu hình của xã;
#   số trùng trong năm bị từ chối; văn bản đã phát hành không sửa được.
# - Menu của gói chỉ của tenant mình.
#
# Chạy bằng tài khoản xã Thanh Đông, đối chứng bằng xã Thanh Tây; hai xã có trên mọi bản cài vì `make seed` của lõi tạo
# chúng. Tự tạo loại văn bản thử (chữ viết tắt SMK) và, nếu xã chưa có, dòng chữ viết tắt của đơn vị; tự dọn bằng
# admin.a. Tệp này chỉ CI và người phát triển chạy, bộ cài gói không đọc tests/ (ADR 0022). Cần lõi đang chạy, đã `make
# seed` và đã cài gói.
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
sub_of() {
  local part
  part=$(cut -d. -f2 <<<"$1" | tr '_-' '/+')
  while ((${#part} % 4)); do part+="="; done
  base64 -d <<<"$part" | jq -r .sub
}
# api TOKEN METHOD ĐƯỜNG [THÂN_JSON]: in thân phản hồi rồi mã HTTP ở dòng cuối.
api() {
  curl -sS -X "$2" "$base/v1/workflow$3" -H "Authorization: Bearer $1" -H 'Content-Type: application/json' \
    ${4:+-d "$4"} -w '\n%{http_code}'
}
# task_field TOKEN INSTANCE FIELD: trường của việc đang chờ của hồ sơ mà TOKEN thấy; rỗng nếu không thấy.
task_field() {
  api "$1" GET /tasks | sed '$d' |
    jq -r --arg i "$2" --arg f "$3" '[.[] | select(.processInstanceId == $i) | .[$f] // ""] | join(",")'
}
# complete TOKEN INSTANCE VARIABLES_JSON [VIEWER]: TOKEN hoàn thành việc đang chờ của hồ sơ, mã việc đọc theo cách VIEWER
# thấy (mặc định chính TOKEN); in mã HTTP.
complete() {
  api "$1" POST "/tasks/$(task_field "${4:-$1}" "$2" id)/complete" "{\"variables\": $3}" | tail -1
}

user_t=$(token user.a)
other_t=$(token admin.a)
manager_t=$(otp_token manager.a)
user_b=$(token user.b)
stamp="$(date +%s)$RANDOM"
type_code="smoke-$stamp"
# Số đến và số văn bản đi lớn, khó trùng với dữ liệu demo; năm lấy theo ngày của máy chạy kiểm.
number=$((900000 + RANDOM % 90000))
today=$(date -u +%F)
tomorrow=$(date -u -d tomorrow +%F)

# Cấu hình thử: loại văn bản có chữ viết tắt SMK, và chữ viết tắt của xã nếu chưa có.
gql "$other_t" 'mutation($c: String!) { insert_app_correspondence_doc_types_one(object: {code: $c,
  label: "Loại thử", abbreviation: "SMK"}) { code } }' "{\"c\":\"$type_code\"}" tenant_admin >/dev/null
org_code=$(gql "$other_t" '{ app_correspondence_settings { org_code } }' '{}' tenant_admin |
  jq -r '.data.app_correspondence_settings[0].org_code // ""')
own_settings=no
if [[ -z "$org_code" ]]; then
  org_code=SMOKE
  own_settings=yes
  gql "$other_t" 'mutation { insert_app_correspondence_settings_one(object: {org_code: "SMOKE"}) { org_code } }' \
    '{}' tenant_admin >/dev/null
fi

# Văn bản đến.
add_in='mutation($n: Int!, $d: date!, $t: String!) { insert_app_correspondence_incoming_one(object: {arrival_no: $n,
  received_on: $d, sender: "Nơi gửi thử", type_code: $t, summary: "Văn bản đến thử"}) { id tenant_id created_by } }'
vars_in="{\"n\":$number,\"d\":\"$today\",\"t\":\"$type_code\"}"
out=$(gql "$user_t" "$add_in" "$vars_in")
incoming=$(pick insert_app_correspondence_incoming_one.id <<<"$out")
check "Văn thư vào sổ: tenant và người vào sổ từ token" \
  "$(jq -r '.data.insert_app_correspondence_incoming_one | "\(.tenant_id) \(.created_by)"' <<<"$out")" \
  "xa-a $(sub_of "$user_t")"
check "Số đến trùng trong năm bị từ chối" "$(errors "$(gql "$user_t" "$add_in" "$vars_in")")" true
row_in='query($id: uuid!) { app_correspondence_incoming_by_pk(id: $id) { id } }'
check "Xã Thanh Tây không thấy văn bản đến của xã Thanh Đông" \
  "$(gql "$user_b" "$row_in" "{\"id\":\"$incoming\"}" | pick app_correspondence_incoming_by_pk)" null
edit_in='mutation($id: uuid!) { update_app_correspondence_incoming(where: {id: {_eq: $id}},
  _set: {summary: "Sửa"}) { affected_rows } }'
check "Xã Thanh Tây sửa văn bản đến: 0 dòng" \
  "$(gql "$user_b" "$edit_in" "{\"id\":\"$incoming\"}" | pick update_app_correspondence_incoming.affected_rows)" 0
check "Người khác cùng xã sửa dòng của văn thư: 0 dòng" \
  "$(gql "$other_t" "$edit_in" "{\"id\":\"$incoming\"}" | pick update_app_correspondence_incoming.affected_rows)" 0

# Tệp đính kèm: tải lên qua files-api rồi gắn vào văn bản đến.
file_id=$(printf '%%PDF-1.4\n%% cong van thu %s\n%%%%EOF\n' "$stamp" |
  curl -fsS -X POST -H "Authorization: Bearer $user_t" -H "Content-Type: application/pdf" --data-binary @- \
    "$base/v1/files?name=cong-van-$stamp.pdf" | jq -r .id)
link='mutation($i: uuid!, $f: uuid!) { insert_app_correspondence_incoming_files_one(object: {incoming_id: $i,
  file_id: $f, note: "Bản quét"}) { created_by } }'
check "Văn thư gắn bản quét vào văn bản đến" \
  "$(gql "$user_t" "$link" "{\"i\":\"$incoming\",\"f\":\"$file_id\"}" |
    pick insert_app_correspondence_incoming_files_one.created_by)" "$(sub_of "$user_t")"
files_of='query($i: uuid!) { app_correspondence_incoming_files(where: {incoming_id: {_eq: $i}}) { file_id } }'
check "Người cùng xã thấy tệp, xã Thanh Tây không" \
  "$(gql "$other_t" "$files_of" "{\"i\":\"$incoming\"}" | jq -c '.data.app_correspondence_incoming_files | length') \
$(gql "$user_b" "$files_of" "{\"i\":\"$incoming\"}" | jq -c '.data.app_correspondence_incoming_files')" "1 []"

# Quy trình: trình, bút phê, xử lý, niêm phong.
start() { api "$user_t" POST /processes/incoming-handling/instances "{\"variables\": $1}"; }
base_vars="\"title\":\"Văn bản đến thử $stamp\",\"incomingId\":\"$incoming\",\"arrivalNo\":$number"
check "Người trình không đặt sẵn vai trò xử lý" "$(start "{$base_vars,\"handlerRole\":\"manager\"}" | tail -1)" 400
instance=$(start "{$base_vars}" | sed '$d' | jq -r .id)
check "Bước đầu là bút phê, lãnh đạo thấy" "$(task_field "$manager_t" "$instance" step)" direct
check "Văn thư không tự bút phê" \
  "$(complete "$user_t" "$instance" '{"directive":"x","handlerRole":"user","dueOn":"2030-01-01","assigned":true}' \
    "$manager_t")" 403
check "Lãnh đạo bút phê giao cán bộ, hạn ngày mai" \
  "$(complete "$manager_t" "$instance" "{\"directive\":\"Giao cán bộ báo cáo\",\"handlerRole\":\"user\",
    \"dueOn\":\"$tomorrow\",\"assigned\":true}")" 204
check "Việc xử lý ở bảng việc của cán bộ, kèm hạn đã bút phê" \
  "$(task_field "$user_t" "$instance" step) $(task_field "$user_t" "$instance" due | cut -c1-10)" \
  "handle_staff $tomorrow"
check "Xã Thanh Tây không thấy việc xử lý" "$(task_field "$user_b" "$instance" id)" ""
check "Cán bộ hoàn thành xử lý" \
  "$(complete "$user_t" "$instance" '{"result":"Đã gửi báo cáo","handled":true}')" 204
check "Hồ sơ kết thúc và được niêm phong" \
  "$(api "$user_t" GET "/instances/$instance" | sed '$d' |
    jq -r '"\(.ended) \(.outcome) \(.seal.hash // "" | test("^[0-9a-f]{64}$"))"')" "true handled true"

# Văn bản đi, người lập không tự phát hành.
add_out='mutation($t: String!, $s: String!) { insert_app_correspondence_outgoing_one(object: {type_code: $t,
  summary: $s, recipients: "Nơi nhận thử"}) { id status } }'
draft=$(gql "$user_t" "$add_out" "{\"t\":\"$type_code\",\"s\":\"Văn bản đi thử $stamp\"}" |
  pick insert_app_correspondence_outgoing_one.id)
own=$(gql "$manager_t" "$add_out" "{\"t\":\"$type_code\",\"s\":\"Văn bản đi của lãnh đạo $stamp\"}" |
  pick insert_app_correspondence_outgoing_one.id)
issue='mutation($id: uuid!, $n: Int!, $d: date!) { update_app_correspondence_outgoing(where: {id: {_eq: $id}},
  _set: {status: "issued", number: $n, issued_on: $d}) { affected_rows returning { signer_id signer_name } } }'
check "Người lập không tự phát hành (cột trạng thái không ghi được)" \
  "$(errors "$(gql "$user_t" "$issue" "{\"id\":\"$draft\",\"n\":$number,\"d\":\"$today\"}")")" true
check "Lãnh đạo phát hành bản nháp của chính mình: 0 dòng" \
  "$(gql "$manager_t" "$issue" "{\"id\":\"$own\",\"n\":$number,\"d\":\"$today\"}" manager |
    pick update_app_correspondence_outgoing.affected_rows)" 0
check "Xã Thanh Tây không thấy bản nháp" \
  "$(gql "$user_b" 'query($id: uuid!) { app_correspondence_outgoing_by_pk(id: $id) { id } }' "{\"id\":\"$draft\"}" |
    pick app_correspondence_outgoing_by_pk)" null
out=$(gql "$manager_t" "$issue" "{\"id\":\"$draft\",\"n\":$number,\"d\":\"$today\"}" manager)
check "Lãnh đạo phát hành bản nháp của cán bộ, thành người ký" \
  "$(jq -r '.data.update_app_correspondence_outgoing | "\(.affected_rows) \(.returning[0].signer_id)"' <<<"$out")" \
  "1 $(sub_of "$manager_t")"
check "Số và ký hiệu ghép theo cấu hình của xã" \
  "$(gql "$user_t" 'query($id: uuid!) { app_correspondence_outgoing_by_pk(id: $id) { reference { reference } } }' \
    "{\"id\":\"$draft\"}" | pick app_correspondence_outgoing_by_pk.reference.reference)" "$number/SMK-$org_code"
second=$(gql "$user_t" "$add_out" "{\"t\":\"$type_code\",\"s\":\"Văn bản đi thứ hai $stamp\"}" |
  pick insert_app_correspondence_outgoing_one.id)
check "Số văn bản đi trùng trong năm bị từ chối" \
  "$(errors "$(gql "$manager_t" "$issue" "{\"id\":\"$second\",\"n\":$number,\"d\":\"$today\"}" manager)")" true
check "Văn bản đã phát hành không sửa được: 0 dòng" \
  "$(gql "$user_t" 'mutation($id: uuid!) { update_app_correspondence_outgoing(where: {id: {_eq: $id}},
    _set: {summary: "Sửa"}) { affected_rows } }' "{\"id\":\"$draft\"}" |
    pick update_app_correspondence_outgoing.affected_rows)" 0

menu='{ platform_menu_items(where: {app: {_eq: "correspondence"}}) { tenant_id } }'
check "Menu của gói chỉ của tenant mình" \
  "$(gql "$user_t" "$menu" | jq -c '[.data.platform_menu_items[].tenant_id] | unique')" '["xa-a"]'

# Dọn: văn bản (kéo theo dòng nối tệp), loại thử, chữ viết tắt nếu bài tự tạo. Tệp vẫn ở core.files.
gql "$other_t" 'mutation($t: String!) {
  delete_app_correspondence_outgoing(where: {type_code: {_eq: $t}}) { affected_rows }
  delete_app_correspondence_incoming(where: {type_code: {_eq: $t}}) { affected_rows }
  delete_app_correspondence_doc_types(where: {code: {_eq: $t}}) { affected_rows } }' \
  "{\"t\":\"$type_code\"}" tenant_admin >/dev/null
if [[ "$own_settings" == yes ]]; then
  gql "$other_t" 'mutation { delete_app_correspondence_settings(where: {}) { affected_rows } }' '{}' tenant_admin \
    >/dev/null
fi
check "Dọn dữ liệu kiểm thử" \
  "$(gql "$other_t" 'query($t: String!) { app_correspondence_doc_types(where: {code: {_eq: $t}}) { code } }' \
    "{\"t\":\"$type_code\"}" tenant_admin | jq -c '.data.app_correspondence_doc_types')" "[]"
exit $fail
