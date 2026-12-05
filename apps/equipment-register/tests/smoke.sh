#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm gói sinh từ mô hình trên CSDL thật, qua cổng APISIX, sau `make app-install APP=equipment-register` (ADR 0088):
# xã Thanh Tây không đọc, không sửa được dòng của xã Thanh Đông; tenant_id và created_by không gửi được từ client
# mà lấy từ token; mức "của tôi" chỉ trả dòng người gọi tạo, kể cả dòng con đi theo phiếu cha; khóa ngoại sang dòng
# của tenant khác bị CSDL từ chối; mỗi lần ghi để lại nhật ký (ADR 0009); cột của migration nối tiếp (Hạn bảo hành)
# có sau khi nâng cấp và mọi migration của gói đã áp.
#
# "Người khác" cùng xã là admin.a gọi bằng vai trò user, như smoke của gói giao việc: không phải nhập OTP. Tệp này chỉ
# CI và người phát triển chạy, bộ cài gói không đọc tests/ (ADR 0022). Tự dọn dữ liệu đã tạo. Cần lõi đang chạy và
# đã `make seed`.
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
admin=tenant_admin
t=app_equipment_register
fail=0

check() {
  if [[ "$2" == "$3" ]]; then echo "PASS  $1"; else echo "FAIL  $1 (muốn: $3, nhận: $2)"; fail=1; fi
}
token() {
  curl -fsS "$base/auth/realms/mortise/protocol/openid-connect/token" \
    -d grant_type=password -d client_id=mortise-test \
    -d "username=$1" -d "password=$DEMO_USER_PASSWORD" | jq -r .access_token
}
# gql TOKEN QUERY [VARIABLES_JSON] [VAI_TRÒ]: in nguyên phản hồi GraphQL; vai trò mặc định user.
gql() {
  jq -cn --arg q "$2" --argjson v "${3:-{\}}" '{query: $q, variables: $v}' |
    curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $1" -H "X-Hasura-Role: ${4:-user}" \
      -H 'Content-Type: application/json' -d @-
}
# vars tên=giá_trị ...: đối tượng variables, giá trị là chuỗi; jq dựng để không ghép chuỗi JSON bằng tay.
vars() {
  local args=()
  for pair in "$@"; do args+=(--arg "${pair%%=*}" "${pair#*=}"); done
  jq -cn "${args[@]}" '$ARGS.named'
}
errors() { jq 'has("errors")' <<<"$1"; }
sub_of() {
  local part
  part=$(cut -d. -f2 <<<"$1" | tr '_-' '/+')
  while ((${#part} % 4)); do part+="="; done
  base64 -d <<<"$part" | jq -r .sub
}
psql_q() { docker compose exec -T postgres psql -qXAt --username hasura --dbname mortise "$@"; }
# Các thao tác ghi trên một dòng, theo thứ tự: "INSERT" hay "INSERT UPDATE". psql chỉ thay :'x' trong SQL từ stdin.
audit_ops() {
  psql_q -v table="$t.$1" -v id="$2" <<'SQL'
SELECT string_agg(op, ' ' ORDER BY id) FROM core.audit_log
WHERE table_name = :'table' AND row_key ->> 'id' = :'id'
SQL
}

admin_a=$(token admin.a)
admin_b=$(token admin.b)
user_a=$(token user.a)
user_b=$(token user.b)
code="smoke-$(date +%s)-$RANDOM"

add_room='mutation($ma: String!) { insert_app_equipment_register_phong_one(object: {ma: $ma, ten: "Phòng kiểm thử"}) {
  id tenant_id created_by } }'
add_device='mutation($ma: String!, $room: uuid!, $until: date) { insert_app_equipment_register_thiet_bi_one(object: {
  ma: $ma, ten: "Máy kiểm thử", phong_id: $room, han_bao_hanh: $until}) { id han_bao_hanh } }'
add_report='mutation($title: String!, $device: uuid!) { insert_app_equipment_register_bao_hong_one(object: {
  tieu_de: $title, mo_ta: "Không lên nguồn", ngay_bao: "2026-12-01", thiet_bi_id: $device}) { id created_by } }'
add_repair='mutation($report: uuid!) { insert_app_equipment_register_sua_chua_one(object: {bao_hong_id: $report,
  noi_dung: "Thay nguồn", ngay_sua: "2026-12-02"}) { id } }'

