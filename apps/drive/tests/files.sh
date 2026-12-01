#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bản tệp của tài liệu qua cổng (ADR 0041), gọi từ tests/smoke.sh với tài liệu nó vừa tạo (biến DRIVE_*): tệp lên
# /v1/files rồi thêm dòng nối; người thường không tải được vào tài liệu của thư mục dùng chung; bản mới nối thêm, bản
# cũ còn; người cùng xã tải về đúng nội dung; xã Thanh Tây không thấy dòng nối và nhận 404 với mã tệp; EICAR bị từ chối
# và không có dòng nối; dòng nối không sửa, không xóa được, có nhật ký. Kiểm cả giới hạn đã nói trước: dòng nối của thư
# mục riêng ẩn với người khác, nhưng ai cùng xã biết mã tệp vẫn tải được tệp (files-api chỉ xét tenant). smoke.sh dọn
# dữ liệu sau khi tệp này chạy xong; tệp ở core.files không có lệnh xóa. Cuối tệp: chữ nhận dạng của tệp trong thư mục
# riêng chỉ người tạo đọc và tìm được (ADR 0092, 0093).
#
# SC2016: biến GraphQL ($d, $f) nằm trong nháy đơn để shell không mở rộng; giá trị đi qua trường variables.
# shellcheck disable=SC2016
set -euo pipefail
cd "$(dirname "$0")/../../.."
set -a
# shellcheck source=/dev/null
source .env
set +a
: "${DRIVE_CODE:?chạy từ apps/drive/tests/smoke.sh}" "${DRIVE_OPEN_DOC:?}" "${DRIVE_PRIVATE_DOC:?}" "${DRIVE_SHARED_DOC:?}"

base="${MORTISE_PUBLIC_URL:-http://localhost:9080}"
files="$base/v1/files"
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
# upload TOKEN TÊN: nội dung PDF ở stdin; in "<mã HTTP> <thân phản hồi>".
upload() {
  local response
  response=$(curl -s -X POST -H "Authorization: Bearer $1" -H "Content-Type: application/pdf" --data-binary @- \
    -w '\n%{http_code}' "$files?name=$2")
  echo "${response##*$'\n'} ${response%$'\n'*}"
}
pdf() { printf '%%PDF-1.4\n%% %s %s\n%%%%EOF\n' "$1" "$DRIVE_CODE"; }
file_of() { read -r _ body < <(pdf "$2" | upload "$1" "$2.pdf"); jq -r .id <<<"$body"; }
digest() { curl -fsS -H "Authorization: Bearer $1" "$files/$2/content" | sha256sum | cut -d' ' -f1; }

user_a=$(token user.a)
admin_a=$(token admin.a)
manager_a=$(token manager.a "$(uv run --quiet --no-project python scripts/otp.py next manager.a)")
user_b=$(token user.b)

link='mutation($d: uuid!, $f: uuid!) { insert_app_drive_document_files_one(object: {document_id: $d, file_id: $f,
  note: "Bản kiểm thử"}) { tenant_id created_by_name } }'
listed='query($d: uuid!) { rows: app_drive_document_files(where: {document_id: {_eq: $d}}, order_by: {created_at: asc})
  { file_id } }'
rows() { gql "$1" "$listed" "{\"d\":\"$2\"}" "${3:-user}" | jq -c '[.data.rows[].file_id]'; }

# Thư mục dùng chung: lãnh đạo tải lên, người thường không tải được, nhưng đọc và tải về được.
rule=$(file_of "$manager_a" quy-che-ban-2)
check "Lãnh đạo gắn bản tệp vào tài liệu của thư mục dùng chung; tên người tải lên từ token" \
  "$(gql "$manager_a" "$link" "{\"d\":\"$DRIVE_SHARED_DOC\",\"f\":\"$rule\"}" manager |
    jq -r '.data.insert_app_drive_document_files_one | "\(.tenant_id) \(.created_by_name)"')" "xa-a manager.a"
own=$(file_of "$user_a" ban-cua-can-bo)
check "Người thường không tải được vào tài liệu của thư mục dùng chung" \
  "$(errors "$(gql "$user_a" "$link" "{\"d\":\"$DRIVE_SHARED_DOC\",\"f\":\"$own\"}")")" true
