#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm tra gói giao việc qua cổng APISIX sau khi `make app-install APP=tasks`: tenant do token quyết định, chỉ lãnh đạo
# thêm việc, cán bộ chuyển thẻ thì thành người nhận (tên lấy từ token), người khác sửa việc đã có người nhận thì khớp
# 0 dòng, cán bộ đặt "Xong" bị Hasura từ chối, CSDL từ chối "Đang làm" không người nhận, chỉ lãnh đạo đặt "Xong", số
# của bảng điều hành bằng số dòng khớp điều kiện cùng tên của danh mục (ADR 0072), "Việc tôi đã nhận" chỉ có việc của
# người xem, menu theo tenant. "Người khác" cùng xã là admin.a đọc, ghi bằng vai trò user: xã Thanh Đông không có tài
# khoản user thứ hai, và admin.a không phải nhập OTP.
#
# Chạy bằng tài khoản xã Thanh Đông, đối chứng bằng xã Thanh Tây; hai xã có trên mọi bản cài vì `make seed` của lõi tạo
# chúng. Tệp này chỉ CI và người phát triển chạy, bộ cài gói không đọc tests/ (ADR 0022). Tự dọn dữ liệu đã tạo. Cần lõi
# đang chạy và đã `make seed`.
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
# sub trong token: phần giữa của JWT là base64url không đệm, base64 -d cần đệm đủ bội số của 4.
sub_of() {
  local part
  part=$(cut -d. -f2 <<<"$1" | tr '_-' '/+')
  while ((${#part} % 4)); do part+="="; done
  base64 -d <<<"$part" | jq -r .sub
}

user_t=$(token user.a)
other_t=$(token admin.a)
manager_t=$(otp_token manager.a)
user_b=$(token user.b)
prefix="smoke-$(date +%s)-$RANDOM"
yesterday=$(date -u -d yesterday +%F)

add='mutation($t: String!, $due: date) { insert_app_tasks_tasks_one(object: {title: $t, priority: "normal",
  due_on: $due}) { id tenant_id status created_by updated_at } }'
set_status='mutation($id: uuid!, $s: String!) { update_app_tasks_tasks(where: {id: {_eq: $id}}, _set: {status: $s}) {
  affected_rows returning { status assignee_id assignee_name } } }'
row='query($id: uuid!) { app_tasks_tasks_by_pk(id: $id) { status assignee_id } }'

# Thêm việc: chỉ lãnh đạo; người giao và tenant lấy từ token.
out=$(gql "$manager_t" "$add" "{\"t\":\"$prefix một\",\"due\":\"$yesterday\"}" manager)
task=$(pick insert_app_tasks_tasks_one.id <<<"$out")
check "Lãnh đạo thêm việc: tenant, trạng thái mặc định, người giao từ token" \
  "$(jq -r '.data.insert_app_tasks_tasks_one | "\(.tenant_id) \(.status) \(.created_by)"' <<<"$out")" \
  "xa-a todo $(sub_of "$manager_t")"
check "Cán bộ không thêm được việc" \
  "$(errors "$(gql "$user_t" "$add" "{\"t\":\"$prefix cán bộ\",\"due\":null}")")" true
check "Xã Thanh Tây không thấy việc của xã Thanh Đông" \
  "$(gql "$user_b" "$row" "{\"id\":\"$task\"}" | pick app_tasks_tasks_by_pk)" null
check "Xã Thanh Tây chuyển thẻ của xã Thanh Đông: 0 dòng" \
  "$(gql "$user_b" "$set_status" "{\"id\":\"$task\",\"s\":\"doing\"}" | pick update_app_tasks_tasks.affected_rows)" 0

# Chuyển thẻ là nhận việc: Hasura đặt người nhận và tên từ token (set của quyền update).
out=$(gql "$user_t" "$set_status" "{\"id\":\"$task\",\"s\":\"doing\"}")
check "Cán bộ chuyển sang Đang làm thì thành người nhận, tên lấy từ token" \
  "$(jq -r '.data.update_app_tasks_tasks | "\(.affected_rows) \(.returning[0].assignee_id) \(.returning[0].assignee_name)"' \
    <<<"$out")" "1 $(sub_of "$user_t") user.a"
check "Người khác cùng xã chuyển việc đã có người nhận: 0 dòng" \
  "$(gql "$other_t" "$set_status" "{\"id\":\"$task\",\"s\":\"todo\"}" | pick update_app_tasks_tasks.affected_rows)" 0
check "Người khác cùng xã gọi thẳng API cũng không đổi được người nhận" \
  "$(gql "$user_t" "$row" "{\"id\":\"$task\"}" | jq -r '.data.app_tasks_tasks_by_pk | "\(.status) \(.assignee_id)"')" \
  "doing $(sub_of "$user_t")"
check "Cán bộ đặt Xong bị từ chối" \
  "$(errors "$(gql "$user_t" "$set_status" "{\"id\":\"$task\",\"s\":\"done\"}")")" true