# Tenant và người tạo lấy từ token.
out=$(gql "$admin_a" "$add_room" "$(vars ma="$code")" "$admin")
room_a=$(jq -r '.data.insert_app_equipment_register_phong_one.id' <<<"$out")
check "Thêm phòng: tenant và người tạo lấy từ token" \
  "$(jq -r '.data.insert_app_equipment_register_phong_one | "\(.tenant_id) \(.created_by)"' <<<"$out")" \
  "xa-a $(sub_of "$admin_a")"
check "Client không gửi được tenant_id" "$(errors "$(gql "$admin_a" 'mutation($ma: String!) {
  insert_app_equipment_register_phong_one(object: {ma: $ma, ten: "x", tenant_id: "xa-b"}) { id } }' \
  "$(vars ma="$code-t")" "$admin")")" true
check "Client không gửi được created_by" "$(errors "$(gql "$admin_a" 'mutation($ma: String!) {
  insert_app_equipment_register_phong_one(object: {ma: $ma, ten: "x", created_by: "khac"}) { id } }' \
  "$(vars ma="$code-c")" "$admin")")" true
check "Cán bộ không thêm được phòng (mô hình: user chỉ đọc)" \
  "$(errors "$(gql "$user_a" "$add_room" "$(vars ma="$code-u")")")" true

# Cột của migration nối tiếp (mô hình 2) ghi và đọc được qua GraphQL.
out=$(gql "$admin_a" "$add_device" "$(vars ma="$code" room="$room_a" until=2027-12-31)" "$admin")
device_a=$(jq -r '.data.insert_app_equipment_register_thiet_bi_one.id' <<<"$out")
check "Cột Hạn bảo hành của migration nối tiếp ghi, đọc được" \
  "$(jq -r '.data.insert_app_equipment_register_thiet_bi_one.han_bao_hanh' <<<"$out")" 2027-12-31
migrations=$(find apps/equipment-register/schema/migrations -name '*.sql' | wc -l)
check "Mọi migration của gói đã áp" \
  "$(psql_q -c 'SELECT count(*) FROM public.equipment_register_schema_migrations')" "$((migrations))"

# Xã Thanh Tây: dữ liệu riêng, không thấy và không sửa được dòng của xã Thanh Đông.
room_b=$(gql "$admin_b" "$add_room" "$(vars ma="$code-b")" "$admin" |
  jq -r '.data.insert_app_equipment_register_phong_one.id')
device_b=$(gql "$admin_b" "$add_device" "$(vars ma="$code-b" room="$room_b")" "$admin" |
  jq -r '.data.insert_app_equipment_register_thiet_bi_one.id')
by_pk='query($id: uuid!) { app_equipment_register_thiet_bi_by_pk(id: $id) { id } }'
check "Xã Thanh Tây không đọc được thiết bị của xã Thanh Đông" \
  "$(gql "$user_b" "$by_pk" "$(vars id="$device_a")" | jq -c '.data.app_equipment_register_thiet_bi_by_pk')" null
set_state='mutation($id: uuid!, $s: String!) { update_app_equipment_register_thiet_bi(where: {id: {_eq: $id}},
  _set: {tinh_trang: $s}) { affected_rows } }'
check "Quản trị xã Thanh Tây sửa thiết bị của xã Thanh Đông: 0 dòng" \
  "$(gql "$admin_b" "$set_state" "$(vars id="$device_a" s=hong)" "$admin" |
    jq -r '.data.update_app_equipment_register_thiet_bi.affected_rows')" 0

# Khóa ngoại ghép (tenant_id, phong_id): không đặt được thiết bị vào phòng của xã khác.
out=$(gql "$admin_a" "$add_device" "$(vars ma="$code-x" room="$room_b")" "$admin")
check "CSDL từ chối thiết bị trỏ sang phòng của xã khác" \
  "$(jq -r '.errors[0].message // "không lỗi"' <<<"$out" | grep -ci 'foreign key' || true)" 1

# "Của tôi": cán bộ chỉ thấy và sửa phiếu mình lập; lần sửa chữa đi theo phiếu cha.
out=$(gql "$user_a" "$add_report" "$(vars title="$code phiếu" device="$device_a")")
report_a=$(jq -r '.data.insert_app_equipment_register_bao_hong_one.id' <<<"$out")
check "Phiếu báo hỏng: người lập lấy từ token" \
  "$(jq -r '.data.insert_app_equipment_register_bao_hong_one.created_by' <<<"$out")" "$(sub_of "$user_a")"
