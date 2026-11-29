#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm tra gói qua cổng APISIX sau khi `make app-install APP=drive`: tenant và người tạo do token quyết định; người
# thường chỉ tạo được thư mục riêng, chỉ nộp vào thư mục mở hay thư mục riêng của mình, không đặt được trạng thái;
# thư mục riêng cùng tài liệu trong nó ẩn với mọi vai trò khác người tạo, kể cả đọc thẳng theo mã; mỗi số văn bản
# chỉ một bản hiệu lực; khóa ngoại ghép chặn nối vào thư mục của xã khác; menu theo tenant. Phần bản tệp (tải lên,
# EICAR, chỉ nối thêm) ở tests/files.sh, gọi ở cuối. Chạy trên xã Thanh Đông, đối chứng là xã Thanh Tây: tài khoản demo
# của lõi có ở mọi bản cài. Tệp này chỉ CI và người phát triển chạy, bộ cài gói không đọc tests/ (ADR 0022). Tự dọn dữ
# liệu đã tạo bằng psql trong máy chủ, vì gói không cho xóa tài liệu đã hiệu lực qua API.
#
# SC2016: biến GraphQL ($code) phải nằm trong nháy đơn để shell không mở rộng; giá trị đi qua trường variables.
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
errors() { jq 'has("errors")' <<<"$1"; }
pick() { jq -r ".data.$1"; }

user_a=$(token user.a)
admin_a=$(token admin.a)
manager_a=$(token manager.a "$(uv run --quiet --no-project python scripts/otp.py next manager.a)")
user_b=$(token user.b)
admin_b=$(token admin.b)
code="smoke-$(date +%s)-$RANDOM"

# shellcheck disable=SC2329 # gọi qua trap EXIT bên dưới.
cleanup() {
  docker compose exec -T postgres psql -qXAt --username hasura --dbname mortise -v code="$code%" <<'SQL' >/dev/null
DELETE FROM app_drive.document_files f USING app_drive.documents d
  WHERE d.tenant_id = f.tenant_id AND d.id = f.document_id AND d.folder_code LIKE :'code';
DELETE FROM app_drive.documents WHERE folder_code LIKE :'code';
DELETE FROM app_drive.folders WHERE code LIKE :'code';
SQL
}
trap cleanup EXIT

# Thư mục: quản trị tạo thư mục dùng chung và thư mục mở; người thường chỉ tạo được thư mục riêng.
folder='mutation($code: String!, $kind: String!) { insert_app_drive_folders_one(object: {code: $code,
  name: "Thư mục kiểm thử", kind: $kind}) { tenant_id kind created_by_name } }'
check "Quản trị tạo thư mục dùng chung; tenant và tên người tạo lấy từ token" \
  "$(gql "$admin_a" "$folder" "{\"code\":\"$code-qc\",\"kind\":\"shared\"}" "$admin" |
    jq -r '.data.insert_app_drive_folders_one | "\(.tenant_id) \(.kind) \(.created_by_name)"')" "xa-a shared admin.a"
gql "$admin_a" "$folder" "{\"code\":\"$code-mo\",\"kind\":\"open\"}" "$admin" >/dev/null
check "Người thường không tạo được thư mục dùng chung" \
  "$(errors "$(gql "$user_a" "$folder" "{\"code\":\"$code-x\",\"kind\":\"shared\"}")")" true
mine='mutation($code: String!) { insert_app_drive_folders_one(object: {code: $code, name: "Của tôi"}) { kind } }'
check "Người thường tạo thư mục riêng, loại do quyền đặt" \
  "$(gql "$user_a" "$mine" "{\"code\":\"$code-rieng\"}" | pick insert_app_drive_folders_one.kind)" private

# Nộp tài liệu theo loại thư mục.
doc='mutation($f: String!, $t: String!, $n: String) { insert_app_drive_documents_one(object: {folder_code: $f,
  title: $t, doc_no: $n}) { id status created_by_name } }'
check "Người thường nộp vào thư mục dùng chung bị từ chối" \
  "$(errors "$(gql "$user_a" "$doc" "{\"f\":\"$code-qc\",\"t\":\"Quy chế\"}")")" true
out=$(gql "$user_a" "$doc" "{\"f\":\"$code-mo\",\"t\":\"Mẫu biên bản\"}")
check "Người thường nộp vào thư mục mở, tài liệu là bản nháp, tên người nộp từ token" \
  "$(jq -r '.data.insert_app_drive_documents_one | "\(.status) \(.created_by_name)"' <<<"$out")" "draft user.a"