check "Cán bộ không sửa được tiêu đề" "$(errors "$(gql "$user_t" 'mutation($id: uuid!) {
  update_app_tasks_tasks(where: {id: {_eq: $id}}, _set: {title: "khác"}) { affected_rows } }' \
  "{\"id\":\"$task\"}")")" true
mine='query($id: uuid!) { app_tasks_my_tasks(where: {id: {_eq: $id}}) { id } }'
check "Việc tôi đã nhận: người nhận thấy, người khác cùng xã không" \
  "$(gql "$user_t" "$mine" "{\"id\":\"$task\"}" | jq -c '.data.app_tasks_my_tasks | length') $(gql "$other_t" \
    "$mine" "{\"id\":\"$task\"}" | jq -c '.data.app_tasks_my_tasks | length')" "1 0"
check "Cán bộ báo xong: Chờ xác nhận" \
  "$(gql "$user_t" "$set_status" "{\"id\":\"$task\",\"s\":\"review\"}" | pick update_app_tasks_tasks.affected_rows)" 1
check "Lãnh đạo xác nhận Xong" \
  "$(gql "$manager_t" "$set_status" "{\"id\":\"$task\",\"s\":\"done\"}" manager |
    pick update_app_tasks_tasks.affected_rows)" 1
check "Việc đã xong: cán bộ không chuyển lại được (0 dòng)" \
  "$(gql "$user_t" "$set_status" "{\"id\":\"$task\",\"s\":\"doing\"}" | pick update_app_tasks_tasks.affected_rows)" 0

# CSDL chặn: lãnh đạo (quyền sửa không đặt người nhận) đưa việc chưa ai nhận sang Đang làm.
second=$(gql "$manager_t" "$add" "{\"t\":\"$prefix hai\",\"due\":\"$yesterday\"}" manager |
  pick insert_app_tasks_tasks_one.id)
check "CSDL từ chối Đang làm khi chưa có người nhận" \
  "$(gql "$manager_t" "$set_status" "{\"id\":\"$second\",\"s\":\"doing\"}" manager |
    jq -r '.errors[0].message // "không lỗi"' | grep -c tasks_assignee_when_started || true)" 1

# Số của bảng điều hành bằng số dòng khớp where của điều kiện cùng tên ở catalog/tasks.yaml, đọc bằng cùng vai trò
# user như khối; việc thứ hai (quá hạn, chưa ai nhận) có mặt trong cả hai số.
pairs=$(uv run --quiet --no-project --with pyyaml==6.0.3 python -c '
import json, sys, yaml
dashboard = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
presets = yaml.safe_load(open(sys.argv[2], encoding="utf-8"))["presets"]
for panel in dashboard["panels"]:
    for card in panel.get("cards", []):
        if "source" in card:
            print(json.dumps({"column": card["column"], "where": presets[card["source"]["preset"]]["where"]}))
' apps/tasks/dashboards/overview.yaml apps/tasks/catalog/tasks.yaml)
summary=$(gql "$user_t" '{ app_tasks_task_summary { unassigned_count review_count overdue_count } }' |
  jq -c '.data.app_tasks_task_summary[0]')
while IFS= read -r pair; do
  column=$(jq -r .column <<<"$pair")
  rows=$(gql "$user_t" 'query($w: app_tasks_tasks_bool_exp!) { app_tasks_tasks(where: $w) { id } }' \
    "$(jq -c '{w: .where}' <<<"$pair")" | jq '.data.app_tasks_tasks | length')
  check "Thẻ $column bằng số dòng của điều kiện cùng tên" "$(jq -r ".$column" <<<"$summary")" "$rows"
done <<<"$pairs"
check "Việc quá hạn có trong view overdue_tasks, xã Thanh Tây không thấy" \
  "$(gql "$user_t" 'query($id: uuid!) { app_tasks_overdue_tasks(where: {id: {_eq: $id}}) { id } }' \
    "{\"id\":\"$second\"}" | jq -c '.data.app_tasks_overdue_tasks | length') $(gql "$user_b" \
    'query($id: uuid!) { app_tasks_overdue_tasks(where: {id: {_eq: $id}}) { id } }' "{\"id\":\"$second\"}" |
    jq -c '.data.app_tasks_overdue_tasks')" "1 []"

menu='{ platform_menu_items(where: {app: {_eq: "tasks"}}, order_by: {position: asc}) { tenant_id } }'
check "Menu của gói chỉ của tenant mình" \
  "$(gql "$user_t" "$menu" | jq -c '[.data.platform_menu_items[].tenant_id] | unique')" '["xa-a"]'

gql "$other_t" 'mutation($p: String!) { delete_app_tasks_tasks(where: {title: {_like: $p}}) { affected_rows } }' \
  "{\"p\":\"$prefix%\"}" tenant_admin >/dev/null
check "Dọn dữ liệu kiểm thử" "$(gql "$other_t" 'query($p: String!) { app_tasks_tasks(where: {title: {_like: $p}}) {
  id } }' "{\"p\":\"$prefix%\"}" tenant_admin | jq -c '.data.app_tasks_tasks')" "[]"
exit $fail
