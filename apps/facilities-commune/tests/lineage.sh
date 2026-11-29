#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Nguồn dữ liệu của con số qua cổng (ADR 0081), gọi từ tests/smoke.sh: cán bộ xã Thanh Đông đọc
# platform_relation_lineage bằng token của mình và thấy đúng chuỗi của số "Diện tích được phép" trên bảng điều hành:
# area_summary đọc staffing_allowances, view đó đọc bảng staffing, cùng các bảng cơ sở, tòa, phòng. Mọi dòng thuộc
# tenant trong token, mọi quan hệ nằm trong lược đồ của gói đang bật hay của core, platform; gói có trong apps/ mà bản
# cài này chưa cài thì không có dòng nào. Chỉ đọc, không để lại gì.
set -euo pipefail
cd "$(dirname "$0")/../../.."
set -a
# shellcheck source=/dev/null
source .env
set +a

base="${MORTISE_PUBLIC_URL:-http://localhost:9080}"
prefix=app_facilities_commune
fail=0

check() {
  if [[ "$2" == "$3" ]]; then echo "PASS  $1"; else echo "FAIL  $1 (muốn: $3, nhận: $2)"; fail=1; fi
}
token() {
  curl -fsS "$base/auth/realms/mortise/protocol/openid-connect/token" \
    -d grant_type=password -d client_id=mortise-test \
    -d "username=$1" -d "password=$DEMO_USER_PASSWORD" | jq -r .access_token
}
gql() {
  jq -cn --arg q "$2" '{query: $q}' |
    curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $1" -H "X-Hasura-Role: user" \
      -H 'Content-Type: application/json' -d @-
}

user_a=$(token user.a)
lineage=$(gql "$user_a" '{ rows: platform_relation_lineage { tenant_id app source schema_name kind reads } }' |
  jq -c '.data.rows')
installed=$(gql "$user_a" '{ rows: platform_apps_by_tenant { app } }' | jq -c '[.data.rows[].app]')

# reads TÊN: các quan hệ mà quan hệ đó đọc trực tiếp, cách nhau bằng dấu cách.
reads() { jq -r --arg s "$1" '[.[] | select(.source == $s) | .reads[]] | unique | join(" ")' <<<"$lineage"; }
has() { [[ " $(reads "$1") " == *" $2 "* ]] && echo có || echo không; }

check "Có nguồn dữ liệu của gói cơ sở vật chất xã" \
  "$(jq --arg a facilities-commune '[.[] | select(.app == $a)] | length > 0' <<<"$lineage")" true
check "area_summary là view" "$(jq -r --arg s "${prefix}_area_summary" '.[] | select(.source == $s) | .kind' \
  <<<"$lineage" | sort -u)" view
for relation in staffing_allowances facilities buildings rooms; do
  check "area_summary đọc $relation" "$(has "${prefix}_area_summary" "${prefix}_$relation")" có
done
check "staffing_allowances đọc bảng staffing" "$(has "${prefix}_staffing_allowances" "${prefix}_staffing")" có
check "staffing là bảng gốc, không đọc gì" "$(reads "${prefix}_staffing")" ""

check "Mọi dòng thuộc xã Thanh Đông" "$(jq -r '[.[].tenant_id] | unique | join(" ")' <<<"$lineage")" xa-a

# Lược đồ được phép: của gói đang bật (đọc database.schema trong app.yaml) cộng core, platform.
schemas=$(for manifest in apps/*/app.yaml; do
  id=$(sed -n 's/^id: *//p' "$manifest")
  if jq -e --arg a "$id" 'index($a)' <<<"$installed" >/dev/null; then
    sed -n 's/^  schema: *//p' "$manifest"
  fi
done | sort -u | tr '\n' ' ')
outside=$(jq -r --arg ok " $schemas core platform " \
  '[.[] | .schema_name as $n | select($ok | contains(" " + $n + " ") | not) | .source] | unique | join(" ")' <<<"$lineage")
check "Không có quan hệ ngoài gói đang bật và lõi" "$outside" ""

# Gói có trong repo mà bản cài này chưa cài: không có dòng nào, theo mã gói hay theo lược đồ.
missing=0
for manifest in apps/*/app.yaml; do
  id=$(sed -n 's/^id: *//p' "$manifest")
  jq -e --arg a "$id" 'index($a)' <<<"$installed" >/dev/null && continue
  missing=$((missing + 1))
  schema=$(sed -n 's/^  schema: *//p' "$manifest")
  check "Gói $id chưa cài: không có nguồn dữ liệu" \
    "$(jq --arg a "$id" --arg s "$schema" '[.[] | select(.app == $a or .schema_name == $s)] | length' \
      <<<"$lineage")" 0
done
((missing > 0)) || echo "Mọi gói trong apps/ đều đã cài ở bản này; phần gói chưa cài chỉ kiểm ở CSDL (lineage.sql)."

exit $fail