open_doc=$(jq -r '.data.insert_app_drive_documents_one.id' <<<"$out")
private_doc=$(gql "$user_a" "$doc" "{\"f\":\"$code-rieng\",\"t\":\"Ghi chép riêng\"}" |
  pick insert_app_drive_documents_one.id)
check "Người thường nộp vào thư mục riêng của mình" "$([[ "$private_doc" =~ ^[0-9a-f-]{36}$ ]] && echo yes)" yes
check "Người thường không đặt được trạng thái hiệu lực" "$(errors "$(gql "$user_a" 'mutation($f: String!) {
  insert_app_drive_documents_one(object: {folder_code: $f, title: "x", doc_no: "1", status: "effective"}) { id } }' \
  "{\"f\":\"$code-mo\"}")")" true
check "Người thường không tự đặt được người nộp" "$(errors "$(gql "$user_a" 'mutation($f: String!) {
  insert_app_drive_documents_one(object: {folder_code: $f, title: "x", created_by: "nguoi-khac"}) { id } }' \
  "{\"f\":\"$code-mo\"}")")" true
check "Người thường không chuyển được tài liệu sang thư mục khác" "$(errors "$(gql "$user_a" 'mutation($id: uuid!,
  $f: String!) { update_app_drive_documents_by_pk(pk_columns: {id: $id}, _set: {folder_code: $f}) { id } }' \
  "{\"id\":\"$open_doc\",\"f\":\"$code-qc\"}")")" true

# Một bản hiệu lực mỗi số văn bản (chỉ mục duy nhất từng phần), kể cả khi lệnh đi thẳng qua GraphQL.
issue='mutation($f: String!, $t: String!, $n: String, $s: String!) { insert_app_drive_documents_one(object: {
  folder_code: $f, title: $t, doc_no: $n, status: $s}) { id } }'
number="$code/QC"
first=$(gql "$manager_a" "$issue" "{\"f\":\"$code-qc\",\"t\":\"Quy chế bản 1\",\"n\":\"$number\",\"s\":\"effective\"}" \
  manager | pick insert_app_drive_documents_one.id)
check "Lãnh đạo nộp bản hiệu lực vào thư mục dùng chung" "$([[ "$first" =~ ^[0-9a-f-]{36}$ ]] && echo yes)" yes
check "Hai bản hiệu lực cùng số bị từ chối" "$(errors "$(gql "$manager_a" "$issue" \
  "{\"f\":\"$code-mo\",\"t\":\"Quy chế bản 2\",\"n\":\"$number\",\"s\":\"effective\"}" manager)")" true
check "Bản hiệu lực không có số bị từ chối" "$(errors "$(gql "$manager_a" "$issue" \
  "{\"f\":\"$code-qc\",\"t\":\"Không số\",\"n\":null,\"s\":\"effective\"}" manager)")" true
gql "$manager_a" 'mutation($id: uuid!) { update_app_drive_documents_by_pk(pk_columns: {id: $id},
  _set: {status: "superseded"}) { id } }' "{\"id\":\"$first\"}" manager >/dev/null
second=$(gql "$manager_a" "$issue" "{\"f\":\"$code-qc\",\"t\":\"Quy chế bản 2\",\"n\":\"$number\",\"s\":\"effective\"}" \
  manager | pick insert_app_drive_documents_one.id)
check "Chuyển bản cũ sang đã thay thế thì bản mới cùng số hiệu lực được" \
  "$([[ "$second" =~ ^[0-9a-f-]{36}$ ]] && echo yes)" yes
check "Lãnh đạo không nộp được vào thư mục riêng của người khác" "$(errors "$(gql "$manager_a" "$issue" \
  "{\"f\":\"$code-rieng\",\"t\":\"x\",\"n\":null,\"s\":\"draft\"}" manager)")" true

# Thư mục riêng ẩn với mọi vai trò khác người tạo, đọc thẳng theo mã thư mục và mã tài liệu.
hidden='query($c: String!, $id: uuid!) { f: app_drive_folders(where: {code: {_eq: $c}}) { code }
  d: app_drive_documents_by_pk(id: $id) { id } l: app_drive_documents(where: {folder_code: {_eq: $c}}) { id } }'
seen() { gql "$1" "$hidden" "{\"c\":\"$code-rieng\",\"id\":\"$private_doc\"}" "${2:-user}" |
  jq -c '[(.data.f | length), (.data.d != null), (.data.l | length)]'; }