check "Người cùng xã thấy bản tệp và tải về đúng nội dung" \
  "$(rows "$user_a" "$DRIVE_SHARED_DOC") $(digest "$user_a" "$rule")" \
  "[\"$rule\"] $(pdf quy-che-ban-2 | sha256sum | cut -d' ' -f1)"

# Thư mục mở: người thường tải lên; bản mới nối sau bản cũ, bản cũ vẫn còn.
gql "$user_a" "$link" "{\"d\":\"$DRIVE_OPEN_DOC\",\"f\":\"$own\"}" >/dev/null
newer=$(file_of "$user_a" ban-moi)
gql "$user_a" "$link" "{\"d\":\"$DRIVE_OPEN_DOC\",\"f\":\"$newer\"}" >/dev/null
check "Thư mục mở: hai bản, bản cũ vẫn còn" "$(rows "$user_a" "$DRIVE_OPEN_DOC")" "[\"$own\",\"$newer\"]"

# Xã Thanh Tây: không thấy dòng nối, 404 với mã tệp, không gắn được vào tài liệu của xã Thanh Đông.
check "Xã Thanh Tây không thấy bản tệp của xã Thanh Đông" "$(rows "$user_b" "$DRIVE_SHARED_DOC")" "[]"
check "Xã Thanh Tây nhận 404 với mã tệp của xã Thanh Đông" \
  "$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $user_b" "$files/$rule") \
$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $user_b" "$files/$rule/content")" "404 404"
check "Xã Thanh Tây không gắn được tệp vào tài liệu của xã Thanh Đông" \
  "$(errors "$(gql "$user_b" "$link" "{\"d\":\"$DRIVE_OPEN_DOC\",\"f\":\"$newer\"}")")" true

# Chuỗi EICAR ghép từ hai nửa lúc chạy như scripts/smoke.sh, để tệp này không bị phần mềm diệt virus nhận là nhiễm.
# shellcheck disable=SC2016 # "$" là ký tự của chuỗi thử, không phải biến.
eicar='X5O!P%@AP[4\PZX54(P^)7CC)7}$'
# shellcheck disable=SC2016
eicar+='EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*'
read -r status body < <(printf '%s' "$eicar" | upload "$user_a" nhiem.pdf)
check "Tệp thử EICAR bị từ chối, không có mã tệp để gắn" "$status $(jq -r '.id // "không có"' <<<"$body")" \
  "422 không có"
check "Sau lần từ chối, tài liệu vẫn chỉ có hai bản" "$(rows "$user_a" "$DRIVE_OPEN_DOC")" "[\"$own\",\"$newer\"]"

change='mutation($d: uuid!) { update_app_drive_document_files(where: {document_id: {_eq: $d}}, _set: {note: "bị sửa"})
  { affected_rows } delete_app_drive_document_files(where: {document_id: {_eq: $d}}) { affected_rows } }'
code_of() { gql "$1" "$change" "{\"d\":\"$DRIVE_OPEN_DOC\"}" "${2:-user}" | jq -r '.errors[0].extensions.code'; }
check "Bản tệp không sửa, không xóa được, kể cả lãnh đạo và quản trị" \
  "$(code_of "$user_a") $(code_of "$manager_a" manager) $(code_of "$admin_a" "$admin")" \
  "validation-failed validation-failed validation-failed"

# Thư mục riêng: dòng nối ẩn với người khác; mã tệp thì không (giới hạn của ADR 0041, ghi ở README của gói).
secret=$(file_of "$user_a" ghi-chep-rieng)
gql "$user_a" "$link" "{\"d\":\"$DRIVE_PRIVATE_DOC\",\"f\":\"$secret\"}" >/dev/null
check "Bản tệp trong thư mục riêng: người tạo thấy, lãnh đạo và quản trị không thấy" \
  "$(rows "$user_a" "$DRIVE_PRIVATE_DOC") $(rows "$manager_a" "$DRIVE_PRIVATE_DOC" manager) \
$(rows "$admin_a" "$DRIVE_PRIVATE_DOC" "$admin")" "[\"$secret\"] [] []"
check "Giới hạn đã nói trước: người cùng xã biết mã tệp vẫn tải được tệp của thư mục riêng" \
  "$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $manager_a" "$files/$secret/content")" 200