report_other=$(gql "$admin_a" "$add_report" "$(vars title="$code người khác" device="$device_a")" |
  jq -r '.data.insert_app_equipment_register_bao_hong_one.id')
mine='query($p: String!) { app_equipment_register_bao_hong(where: {tieu_de: {_like: $p}}) { id } }'
check "Cán bộ chỉ thấy phiếu mình lập" \
  "$(gql "$user_a" "$mine" "$(vars p="$code%")" | jq -c '[.data.app_equipment_register_bao_hong[].id]')" \
  "[\"$report_a\"]"
check "Quản trị đơn vị thấy cả hai phiếu" \
  "$(gql "$admin_a" "$mine" "$(vars p="$code%")" "$admin" | jq '.data.app_equipment_register_bao_hong | length')" 2
check "Người khác cùng xã sửa phiếu của cán bộ: 0 dòng" "$(gql "$admin_a" 'mutation($id: uuid!) {
  update_app_equipment_register_bao_hong(where: {id: {_eq: $id}}, _set: {mo_ta: "Sửa hộ"}) { affected_rows } }' \
  "$(vars id="$report_a")" | jq -r '.data.update_app_equipment_register_bao_hong.affected_rows')" 0
# Trạng thái phiếu chỉ lãnh đạo đặt (write: [manager] trong model.yaml): cán bộ không tự đặt "Đã sửa xong".
check "Cán bộ tự đặt trạng thái phiếu mình lập bị từ chối" "$(errors "$(gql "$user_a" 'mutation($id: uuid!) {
  update_app_equipment_register_bao_hong(where: {id: {_eq: $id}}, _set: {trang_thai: "xong"}) { affected_rows } }' \
  "$(vars id="$report_a")")")" true
repair_a=$(gql "$user_a" "$add_repair" "$(vars report="$report_a")" |
  jq -r '.data.insert_app_equipment_register_sua_chua_one.id')
check "Cán bộ thêm lần sửa vào phiếu của người khác bị từ chối" \
  "$(errors "$(gql "$user_a" "$add_repair" "$(vars report="$report_other")")")" true
check "Người khác cùng xã không thấy lần sửa của phiếu cán bộ" "$(gql "$admin_a" 'query($id: uuid!) {
  app_equipment_register_sua_chua_by_pk(id: $id) { id } }' "$(vars id="$repair_a")" |
  jq -c '.data.app_equipment_register_sua_chua_by_pk')" null
check "CSDL từ chối phiếu trỏ sang thiết bị của xã khác" \
  "$(gql "$user_a" "$add_report" "$(vars title="$code chéo" device="$device_b")" |
    jq -r '.errors[0].message // "không lỗi"' | grep -ci 'foreign key' || true)" 1

# Nhật ký: mỗi lần ghi một dòng, đúng thao tác.
gql "$admin_a" "$set_state" "$(vars id="$device_a" s=hong)" "$admin" >/dev/null
check "Nhật ký ghi thêm phòng" "$(audit_ops phong "$room_a")" INSERT
check "Nhật ký ghi thêm rồi sửa thiết bị" "$(audit_ops thiet_bi "$device_a")" "INSERT UPDATE"
check "Nhật ký ghi thêm phiếu" "$(audit_ops bao_hong "$report_a")" INSERT
check "Nhật ký ghi thêm lần sửa" "$(audit_ops sua_chua "$repair_a")" INSERT

# Dọn: dòng con trước vì khóa ngoại RESTRICT; chỉ tenant_admin được xóa.
for token_x in "$admin_a" "$admin_b"; do
  gql "$token_x" 'mutation($p: String!) {
    delete_app_equipment_register_sua_chua(where: {bao_hong: {tieu_de: {_like: $p}}}) { affected_rows }
    delete_app_equipment_register_bao_hong(where: {tieu_de: {_like: $p}}) { affected_rows }
    delete_app_equipment_register_thiet_bi(where: {ma: {_like: $p}}) { affected_rows }
    delete_app_equipment_register_phong(where: {ma: {_like: $p}}) { affected_rows } }' \
    "$(vars p="$code%")" "$admin" >/dev/null
done
check "Dọn dữ liệu kiểm thử" "$(gql "$admin_a" 'query($p: String!) { app_equipment_register_phong(where: {
  ma: {_like: $p}}) { id } }' "$(vars p="$code%")" "$admin" | jq -c '.data.app_equipment_register_phong')" "[]"
exit $fail