check "Người tạo thấy thư mục riêng và tài liệu trong đó" "$(seen "$user_a")" "[1,true,1]"
check "Lãnh đạo cùng xã không thấy, cả vai trò user lẫn manager" \
  "$(seen "$manager_a") $(seen "$manager_a" manager)" "[0,false,0] [0,false,0]"
check "Quản trị cùng xã không thấy" "$(seen "$admin_a" "$admin")" "[0,false,0]"
check "Lãnh đạo không sửa được tài liệu trong thư mục riêng của người khác" "$(gql "$manager_a" 'mutation($id: uuid!) {
  update_app_drive_documents(where: {id: {_eq: $id}}, _set: {title: "bị sửa"}) { affected_rows } }' \
  "{\"id\":\"$private_doc\"}" manager | pick update_app_drive_documents.affected_rows)" 0

# Cách ly tenant: xã Thanh Tây không thấy gì của xã Thanh Đông và không nối được vào thư mục của xã Thanh Đông.
check "Xã Thanh Tây không thấy thư mục, tài liệu của xã Thanh Đông" "$(gql "$user_b" 'query($c: String!) {
  f: app_drive_folders(where: {code: {_like: $c}}) { code } d: app_drive_documents(where: {folder_code: {_like: $c}})
  { id } }' "{\"c\":\"$code%\"}" | jq -c '[(.data.f | length), (.data.d | length)]')" "[0,0]"
check "Quản trị xã Thanh Tây không nộp được vào thư mục của xã Thanh Đông" "$(errors "$(gql "$admin_b" "$issue" \
  "{\"f\":\"$code-qc\",\"t\":\"x\",\"n\":null,\"s\":\"draft\"}" "$admin")")" true

# Xóa: tài liệu đã hiệu lực không xóa được qua API; thư mục còn tài liệu không xóa được.
check "Quản trị không xóa được tài liệu đang hiệu lực, đã thay thế" "$(gql "$admin_a" 'mutation($n: String!) {
  delete_app_drive_documents(where: {doc_no: {_eq: $n}}) { affected_rows } }' "{\"n\":\"$number\"}" "$admin" |
  pick delete_app_drive_documents.affected_rows)" 0
wipe='mutation { delete_app_drive_documents(where: {}) { affected_rows } }'
check "Lãnh đạo, người thường không có quyền xóa tài liệu" "$(gql "$manager_a" "$wipe" '{}' manager |
  jq -r '.errors[0].extensions.code') $(gql "$user_a" "$wipe" | jq -r '.errors[0].extensions.code')" \
  "validation-failed validation-failed"
check "Thư mục còn tài liệu không xóa được" "$(errors "$(gql "$admin_a" 'mutation($c: String!) {
  delete_app_drive_folders(where: {code: {_eq: $c}}) { affected_rows } }' "{\"c\":\"$code-qc\"}" "$admin")")" true

menu='{ platform_menu_items(where: {app: {_eq: "drive"}}) { tenant_id } }'
check "Menu của gói: năm mục, chỉ của tenant mình" \
  "$(gql "$user_a" "$menu" | jq -c '[.data.platform_menu_items[].tenant_id] | [unique, length]')" '[["xa-a"],5]'

# Dữ liệu demo (seed/demo.yaml): hai thư mục, năm tài liệu ở xã Thanh Đông; quy chế làm việc có đúng một bản hiệu lực.
demo='{ f: app_drive_folders(where: {code: {_in: ["QUY-CHE", "BIEU-MAU"]}}) { code }
  e: app_drive_documents(where: {doc_no: {_eq: "01/QC-MAU"}, status: {_eq: "effective"}}) { id } }'
counts=$(gql "$user_a" "$demo" | jq -r '.data | "\(.f | length)/\(.e | length)"')
if [[ "$counts" != "0/0" ]]; then
  check "Dữ liệu demo của xã Thanh Đông: hai thư mục, một bản hiệu lực của 01/QC-MAU" "$counts" "2/1"
else
  echo "SKIP  Dữ liệu demo chưa nạp (make seed-demo)"
fi

DRIVE_CODE="$code" DRIVE_OPEN_DOC="$open_doc" DRIVE_PRIVATE_DOC="$private_doc" DRIVE_SHARED_DOC="$second" \
  apps/drive/tests/files.sh || fail=1
exit $fail
