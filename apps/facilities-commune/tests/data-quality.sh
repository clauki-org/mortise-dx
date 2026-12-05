#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Số trỏ về bản ghi nguồn (ADR 0072), gọi từ tests/smoke.sh: với mỗi thẻ của dashboards/overview.yaml có source, con
# số của view bằng số cơ sở khớp where của điều kiện cùng tên trong catalog/facilities.yaml, đọc qua cổng bằng vai trò
# manager như trang. Cặp thẻ, điều kiện đọc thẳng từ hai tệp đó, nên thêm một chỉ số là thêm một lần so mà không sửa bài
# này. Một cơ sở thử thiếu mọi thứ (không địa chỉ, tọa độ, tòa nhà, phân công) được thêm ở xã Thanh Đông để mọi số khác
# 0; xã Thanh Tây không thấy cơ sở đó trong số hay danh sách của mình. Một cơ sở thử thứ hai cũng thiếu mọi thứ nhưng
# đã thanh lý (ADR 0118): view và danh sách đều bỏ nó. Cơ sở thử bị xóa bằng psql khi thoát (API không xóa cơ sở), kể
# cả khi bài dừng giữa chừng.
#
# SC2016: biến GraphQL ($w, $code) nằm trong nháy đơn để shell không mở rộng; giá trị đi qua trường variables.
# shellcheck disable=SC2016
set -euo pipefail
cd "$(dirname "$0")/../../.."
set -a
# shellcheck source=/dev/null
source .env
set +a

base="${MORTISE_PUBLIC_URL:-http://localhost:9080}"
admin=tenant_admin
fail=0

check() {
  if [[ "$2" == "$3" ]]; then echo "PASS  $1"; else echo "FAIL  $1 (muốn: $3, nhận: $2)"; fail=1; fi
}
token() {
  curl -fsS "$base/auth/realms/mortise/protocol/openid-connect/token" \
    -d grant_type=password -d client_id=mortise-test \
    -d "username=$1" -d "password=$DEMO_USER_PASSWORD" ${2:+-d "totp=$2"} | jq -r .access_token
}
gql() {
  jq -cn --arg q "$2" --argjson v "${3:-{\}}" '{query: $q, variables: $v}' |
    curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $1" -H "X-Hasura-Role: ${4:-user}" \
      -H 'Content-Type: application/json' -d @-
}
otp() { uv run --quiet --no-project python scripts/otp.py next "$1"; }

admin_a=$(token admin.a)
manager_a=$(token manager.a "$(otp manager.a)")
manager_b=$(token manager.b "$(otp manager.b)")
code="smoke-dq-$(date +%s)-$RANDOM"

cleanup() {
  docker compose exec -T postgres psql -qXAt -v ON_ERROR_STOP=1 --username hasura --dbname mortise -c \
    "DELETE FROM app_facilities_commune.facilities WHERE code LIKE 'smoke-dq-%'" >/dev/null ||
    echo "Chưa xóa được cơ sở thử smoke-dq-* của xã Thanh Đông; xóa tay." >&2
}
# Dọn cả cơ sở thử do lần chạy trước bỏ dở, để nó không nằm lại trong các số của xã Thanh Đông trên trang demo.
cleanup
trap cleanup EXIT

created=$(gql "$admin_a" 'mutation($code: String!) { row: insert_app_facilities_commune_facilities_one(
  object: {code: $code, name: "Cơ sở kiểm thử chất lượng dữ liệu"}) { id } }' "{\"code\":\"$code\"}" "$admin" |
  jq -r '.data.row.id // empty')
check "Quản trị xã Thanh Đông thêm được cơ sở thử thiếu dữ liệu" "$([[ -n "$created" ]] && echo yes)" yes
disposed=$(gql "$admin_a" 'mutation($code: String!) { row: insert_app_facilities_commune_facilities_one(
  object: {code: $code, name: "Cơ sở kiểm thử đã thanh lý", status: "disposed"}) { id } }' \
  "{\"code\":\"$code-disposed\"}" "$admin" | jq -r '.data.row.id // empty')
check "Quản trị xã Thanh Đông thêm được cơ sở thử đã thanh lý" "$([[ -n "$disposed" ]] && echo yes)" yes

# Mỗi dòng một thẻ có source: view, cột, vai trò của khối, bảng của danh mục, where của điều kiện (JSON).
pairs=$(uv run --quiet --no-project --with pyyaml==6.0.3 python - <<'PY'
import json, yaml

app = "apps/facilities-commune/"
board = yaml.safe_load(open(app + "dashboards/overview.yaml", encoding="utf-8"))
catalog = yaml.safe_load(open(app + "catalog/facilities.yaml", encoding="utf-8"))
for panel in board["panels"]:
    for card in panel.get("cards", []):
        if "source" not in card:
            continue
        preset = catalog["presets"][card["source"]["preset"]]
        print(json.dumps({"view": panel["graphql"]["field"], "column": card["column"],
                          "role": panel.get("role", "user"), "source": catalog["source"], "where": preset["where"]}))
PY
)
check "Bảng điều hành có thẻ trỏ về bản ghi nguồn" "$([[ -n "$pairs" ]] && echo yes)" yes

# number TOKEN THẺ: con số của view; rows TOKEN THẺ: mã của các dòng khớp where, mỗi mã một dòng.
number() {
  gql "$1" "{ rows: $(jq -r .view <<<"$2") { $(jq -r .column <<<"$2") } }" '{}' "$(jq -r .role <<<"$2")" |
    jq -r --arg c "$(jq -r .column <<<"$2")" '.data.rows[0][$c] // "không có dòng"'
}
rows() {
  gql "$1" "query(\$w: $(jq -r .source <<<"$2")_bool_exp!) { rows: $(jq -r .source <<<"$2")(where: \$w) { code } }" \
    "$(jq -c '{w: .where}' <<<"$2")" "$(jq -r .role <<<"$2")" | jq -r '.data.rows[].code'
}

while read -r card; do
  name=$(jq -r .column <<<"$card")
  listed_a=$(rows "$manager_a" "$card")
  count_a=$(grep -c . <<<"$listed_a" || true)
  check "Xã Thanh Đông, $name: số trên thẻ bằng số dòng của danh sách" "$(number "$manager_a" "$card")" "$count_a"
  check "Xã Thanh Đông, $name: cơ sở thử có trong danh sách" "$(grep -cx -- "$code" <<<"$listed_a" || true)" 1
  check "Xã Thanh Đông, $name: cơ sở đã thanh lý không có trong danh sách" \
    "$(grep -cx -- "$code-disposed" <<<"$listed_a" || true)" 0
  listed_b=$(rows "$manager_b" "$card")
  check "Xã Thanh Tây, $name: số trên thẻ bằng số dòng của danh sách" "$(number "$manager_b" "$card")" \
    "$(grep -c . <<<"$listed_b" || true)"
  check "Xã Thanh Tây, $name: không thấy cơ sở thử của xã Thanh Đông" "$(grep -cx -- "$code" <<<"$listed_b" || true)" 0
done <<<"$pairs"

exit $fail