# Chữ nhận dạng (ADR 0092, 0093, bổ sung): chỉ đọc và tìm qua dòng nối, nên chữ của tệp trong thư mục riêng chỉ người
# tạo thấy, kể cả người cùng xã gọi thẳng GraphQL. Dòng chữ ghi thẳng bằng SQL như dịch vụ ocr ghi, để bài này không cần
# `make ocr-up`; tệp là text/plain nên dịch vụ ocr (nếu đang chạy) không nhận nó và không ghi đè.
psql_drive() { docker compose exec -T postgres psql -qXAt -v ON_ERROR_STOP=1 --username hasura --dbname mortise "$@"; }
scan=$(printf 'ban scan %s\n' "$DRIVE_CODE" | curl -fsS -X POST -H "Authorization: Bearer $user_a" \
  -H 'Content-Type: text/plain' --data-binary @- "$files?name=ban-scan-rieng.txt" | jq -r .id)
# shellcheck disable=SC2329 # gọi qua trap EXIT bên dưới.
forget_scan() { psql_drive -v id="$scan" <<<"DELETE FROM platform.file_texts WHERE file_id = :'id';" >/dev/null; }
trap forget_scan EXIT
phrase="Biên bản riêng $DRIVE_CODE về phân cấp quản lý chợ"
psql_drive -v id="$scan" -v phrase="$phrase" >/dev/null <<'SQL'
INSERT INTO platform.file_texts (file_id, tenant_id, name, status, pages, engine)
SELECT id, tenant_id, name, 'done', jsonb_build_array(:'phrase'), 'smoke' FROM core.files WHERE id = :'id';
SQL
gql "$user_a" "$link" "{\"d\":\"$DRIVE_PRIVATE_DOC\",\"f\":\"$scan\"}" >/dev/null
text_of() { # in: số tệp có chữ đọc được qua dòng nối, và số tệp tìm ra kèm đoạn trích có chữ gốc
  local read='query($f: uuid!) { rows: app_drive_document_files(where: {file_id: {_eq: $f}}) { file_text { pages } } }'
  local search='query($q: String!) { rows: app_drive_document_files_file_search(args: {q: $q}) {
    file_id file_text { snippet(args: {q: $q}) } } }'
  echo "$(gql "$1" "$read" "{\"f\":\"$scan\"}" | jq '[.data.rows[] | select(.file_text != null)] | length') \
$(gql "$1" "$search" '{"q":"bien ban rieng phan cap"}' | jq --arg f "$scan" \
    '[.data.rows[] | select(.file_id == $f and (.file_text.snippet // "" | test("phân cấp")))] | length')"
}
check "Thư mục riêng: người tạo đọc được chữ nhận dạng và tìm ra tệp không dấu, kèm đoạn trích" "$(text_of "$user_a")" "1 1"
check "Thư mục riêng: người cùng xã (lãnh đạo, quản trị) không đọc, không tìm ra chữ" \
  "$(text_of "$manager_a") $(text_of "$admin_a")" "0 0 0 0"
check "Xã Thanh Tây không đọc, không tìm ra chữ" "$(text_of "$user_b")" "0 0"
check "Không ai đọc thẳng chữ nhận dạng theo mã tệp" "$(gql "$manager_a" \
  'query($f: uuid!) { platform_file_texts(where: {file_id: {_eq: $f}}) { pages } }' "{\"f\":\"$scan\"}" |
  jq -r '.errors[0].extensions.code')" validation-failed

audit=$(docker compose exec -T postgres psql -qXAt --username hasura --dbname mortise -v id="$DRIVE_SHARED_DOC" <<'SQL'
SELECT op || ' ' || (after ->> 'created_by_name') FROM core.audit_log
WHERE table_name = 'app_drive.document_files' AND after ->> 'document_id' = :'id' ORDER BY id LIMIT 1
SQL
)
check "Nhật ký ghi việc gắn bản tệp với đúng người làm" "$audit" "INSERT manager.a"

exit $fail
