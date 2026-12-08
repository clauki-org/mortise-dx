#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm tra đầu-cuối mọi đường của lõi qua cổng APISIX: đăng nhập, cách ly tenant, quy trình, tệp, nhật ký thay
# đổi, thiết bị, kho lạnh, trợ lý. Mỗi nhóm kiểm có chú thích riêng ở đầu đoạn.
set -euo pipefail
cd "$(dirname "$0")/.."
# .env do `make env` sinh ra và không có trong repo, nên shellcheck không đọc theo.
set -a
# shellcheck source=/dev/null
source .env
set +a

base="${MORTISE_PUBLIC_URL:-http://localhost:9080}"
query='{"query":"{ core_tenants { id } }"}'
fail=0

check() {
  if [[ "$2" == "$3" ]]; then echo "PASS  $1"; else echo "FAIL  $1 (muốn: $3, nhận: $2)"; fail=1; fi
}

# Token cho kiểm thử lấy qua client mortise-test do `make seed` tạo; client giao diện không nhận mật khẩu trực tiếp.
# Người duyệt (manager) phải gửi kèm mã OTP (ADR 0011): token USER [MÃ_OTP].
token() {
  curl -fsS "$base/auth/realms/mortise/protocol/openid-connect/token" \
    -d grant_type=password -d client_id=mortise-test \
    -d "username=$1" -d "password=$DEMO_USER_PASSWORD" ${2:+-d "totp=$2"} | jq -r .access_token
}
# Mã OTP chưa dùng của người duyệt demo; scripts/otp.py chờ sang khung 30 giây mới nếu đã dùng hết mã còn hiệu lực.
otp() { uv run --quiet --no-project python scripts/otp.py next "$1"; }
# Claim của access token, dạng JSON.
claims() {
  local payload
  payload=$(cut -d. -f2 <<<"$1" | tr '_-' '/+')
  while (( ${#payload} % 4 )); do payload+="="; done
  base64 -d <<<"$payload"
}

status=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$base/v1/graphql" -H 'Content-Type: application/json' -d "$query")
check "API không token bị chặn tại cổng" "$status" 401

status=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$base/v1/graphql" \
  -H 'Authorization: Bearer invalid.token.value' -H 'Content-Type: application/json' -d "$query")
check "Token giả bị chặn tại cổng" "$status" 401

status=$(curl -s -o /dev/null -w '%{http_code}' "$base/auth/admin/")
check "Console quản trị Keycloak không lộ qua cổng" "$status" 403

# Cổng chỉ mở các đường OIDC của realm mortise (ADR 0007); mọi đường khác của Keycloak trả 403.
for path in /auth/realms/master/protocol/openid-connect/token /auth/realms/mortise/account/ \
  /auth/realms/mortise/clients-registrations/openid-connect; do
  check "Không lộ qua cổng: $path" "$(curl -s -o /dev/null -w '%{http_code}' "$base$path")" 403
done

check "Khóa công khai (JWKS) của realm lấy được qua cổng" \
  "$(curl -s "$base/auth/realms/mortise/protocol/openid-connect/certs" | jq -r 'has("keys")')" true

# Giao diện Tầng 2 đi qua cổng: trang và đường sâu (điều hướng phía trình duyệt) trả index.html kèm CSP; đường sai
# dưới /v1 trả 404 thay vì rơi xuống giao diện.
page_status=$(curl -s -o /dev/null -w '%{http_code}' "$base/some/page")
csp_headers=$(curl -sI "$base/" | grep -ci '^content-security-policy:' || true)
check "Giao diện qua cổng, có Content-Security-Policy" "$page_status $csp_headers" "200 1"
check "Đường API không tồn tại trả 404" "$(curl -s -o /dev/null -w '%{http_code}' "$base/v1/unknown")" 404

# Đăng nhập như trình duyệt (Authorization Code + PKCE) đi trọn qua cổng: trang đăng nhập và tài nguyên của nó,
# gửi form, đổi mã lấy token. Bài này hỏng khi danh sách đường mở ở cổng thiếu một trong các bước đó.
pkce_login() {
  local headers cookies verifier challenge page action assets asset location code
  headers=$(mktemp)
  verifier=$(openssl rand -hex 32)
  challenge=$(printf '%s' "$verifier" | openssl dgst -sha256 -binary | openssl base64 -A | tr '+/' '-_' | tr -d '=')
  page=$(curl -s -D "$headers" "$base/auth/realms/mortise/protocol/openid-connect/auth?client_id=mortise-web\
&response_type=code&scope=openid&redirect_uri=$base/callback&code_challenge=$challenge&code_challenge_method=S256")
  action=$(grep -o 'action="[^"]*"' <<<"$page" | head -1 | sed -e 's/^action="//' -e 's/"$//' -e 's/&amp;/\&/g')
  # Cookie phiên của Keycloak gửi lại bằng header như trình duyệt, không qua bộ nhớ cookie của curl: cookie mang cờ
  # Secure, trình duyệt coi http://*.localhost là ngữ cảnh an toàn nên vẫn nhận và gửi, còn curl chỉ ngoại lệ cho đúng
  # tên localhost và bỏ cookie đó, nên ở bản cài chạy dưới tên như dmt.localhost (ADR 0058) form đăng nhập về không có
  # phiên và Keycloak không chuyển hướng. Cấu hình Keycloak không đổi.
  cookies=$(sed -n 's/^[Ss]et-[Cc]ookie: *\([^;]*\).*/\1/p' "$headers" | tr -d '\r' | paste -sd ';' - | sed 's/;/; /g')
  rm -f "$headers"
  # Thiếu tài nguyên (CSS, JS) thì trình duyệt thấy trang đăng nhập vỡ dù form vẫn gửi được.
  assets=$(grep -oE '"/auth/resources/[^"]+\.(css|js)"' <<<"$page" | tr -d '"' || true)
  [[ -n "$assets" ]] || return 0
  for asset in $assets; do
    [[ "$(curl -s -o /dev/null -w '%{http_code}' "$base$asset")" == 200 ]] || return 0
  done
  location=$(curl -s -o /dev/null -H "Cookie: $cookies" -w '%{redirect_url}' --data-urlencode "username=$1" \
    --data-urlencode "password=$DEMO_USER_PASSWORD" "$action")
  code=$(sed -n 's/.*[?&]code=\([^&]*\).*/\1/p' <<<"$location")
  curl -s "$base/auth/realms/mortise/protocol/openid-connect/token" -d grant_type=authorization_code \
    -d client_id=mortise-web -d "code=$code" -d "redirect_uri=$base/callback" -d "code_verifier=$verifier" |
    jq -r '.access_token // empty'
}
browser_token=$(pkce_login user.a)
if [[ -n "$browser_token" ]]; then
  tenants=$(curl -s -X POST "$base/v1/graphql" -H "Authorization: Bearer $browser_token" \
    -H 'Content-Type: application/json' -d "$query" | jq -c '[.data.core_tenants[]?.id]')
else
  tenants="không lấy được token"
fi
check "Đăng nhập PKCE qua cổng đi trọn và gọi được API" "$tenants" '["xa-a"]'

# Trang đăng nhập (ADR 0076): tiếng Việt kể cả khi trình duyệt xin tiếng Anh, dùng theme mortise, và brand.css mà
# trang tải mang đúng màu chính sinh từ thương hiệu của bản cài.
login_page=$(curl -s -H 'Accept-Language: en-US,en;q=0.9' "$base/auth/realms/mortise/protocol/openid-connect/auth\
?client_id=mortise-web&response_type=code&scope=openid&redirect_uri=$base/callback\
&code_challenge=$(printf 'a%.0s' {1..43})&code_challenge_method=S256")
brand_css=$(grep -oE '/auth/resources/[^"]+/login/mortise/css/brand\.css' <<<"$login_page" | head -1 || true)
primary() { grep -o -- '--mortise-primary: #[0-9a-f]*' || true; }
login_lang=$(grep -o '<html[^>]* lang="[a-zA-Z-]*"' <<<"$login_page" | sed 's/.*lang="//; s/"$//' || true)
# Nhãn ô mật khẩu của bản dịch vi có sẵn trong Keycloak; trang tiếng Anh ghi "Password".
login_label=$(grep -o 'Mật khẩu' <<<"$login_page" | head -1 || true)
login_primary=$([[ -z "$brand_css" ]] || curl -s "$base$brand_css" | primary)
check "Trang đăng nhập tiếng Việt, theme mortise, màu theo thương hiệu bản cài" \
  "$login_lang $login_label $login_primary" \
  "vi Mật khẩu $(python3 scripts/login-brand.py \
    "${MORTISE_BRANDING_DIR:-./platform/web/brand}/branding.json" /dev/stdout | primary)"

# Thương hiệu org chỉnh trên trang "Thương hiệu" (ADR 0108): /v1/branding công khai trả bản ghi hay 404 khi org chưa
# chỉnh. Thương hiệu hiệu lực là bản ghi, không có thì branding.json của thư mục thương hiệu; các bài sau so với nó.
# Trang đăng nhập nạp /v1/branding/login.css sau brand.css: có bản ghi thì màu chính theo bản ghi, không thì CSS trống.
effective_brand=$(mktemp)
edited_status=$(curl -s -o "$effective_brand" -w '%{http_code}' "$base/v1/branding")
[[ "$edited_status" == 200 ]] || cp "${MORTISE_BRANDING_DIR:-./platform/web/brand}/branding.json" "$effective_brand"
runtime_css=$(grep -oE '/auth/resources/[^"]+/login/mortise/css/runtime\.css' <<<"$login_page" | head -1 || true)
check "Trang đăng nhập nạp CSS thương hiệu lúc chạy, màu theo bản ghi thương hiệu nếu có" \
  "$([[ -n "$runtime_css" ]] && curl -s "$base$runtime_css" | grep -c '@import url("/v1/branding/login.css")') \
$(curl -s -o /dev/null -w '%{http_code} %{content_type}' "$base/v1/branding/login.css" | cut -d';' -f1) \
$(curl -s "$base/v1/branding/login.css" | primary)" \
  "1 200 text/css $([[ "$edited_status" == 200 ]] && python3 scripts/login-brand.py "$effective_brand" /dev/stdout | primary)"

# Biểu tượng tab của trang đăng nhập là logo của bản cài (route login-favicon), không phải biểu tượng của Keycloak.
# nginx thử logo.svg, logo.png, logo.webp theo thứ tự; không có tệp nào thì 404, trình duyệt dùng biểu tượng mặc định.
favicon=$(grep -oE '/auth/resources/[^"]+/login/mortise/img/favicon\.ico' <<<"$login_page" | head -1 || true)
brand_dir="${MORTISE_BRANDING_DIR:-./platform/web/brand}"
check "Biểu tượng tab của trang đăng nhập là logo của bản cài" \
  "$([[ -z "$favicon" ]] || curl -s -o /dev/null -w '%{http_code} %{content_type}' "$base$favicon" | cut -d';' -f1)" \
  "$(for ext in svg:image/svg+xml png:image/png webp:image/webp; do
    [[ -f "$brand_dir/logo.${ext%%:*}" ]] && { echo "200 ${ext#*:}"; exit; }
  done
  echo "404 text/html")"

# Trang chào cho khách (ADR 0077): thương hiệu và danh sách ứng dụng là tệp tĩnh đọc được không cần token, đúng hợp
# đồng của chúng. Hai schema không cho trường lạ, nên tệp mang mã tenant hay dữ liệu của gói thì bị từ chối; /v1 vẫn
# đòi token (bài đầu tệp). Không đòi danh sách khác rỗng: smoke của lõi chạy được khi chưa cài gói nào.
public_check() { # ĐƯỜNG HỢP_ĐỒNG
  local file result
  file=$(mktemp)
  result=$(curl -s -o "$file" -w '%{http_code} %{content_type}' "$base$1")
  if [[ "$result" == "200 application/json"* ]] &&
    scripts/contracts.sh public "$2" "$file" >/dev/null; then
    result=ok
  fi
  rm -f "$file"
  check "Trang chào: $1 đọc được không token, đúng contracts/$2.schema.json" "$result" ok
}
public_check /branding.json branding
if [[ "$edited_status" == 200 ]]; then
  public_check /v1/branding branding
else
  check "Trang chào: org chưa chỉnh thương hiệu thì /v1/branding trả 404" "$edited_status" 404
fi
public_check /welcome/apps.json welcome-apps
check "Trang chào: API dữ liệu vẫn đòi token" \
  "$(curl -s -o /dev/null -w '%{http_code}' -X POST "$base/v1/graphql" -H 'Content-Type: application/json' \
    -d '{"query":"{ platform_apps { name } }"}')" 401

error=$(curl -s "$base/auth/realms/mortise/protocol/openid-connect/token" -d grant_type=password \
  -d client_id=mortise-web -d username=user.a -d "password=$DEMO_USER_PASSWORD" | jq -r .error)
check "Client giao diện không nhận mật khẩu trực tiếp" "$error" unauthorized_client

# Yêu cầu đăng nhập thiếu code_challenge bị Keycloak trả về redirect URI kèm lỗi, không hiện trang đăng nhập.
location=$(curl -s -o /dev/null -w '%{redirect_url}' "$base/auth/realms/mortise/protocol/openid-connect/auth\
?client_id=mortise-web&response_type=code&scope=openid&redirect_uri=$base/callback")
check "Client giao diện bắt buộc PKCE" "$(grep -o 'error=invalid_request' <<<"$location")" error=invalid_request

for pair in "user.a xa-a" "user.b xa-b"; do
  read -r user tenant <<<"$pair"
  tenants=$(curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $(token "$user")" \
    -H 'Content-Type: application/json' -d "$query" | jq -c '[.data.core_tenants[].id]')
  check "$user chỉ thấy dữ liệu tenant của mình" "$tenants" "[\"$tenant\"]"
done

# Tenant cha (ADR 0016): xã biết mình thuộc tỉnh nào; tài khoản của tỉnh với vai trò user chỉ thấy tenant của mình,
# không thấy tenant con. Vai trò rollup_reader không có quyền nào ở bảng của lõi, chỉ đọc view tổng hợp của gói.
parent_query='{"query":"{ core_tenants { id parent_id } }"}'
parent_of() {
  curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $1" -H "X-Hasura-Role: ${2:-user}" \
    -H 'Content-Type: application/json' -d "$parent_query"
}
check "user.a đọc được tenant cha của mình" "$(parent_of "$(token user.a)" | jq -c '.data.core_tenants')" \
  '[{"id":"xa-a","parent_id":"tinh-mau"}]'
leader=$(token leader.tinh)
check "Tài khoản tỉnh (vai trò user) chỉ thấy tenant của mình, không thấy tenant con" \
  "$(parent_of "$leader" | jq -c '[.data.core_tenants[].id]')" '["tinh-mau"]'
check "Vai trò rollup_reader không đọc được bảng tenant của lõi" \
  "$(parent_of "$leader" rollup_reader | jq -r '.errors[0].extensions.code // "không lỗi"')" validation-failed

# Khai báo bước của quy trình mẫu: đọc được qua GraphQL bằng token, chỉ dòng của tenant mình.
steps_query='{"query":"{ platform_workflow_steps(where: {process: {_eq: \"core-approval\"}}) { tenant_id step config } }"}'
for pair in "user.a xa-a" "user.b xa-b"; do
  read -r user tenant <<<"$pair"
  steps=$(curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $(token "$user")" \
    -H 'Content-Type: application/json' -d "$steps_query" \
    | jq -c '[.data.platform_workflow_steps[] | [.tenant_id, .step, (.config.actions | length)]]')
  check "$user đọc được khai báo bước của tenant mình" "$steps" "[[\"$tenant\",\"review\",2]]"
done

# Văn bản mẫu của lõi cho trợ lý hỏi văn bản (ADR 0021): trợ lý đọc bằng token người hỏi, nên mỗi tenant chỉ thấy bản
# chép của mình; đoạn đã bị thay vẫn trỏ tới đoạn thay nó; quan hệ tới văn bản không ra ngoài tenant.
passages_query=$(jq -nc --arg q '{ platform_knowledge_passages(where: {app: {_eq: "core"}},
  order_by: [{document_id: asc}, {position: asc}]) { tenant_id document_id passage_id superseded_by_passage
  document { tenant_id } } }' '{query: $q}')
for pair in "user.a xa-a" "user.b xa-b"; do
  read -r user tenant <<<"$pair"
  passages=$(curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $(token "$user")" \
    -H 'Content-Type: application/json' -d "$passages_query" | jq -c '[.data.platform_knowledge_passages[] |
      [.tenant_id, .document_id, .passage_id, .superseded_by_passage, .document.tenant_id]]')
  check "$user chỉ đọc được văn bản mẫu của tenant mình" "$passages" \
    "[[\"$tenant\",\"example-rules\",\"art-1-cl-1\",\"art-1\",\"$tenant\"],\
[\"$tenant\",\"example-rules\",\"art-1-cl-2\",null,\"$tenant\"],\
[\"$tenant\",\"example-rules-amendment\",\"art-1\",null,\"$tenant\"]]"
done

# Trợ lý hỏi văn bản (ADR 0021) trên văn bản mẫu, chạy cùng lõi: cổng đòi token; câu hỏi ngoài văn bản bị từ chối vì
# không có căn cứ mà không cần mô hình. Câu hỏi có trong văn bản tìm được đoạn rồi tới mô hình: mô hình chưa sẵn
# sàng (dưới đây) thì dịch vụ trả 503 dạng JSON chỉ cách bật; sẵn sàng thì trả lời kèm câu trích, hay từ chối với lý
# do khác "không tìm thấy đoạn". Không đòi đúng một câu trả lời: độ đúng của mô hình đo bằng bộ câu hỏi có đáp án,
# không bằng smoke.
#
# Mô hình sẵn sàng hay không theo nhà cung cấp dịch vụ trợ lý đang dùng (ADR 0021): với Ollama là
# container ollama đang chạy; với API thì không có container nào để nhìn, nên coi là sẵn sàng và lỗi của API (khóa,
# hạn mức) hiện thành FAIL kèm lý do. Chỉ đọc đúng một biến của container, không in biến nào khác.
provider=$(docker compose exec -T assistant printenv ASSISTANT_LLM_PROVIDER 2>/dev/null || true)
model_ready=yes
if [[ "${provider:-ollama}" == ollama ]] &&
  ! docker compose --profile ai ps --status running --services 2>/dev/null | grep -qx ollama; then
  model_ready=no
fi
ask_url="$base/v1/assistant/questions"
ask() {
  jq -nc --arg q "$1" '{question: $q, app: "core", documents: ["example-rules", "example-rules-amendment"]}' |
    curl -s -w '\n%{http_code}' -X POST "$ask_url" ${2:+-H "Authorization: Bearer $2"} \
      -H 'Content-Type: application/json' -d @-
}
no_evidence='Không tìm thấy đoạn nào'
check "Trợ lý: không token bị chặn tại cổng" "$(ask "Phòng họp đặt trước bao lâu?" | tail -1)" 401
user_a_token=$(token user.a)
reply=$(ask "Lương cơ sở hiện nay là bao nhiêu?" "$user_a_token")
check "Trợ lý: câu hỏi ngoài văn bản bị từ chối vì không có căn cứ" \
  "$(tail -1 <<<"$reply") $(sed '$d' <<<"$reply" | jq -r --arg p "$no_evidence" \
    '[.outcome, (.reason | startswith($p))] | @tsv')" "200 refused"$'\t'"true"
# Nhật ký câu hỏi: câu vừa hỏi có một dòng; chỉ tenant_admin của chính tenant đọc được; vai trò CSDL của trợ lý chỉ
# thêm được dòng, không xóa được.
log_query=$(jq -nc '{query: "{ platform_assistant_questions(where: {question: {_eq: \"Lương cơ sở hiện nay là bao nhiêu?\"}},
  order_by: {asked_at: desc}, limit: 1) { tenant_id outcome } }"}')
read_log() {
  curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $1" -H "X-Hasura-Role: $2" \
    -H 'Content-Type: application/json' -d "$log_query"
}
check "Nhật ký câu hỏi: quản trị xã Thanh Đông thấy câu vừa hỏi" \
  "$(read_log "$(token admin.a)" tenant_admin | jq -c '.data.platform_assistant_questions')" \
  '[{"tenant_id":"xa-a","outcome":"refused"}]'
check "Nhật ký câu hỏi: quản trị xã Thanh Tây không thấy câu của xã Thanh Đông" \
  "$(read_log "$(token admin.b)" tenant_admin | jq -c '[.data.platform_assistant_questions[].tenant_id] | unique - ["xa-b"]')" '[]'
check "Nhật ký câu hỏi: cán bộ (vai trò user) không đọc được nhật ký" \
  "$(read_log "$user_a_token" user | jq -r '.errors[0].extensions.code // "không lỗi"')" validation-failed
check "Nhật ký câu hỏi: vai trò CSDL của trợ lý không xóa được dòng" \
  "$(docker compose exec -T postgres psql -qAtX -U postgres -d mortise \
    -c 'SET ROLE assistant; DELETE FROM platform.assistant_questions' 2>&1 | grep -o 'permission denied' | head -1)" \
  "permission denied"
reply=$(ask "Phòng họp được đặt trước tối đa bao nhiêu ngày?" "$user_a_token")
if [[ $model_ready == yes ]]; then
  check "Trợ lý: câu hỏi có trong văn bản tìm được đoạn và tới mô hình" \
    "$(tail -1 <<<"$reply") $(sed '$d' <<<"$reply" | jq -r --arg p "$no_evidence" 'if .outcome == "answered"
      then (.citations | length > 0) else ((.reason // "") | startswith($p) | not) end')" \
    "200 true"
else
  check "Trợ lý: Ollama chưa bật thì câu hỏi cần mô hình nhận 503 dạng JSON chỉ cách bật" \
    "$(tail -1 <<<"$reply") $(sed '$d' <<<"$reply" | jq -r '.error | contains("make ai-up")')" "503 true"
fi

# Văn bản của trợ lý do quản trị đơn vị tải lên (ADR 0119): quản trị xã Thanh Đông tải một tệp Word; cán bộ không tải
# được; quản trị xã Thanh Tây không thấy và không xóa được văn bản đó, kể cả qua GraphQL; tệp có macro bị từ chối. Câu
# hỏi trúng nội dung tệp tìm được đoạn theo từ khóa cho người của xã Thanh Đông (không còn "Không tìm thấy đoạn", có
# mô hình thì trả lời, không thì 503), còn người của xã Thanh Tây hỏi đúng mã văn bản đó thì không tìm thấy đoạn nào.
# Cuối bài xóa văn bản; bản gốc ở lại kho tệp vì API tệp chưa có đường xóa.
unit_docx=$(mktemp) unit_macro=$(mktemp)
python3 - "$unit_docx" "$unit_macro" <<'PY'
import sys, zipfile
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MAIN = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
MACRO = "application/vnd.ms-word.document.macroEnabled.main+xml"
lines = ["Điều 1. Giờ làm việc", "Bộ phận một cửa nhận hồ sơ từ 7 giờ 30 tới 11 giờ 30 các ngày làm việc."]
body = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in lines)
for path, main in zip(sys.argv[1:], (MAIN, MACRO)):
    with zipfile.ZipFile(path, "w") as package:
        package.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/'
                         f'content-types"><Override PartName="/word/document.xml" ContentType="{main}"/></Types>')
        package.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>')
PY
# Tên văn bản đi trong địa chỉ, đã mã hóa: "Smoke giờ một cửa".
unit_url="$base/v1/assistant/documents?name=smoke.docx&title=Smoke%20gi%E1%BB%9D%20m%E1%BB%99t%20c%E1%BB%ADa"
unit_upload() { # TOKEN TỆP: thân trả về rồi mã HTTP ở dòng cuối
  curl -s -w '\n%{http_code}' -X POST "$unit_url" -H "Authorization: Bearer $1" \
    -H 'Content-Type: application/octet-stream' --data-binary "@$2"
}
unit_post() { # TOKEN ĐƯỜNG [THÂN]: mã HTTP
  curl -s -o /dev/null -w '%{http_code}' -X POST "$base/v1/assistant/documents$2" -H "Authorization: Bearer $1" \
    -H 'Content-Type: application/json' ${3:+-d "$3"}
}
unit_admin_a=$(token admin.a) unit_admin_b=$(token admin.b) unit_user_a=$(token user.a) unit_user_b=$(token user.b)
check "Văn bản đơn vị: cán bộ không tải lên được" "$(unit_upload "$unit_user_a" "$unit_docx" | tail -1)" 403
check "Văn bản đơn vị: tệp có macro bị từ chối" "$(unit_upload "$unit_admin_a" "$unit_macro" | tail -1)" 422
reply=$(unit_upload "$unit_admin_a" "$unit_docx")
unit_id=$(sed '$d' <<<"$reply" | jq -r '.document_id // empty')
check "Văn bản đơn vị: quản trị xã Thanh Đông tải lên, tách đoạn theo điều" \
  "$(tail -1 <<<"$reply") $(sed '$d' <<<"$reply" | jq -r '[.source, .passages] | @tsv')" "201 unit"$'\t'"1"
check "Văn bản đơn vị: quản trị xã Thanh Tây không thấy trong danh sách" \
  "$(curl -s -X POST "$base/v1/assistant/documents/list" -H "Authorization: Bearer $unit_admin_b" |
    jq -c --arg id "$unit_id" '[.documents[] | select(.document_id == $id)]')" '[]'
check "Văn bản đơn vị: quản trị xã Thanh Tây không xóa được" \
  "$(unit_post "$unit_admin_b" /delete "{\"document_id\":\"$unit_id\"}")" 404
check "Văn bản đơn vị: cán bộ không xóa được" "$(unit_post "$unit_user_a" /delete "{\"document_id\":\"$unit_id\"}")" 403
unit_gql=$(jq -nc --arg id "$unit_id" '{query: "query($id: String!) { platform_knowledge_passages(where:
  {app: {_eq: \"unit\"}, document_id: {_eq: $id}}) { tenant_id } }", variables: {id: $id}}')
unit_rows() {
  curl -s -X POST "$base/v1/graphql" -H "Authorization: Bearer $1" -H 'Content-Type: application/json' -d "$unit_gql" |
    jq -c '[.data.platform_knowledge_passages[].tenant_id]'
}
check "Văn bản đơn vị: GraphQL trả đoạn cho cán bộ xã Thanh Đông, không cho xã Thanh Tây" \
  "$(unit_rows "$unit_user_a") $(unit_rows "$unit_user_b")" '["xa-a"] []'
unit_ask() { # TOKEN: "found" khi có đoạn (200 trả lời hay từ chối vì lý do khác, 503 vì cần mô hình), "none" khi không
  local reply
  reply=$(jq -nc --arg id "$unit_id" '{question: "Bộ phận một cửa nhận hồ sơ từ mấy giờ?", app: "unit",
    documents: [$id]}' | curl -s -w '\n%{http_code}' -X POST "$base/v1/assistant/questions" \
    -H "Authorization: Bearer $1" -H 'Content-Type: application/json' -d @-)
  case "$(tail -1 <<<"$reply")" in
    200) sed '$d' <<<"$reply" | jq -r --arg p "$no_evidence" 'if (.reason // "") | startswith($p) then "none"
      else "found" end' ;;
    503) echo found ;;
    *) tail -1 <<<"$reply" ;;
  esac
}
check "Văn bản đơn vị: tìm được đoạn theo từ khóa cho xã Thanh Đông, xã Thanh Tây không tìm thấy" \
  "$(unit_ask "$unit_user_a") $(unit_ask "$unit_user_b")" "found none"
check "Văn bản đơn vị: quản trị xã Thanh Đông xóa được" \
  "$(unit_post "$unit_admin_a" /delete "{\"document_id\":\"$unit_id\"}")" 204
rm -f "$unit_docx" "$unit_macro"

# Trợ lý hỏi dữ liệu (ADR 0027) trên mục menu mẫu của lõi (/apps/core/ask-routed-example); màn hình hỏi chung (ADR
# 0099) chạy câu mẫu dữ liệu qua cùng đường này, không cần mô hình. Câu qua guard chạy bằng token người hỏi và chỉ trả
# dòng của tenant đó (mỗi tenant có bản chép văn bản mẫu của mình, nên thấy dòng của tenant khác là thấy văn bản
# trùng); câu ghi, introspection, bảng ngoài danh sách, thiếu hay quá limit bị guard từ chối có lý do; mỗi câu có một
# dòng nhật ký kèm câu truy vấn và số dòng, không kèm dòng dữ liệu. Token riêng vì giới hạn tần suất của /v1/assistant
# tính theo token.
data_token=$(token user.a)
data_question="Kiểm thử smoke trợ lý dữ liệu $(date +%s)-$RANDOM"
data_ask() {
  jq -nc --arg question "$data_question" --arg q "$1" \
    '{question: $question, app: "core", item: "ask-routed-example", query: $q}' |
    curl -s -w '\n%{http_code}' -X POST "$base/v1/assistant/data-queries" -H "Authorization: Bearer $data_token" \
      -H 'Content-Type: application/json' -d @-
}
# data_refused TỪ_KHÓA CÂU: in "<mã HTTP> <outcome> <lý do có chứa từ khóa>".
data_refused() {
  local reply
  reply=$(data_ask "$2")
  echo "$(tail -1 <<<"$reply") $(sed '$d' <<<"$reply" | jq -r --arg k "$1" '"\(.outcome) \(.reason // "" | contains($k))"')"
}
reply=$(data_ask '{ platform_knowledge_documents(where: {app: {_eq: "core"}}, order_by: {document_id: asc}, limit: 20) {
  document_id title retrieved } }')
check "Trợ lý dữ liệu: câu mẫu chạy bằng token người hỏi, chỉ thấy văn bản của tenant mình" \
  "$(tail -1 <<<"$reply") $(sed '$d' <<<"$reply" | jq -c '[.outcome, [.tables[].rows[]."document_id"]]')" \
  '200 ["data",["example-rules","example-rules-amendment"]]'
check "Trợ lý dữ liệu: câu ghi (mutation) bị guard từ chối" \
  "$(data_refused mutation 'mutation { delete_platform_knowledge_documents(where: {}) { affected_rows } }')" \
  "200 refused true"
check "Trợ lý dữ liệu: introspection (__schema) bị guard từ chối" \
  "$(data_refused __schema '{ __schema { types { name } } }')" "200 refused true"
check "Trợ lý dữ liệu: bảng ngoài danh sách của mục (nhật ký câu hỏi) bị guard từ chối" \
  "$(data_refused platform_assistant_questions '{ platform_assistant_questions(limit: 1) { question } }')" \
  "200 refused true"
check "Trợ lý dữ liệu: danh sách thiếu limit bị guard từ chối" \
  "$(data_refused 'phải có limit' '{ platform_knowledge_documents { title } }')" "200 refused true"
check "Trợ lý dữ liệu: limit quá max_rows của mục bị guard từ chối" \
  "$(data_refused 'từ 1 tới 20' '{ platform_knowledge_documents(limit: 500) { title } }')" "200 refused true"
data_log=$(jq -nc --arg question "$data_question" '{query: "query($q: String!) { platform_assistant_questions(
  where: {question: {_eq: $q}}) { tenant_id outcome item row_count answer model has_query: query } }", variables: {q: $question}}')
check "Nhật ký câu hỏi: mỗi câu hỏi dữ liệu một dòng kèm mục menu, câu truy vấn và số dòng, không kèm dòng dữ liệu" \
  "$(curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $(token admin.a)" -H 'X-Hasura-Role: tenant_admin' \
    -H 'Content-Type: application/json' -d "$data_log" | jq -c '.data.platform_assistant_questions | group_by(.outcome)
    | map([.[0].tenant_id, .[0].outcome, length, (map(.row_count) | unique), (map(.answer, .model) | unique),
      (map(.has_query != null) | unique), (map(.item) | unique)])')" \
  '[["xa-a","answered",1,[2],[null],[true],["ask-routed-example"]],'\
'["xa-a","refused",5,[null],[null],[true],["ask-routed-example"]]]'

# Trợ lý dữ liệu, câu hỏi gõ tự do (ADR 0034) trên cùng mục mẫu: cổng đòi token; câu trống là 400 và mục không có là
# 404, cả hai trước khi gọi mô hình. Mô hình sẵn sàng thì 200 với kết quả hay lời từ chối, kèm mô hình và số lượt viết
# câu (1 hay 2); chưa sẵn sàng thì 503 dạng JSON chỉ cách bật. Không đòi câu truy vấn đúng hay đúng một kết quả: độ
# đúng đo bằng bộ câu hỏi có đáp án. Câu hỏi riêng, khác $data_question, để kiểm nhật ký ở trên không đổi; token
# riêng vì giới hạn tần suất tính theo token.
free_token=$(token user.a)
free_question="Kiểm thử smoke câu hỏi dữ liệu gõ tự do $(date +%s)-$RANDOM: đơn vị mình có bao nhiêu văn bản mẫu?"
# free_ask CÂU_HỎI MỤC [TOKEN]: in thân phản hồi rồi mã HTTP ở dòng cuối.
free_ask() {
  jq -nc --arg q "$1" --arg item "$2" '{question: $q, app: "core", item: $item}' |
    curl -s -w '\n%{http_code}' -X POST "$base/v1/assistant/data-questions" ${3:+-H "Authorization: Bearer $3"} \
      -H 'Content-Type: application/json' -d @-
}
check "Trợ lý dữ liệu, câu gõ tự do: không token bị chặn tại cổng" \
  "$(free_ask "$free_question" ask-routed-example | tail -1)" 401
check "Trợ lý dữ liệu, câu gõ tự do: câu trống là 400" "$(free_ask "  " ask-routed-example "$free_token" | tail -1)" 400
check "Trợ lý dữ liệu, câu gõ tự do: mục menu không có là 404" \
  "$(free_ask "$free_question" no-such-item "$free_token" | tail -1)" 404
reply=$(free_ask "$free_question" ask-routed-example "$free_token")
free_log=$(jq -nc --arg question "$free_question" '{query: "query($q: String!) { platform_assistant_questions(
  where: {question: {_eq: $q}}) { tenant_id outcome item model attempts } }", variables: {q: $question}}')
free_row() {
  curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $(token admin.a)" -H 'X-Hasura-Role: tenant_admin' \
    -H 'Content-Type: application/json' -d "$free_log" | jq -c '[.data.platform_assistant_questions[] |
      [.tenant_id, .item, .model != null, (if .attempts == null then null else (.attempts | IN(1, 2)) end),
      (.outcome | IN("answered", "refused"))]]'
}
# Chế độ hiểu ý câu hỏi (ASSISTANT_DATA_MODE=intents, ADR 0084) chỉ hỏi được mục có lớp ngữ nghĩa; mục mẫu của lõi
# không có lớp đó, nên là 404 trước khi gọi mô hình và không có dòng nhật ký. Chỉ đọc đúng một biến của container.
data_mode=$(docker compose exec -T assistant printenv ASSISTANT_DATA_MODE 2>/dev/null || true)
if [[ $data_mode == intents ]]; then
  check "Trợ lý dữ liệu, câu gõ tự do, chế độ hiểu ý: mục mẫu không có lớp ngữ nghĩa là 404" "$(tail -1 <<<"$reply")" 404
  check "Nhật ký câu hỏi: câu gõ tự do vào mục không có lớp ngữ nghĩa không có dòng" "$(free_row)" '[]'
elif [[ $model_ready == yes ]]; then
  check "Trợ lý dữ liệu, câu gõ tự do: mô hình viết câu, trả kết quả hay lời từ chối kèm mô hình và số lượt" \
    "$(tail -1 <<<"$reply") $(sed '$d' <<<"$reply" | jq -r '[(.outcome | IN("data", "refused")), .model != null,
      (.attempts | IN(1, 2))] | all')" "200 true"
  check "Nhật ký câu hỏi: câu gõ tự do có một dòng kèm mô hình và số lượt" "$(free_row)" \
    '[["xa-a","ask-routed-example",true,true,true]]'
else
  check "Trợ lý dữ liệu, câu gõ tự do: mô hình chưa bật thì 503 dạng JSON chỉ cách bật" \
    "$(tail -1 <<<"$reply") $(sed '$d' <<<"$reply" | jq -r '.error | contains("make ai-up")')" "503 true"
  check "Nhật ký câu hỏi: câu gõ tự do lỗi vì chưa có mô hình vẫn có một dòng kèm mô hình đã cấu hình" "$(free_row)" \
    '[["xa-a","ask-routed-example",true,null,false]]'
fi

# Bản nháp cấu hình gói (ADR 0071): chỉ quản trị đơn vị gọi được, đầu vào sai bị chặn trước mô hình và không vào
# nhật ký; lần soạn lỗi vì chưa có mô hình có một dòng nhật ký, chỉ quản trị cùng đơn vị đọc được. Khi có mô hình,
# smoke không gọi soạn bản nháp: với Ollama tại chỗ một bản nháp vượt hạn chờ (số đo ở ADR 0071); bước kiểm bản
# nháp có `make test`. Token riêng vì giới hạn tần suất tính theo token.
# draft_ask NHU_CẦU TOKEN: in thân phản hồi rồi mã HTTP ở dòng cuối.
draft_ask() {
  jq -nc --arg need "$1" '{need: $need}' |
    curl -s -w '\n%{http_code}' -X POST "$base/v1/assistant/package-drafts" -H "Authorization: Bearer $2" \
      -H 'Content-Type: application/json' -d @-
}
draft_need="Kiểm thử smoke bản nháp $(date +%s)-$RANDOM: cần một danh sách đối tượng có mã, tên, trạng thái."
# draft_rows TOKEN: dòng nhật ký của nhu cầu trên mà token đó đọc được.
draft_rows() {
  jq -nc --arg need "$draft_need" '{query: "query($n: String!) { platform_assistant_package_drafts(
    where: {need: {_eq: $n}}) { tenant_id outcome model attempts } }", variables: {n: $need}}' |
    curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $1" -H 'X-Hasura-Role: tenant_admin' \
      -H 'Content-Type: application/json' -d @- |
    jq -c '[.data.platform_assistant_package_drafts[] | [.tenant_id, .outcome, .model != null, .attempts]]'
}
draft_admin=$(token admin.a)
check "Bản nháp cấu hình gói: người không phải quản trị đơn vị nhận 403" \
  "$(draft_ask "$draft_need" "$(token user.a)" | tail -1)" 403
check "Bản nháp cấu hình gói: quản trị đơn vị gửi nhu cầu trống là 400" "$(draft_ask "  " "$draft_admin" | tail -1)" 400
check "Nhật ký bản nháp: yêu cầu bị chặn trước mô hình không có dòng nào" "$(draft_rows "$(token admin.a)")" '[]'
if [[ $model_ready == no ]]; then
  reply=$(draft_ask "$draft_need" "$draft_admin")
  check "Bản nháp cấu hình gói: mô hình chưa bật thì 503 dạng JSON chỉ cách bật" \
    "$(tail -1 <<<"$reply") $(sed '$d' <<<"$reply" | jq -r '.error | contains("make ai-up")')" "503 true"
  check "Nhật ký bản nháp: lần soạn lỗi vì chưa có mô hình có một dòng kèm mô hình đã cấu hình" \
    "$(draft_rows "$(token admin.a)")" '[["xa-a","failed",true,null]]'
  check "Nhật ký bản nháp: quản trị xã B không đọc được dòng của xã A" "$(draft_rows "$(token admin.b)")" '[]'
fi

# Quyền Hasura đang chạy phải khớp tệp khai báo (core/hasura/, platform/schema/hasura/); ai sửa tay trên trang quản
# trị thì báo ở đây. Quyền hay quan hệ sai thì `make seed` đưa về đúng; bảng đăng ký thừa thì thông báo chỉ cách gỡ.
if uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/hasura-metadata.py check; then
  status=khớp
else
  status=lệch
fi
check "Quyền Hasura khớp tệp khai báo" "$status" khớp

# Token thật do Keycloak cấp phải khớp hợp đồng mà các tầng dựa vào.
claims_file=$(mktemp)
trap 'rm -f "$claims_file"' EXIT
# Đăng nhập hai bước của người duyệt (ADR 0011). Chỉ thử sai một lần mỗi tài khoản: Keycloak khóa tạm tài khoản khi
# hai lần sai cách nhau dưới một giây.
error=$(curl -s "$base/auth/realms/mortise/protocol/openid-connect/token" -d grant_type=password \
  -d client_id=mortise-test -d username=manager.b -d "password=$DEMO_USER_PASSWORD" | jq -r .error)
check "Người duyệt chỉ có mật khẩu, thiếu mã OTP, không lấy được token" "$error" invalid_grant
manager_a=$(token manager.a "$(otp manager.a)")
check "Người duyệt có mã OTP lấy được token ghi đã nhập OTP" "$(claims "$manager_a" | jq -c '.amr | sort')" \
  '["otp","pwd"]'
user_a=$(token user.a)
check "Người dùng thường của tenant không có chính sách OTP vẫn đăng nhập bằng mật khẩu" \
  "$(claims "$user_a" | jq -c .amr)" '["pwd"]'
# Chính sách đăng nhập theo tenant (ADR 0040): không tenant demo nào bắt mọi tài khoản nhập OTP, nên bài đặt tạm chính
# sách đó cho xa-b rồi trả về mặc định ngay, cả khi bài dừng giữa chừng (trap). user.b không có vai trò nào thêm, chỉ
# có khóa OTP demo do `make seed` gắn (ADR 0116), nên đổi chính sách là đổi cách user.b đăng nhập. Lấy token chỉ có mật
# khẩu sau khi trả lại nên cũng kiểm việc trả lại. Chỉ thử sai một lần, như ở trên.
trap 'rm -f "$claims_file"; scripts/tenant-login.sh xa-b default >/dev/null' EXIT
scripts/tenant-login.sh xa-b otp >/dev/null
error=$(curl -s "$base/auth/realms/mortise/protocol/openid-connect/token" -d grant_type=password \
  -d client_id=mortise-test -d username=user.b -d "password=$DEMO_USER_PASSWORD" | jq -r .error)
check "Tenant bắt buộc OTP: người dùng thường thiếu mã OTP không lấy được token" "$error" invalid_grant
check "Tenant bắt buộc OTP: người dùng thường có mã OTP lấy được token ghi đã nhập OTP" \
  "$(claims "$(token user.b "$(otp user.b)")" | jq -c '.amr | sort')" '["otp","pwd"]'
scripts/tenant-login.sh xa-b default >/dev/null
trap 'rm -f "$claims_file"' EXIT
check "Tenant về chính sách mặc định: người dùng thường đăng nhập bằng mật khẩu" \
  "$(claims "$(token user.b)" | jq -c .amr)" '["pwd"]'
claims "$manager_a" > "$claims_file"
if scripts/contracts.sh token "$claims_file"; then status=ok; else status=lệch; fi
check "Token khớp contracts/token-claims.schema.json" "$status" ok

# Passkey (ADR 0042): curl không làm được WebAuthn, đăng nhập thật bằng Passkey nằm ở `make e2e`. Ở đây chỉ kiểm cấu
# hình realm qua API quản trị: thứ tự các bước (gate Passkey và OTP sau yếu tố đầu, nên Passkey không bỏ qua được OTP),
# amr của bước Passkey, chính sách của realm và tenant nào được bật.
kc() { docker compose exec -T keycloak /opt/keycloak/bin/kcadm.sh "$@" </dev/null; }
kc config credentials --server http://localhost:8080/auth --realm master \
  --user admin --password "$KEYCLOAK_ADMIN_PASSWORD" >/dev/null 2>&1
# Thương hiệu theo bản cài (ADR 0058): trang đăng nhập mang tên org của thư mục thương hiệu, và
# nhóm mẫu của lõi lên menu hay không theo MORTISE_SAMPLE_MENU; mục mẫu luôn còn để các bài dưới dùng.
check "Trang đăng nhập mang tên org của thương hiệu bản cài (bản ghi trên giao diện, không có thì tệp)" \
  "$(kc get realms/mortise --fields displayName | jq -r .displayName)" "$(jq -r .name "$effective_brand")"
rm -f "$effective_brand"
# Tài khoản tạo trên giao diện chỉ có tên: hồ sơ của realm không được đòi email hay họ, kẻo lần đăng nhập đầu bị chặn.
check "Hồ sơ tài khoản chỉ bắt buộc tên, không đòi email hay họ" \
  "$(kc get users/profile -r mortise | jq -r '[.attributes[] | select(.required) | .name] | join(" ")')" "firstName"
check "Mục mẫu của lõi còn đủ, lên menu theo MORTISE_SAMPLE_MENU" \
  "$(docker compose exec -T postgres psql -qAtX -U postgres -d mortise -c "SELECT count(*) || ' ' ||
    coalesce(bool_and(on_menu)::text, '-') FROM platform.menu_items WHERE app = 'core' AND tenant_id = 'xa-a'")" \
  "1 $([[ "${MORTISE_SAMPLE_MENU:-shown}" == hidden ]] && echo false || echo true)"
forms=$(kc get "authentication/flows/browser-mfa%20forms/executions" -r mortise)
check "Luồng trình duyệt: mật khẩu hay Passkey, rồi chặn Passkey chưa cho phép, rồi OTP theo otp_required" \
  "$(jq -c '[.[] | select(.requirement != "DISABLED") | [.level, (.providerId // .displayName), .requirement]]' \
    <<<"$forms")" \
  '[[0,"browser-mfa first factor","REQUIRED"],[1,"auth-username-password-form","ALTERNATIVE"],'\
'[1,"webauthn-authenticator-passwordless","ALTERNATIVE"],[0,"browser-mfa passkey policy","CONDITIONAL"],'\
'[1,"conditional-credential","REQUIRED"],[1,"conditional-user-role","REQUIRED"],'\
'[1,"deny-access-authenticator","REQUIRED"],[0,"browser-mfa approver otp","CONDITIONAL"],'\
'[1,"conditional-user-role","REQUIRED"],[1,"auth-otp-form","REQUIRED"]]'
config=$(jq -r '.[] | select(.providerId == "webauthn-authenticator-passwordless") | .authenticationConfig' <<<"$forms")
# API quản trị của Keycloak che giá trị cấu hình (trả "**********"), nên smoke chỉ kiểm bước Passkey gắn đúng cấu hình
# amr-hwk; giá trị hwk trong token do make e2e (passkey.spec.ts) kiểm.
check "Bước Passkey gắn cấu hình amr-hwk" \
  "$(kc get "authentication/config/$config" -r mortise | jq -r '.alias')" amr-hwk
check "Ô mật khẩu không tự nhận Passkey; Passkey lưu trên thiết bị, phải xác minh người dùng" \
  "$(kc get realms/mortise | jq -c '[.webAuthnPolicyPasswordlessPasskeysEnabled,
    .webAuthnPolicyPasswordlessResidentKey, .webAuthnPolicyPasswordlessUserVerificationRequirement]')" \
  '[false,"required","required"]'
web_client=$(kc get clients -r mortise -q clientId=mortise-web --fields id --format csv --noquotes)
passkey_of() {
  local group
  group=$(kc get groups -r mortise -q "search=$1" --fields id,name --format csv --noquotes |
    awk -F, -v n="$1" '$2==n{print $1}')
  kc get "groups/$group/role-mappings/clients/$web_client" -r mortise 2>/dev/null |
    jq -r 'any(.[]; .name == "passkey_allowed")'
}
check "Chỉ tenant demo xa-b bật Passkey, xa-a không" "$(passkey_of xa-b) $(passkey_of xa-a)" "true false"

# Trang "Đăng nhập" (ADR 0079): chỉ quản trị org đổi được cách đăng nhập, chỉ cho đơn vị trong org của mình. Lệnh bị từ
# chối gửi đúng chính sách mà seed đã đặt cho đơn vị, nên lỡ kiểm quyền hỏng thì cũng không đổi gì.
login_post() {
  curl -s -o /dev/null -w '%{http_code}' -X POST -H "Authorization: Bearer $1" -H 'Content-Type: application/json' \
    -d "$3" "$base/v1/workflow/login-policies/$2"
}
admin_tinh_login=$(token admin.tinh)
check "Quản trị org đọc được cách đăng nhập của các đơn vị trong org" \
  "$(curl -fsS -H "Authorization: Bearer $admin_tinh_login" "$base/v1/workflow/login-policies" |
    jq -c '[.units[].tenant] | sort')" '["tinh-mau","xa-a","xa-b"]'
check "Người không phải quản trị org nhận 403 khi đổi cách đăng nhập" \
  "$(login_post "$user_a" xa-a '{"otp":"approvers","passkey":false}') \
$(login_post "$(token admin.a)" xa-a '{"otp":"approvers","passkey":false}')" "403 403"
# Bản cài demo chỉ có một org, nên đơn vị ngoài org ở đây là mã không có: workflow-api trả cùng một lời 403 cho đơn vị
# của org khác và đơn vị không có (test_login_policy.py kiểm cả hai).
check "Quản trị Tỉnh Thanh Lam đổi cách đăng nhập của đơn vị ngoài org nhận 403" \
  "$(login_post "$admin_tinh_login" khong-co '{"otp":"all","passkey":false}')" 403

# Flowable chỉ chứa quy trình deploy theo tenant. Hỏi thẳng Flowable ở cổng chỉ mở trong máy
# chủ, vì workflow-api không cho thấy quy trình ngoài tenant của người gọi.
stray=$(curl -fsS -u "rest-admin:$FLOWABLE_ADMIN_PASSWORD" \
  "http://127.0.0.1:${FLOWABLE_PORT:-8083}/flowable-rest/service/repository/process-definitions?size=1000" |
  jq -r '[.data[] | select((.tenantId // "") == "") | .key] | join(",")')
check "Flowable không có quy trình nào ngoài các tenant" "$stray" ""

# Quy trình (Flowable sau workflow-api).
wf="$base/v1/workflow"
user_b=$(token user.b)
# Người duyệt của tenant khác: cùng vai trò manager, nên không thấy task chỉ có thể vì cách ly tenant.
manager_b=$(token manager.b "$(otp manager.b)")

# api METHOD TOKEN PATH [JSON]: in "mã trạng thái<TAB>thân phản hồi".
api() {
  curl -s -X "$1" -H "Authorization: Bearer $2" -H 'Content-Type: application/json' \
    ${4:+-d "$4"} -w '\t%{http_code}' "$wf$3" | awk -F'\t' '{print $NF "\t" $1}'
}

status=$(curl -s -o /dev/null -w '%{http_code}' "$wf/tasks")
check "API quy trình không token bị chặn tại cổng" "$status" 401
# Dạng thân lỗi: "ErrorBody" khi đúng hợp đồng của workflow-api (contracts/workflow-api.openapi.json).
error_shape() {
  jq -r 'if type == "object" and keys == ["error"] then "ErrorBody" else "khác" end' <<<"$1" 2>/dev/null ||
    echo "không phải JSON"
}
# Lỗi 401 của cổng có cùng dạng ErrorBody với lỗi của workflow-api, để giao diện đọc được lý do và biết phải đăng
# nhập lại.
for path in /v1/workflow/tasks /v1/graphql; do
  response=$(curl -s -X POST -w '\n%{http_code}' "$base$path")
  status=${response##*$'\n'} body=${response%$'\n'*}
  check "Lỗi 401 của $path là JSON theo hợp đồng" "$status $(error_shape "$body")" "401 ErrorBody"
done

# Websocket cho GraphQL subscription (ADR 0073): cổng nâng cấp kết nối cho Hasura mà không đòi header token (trình
# duyệt không gửi được), Hasura đòi token trong connection_init. GET thường vẫn bị chặn tại cổng như POST.
check "GET /v1/graphql không token, không websocket, bị chặn tại cổng" \
  "$(curl -s -o /dev/null -w '%{http_code}' "$base/v1/graphql")" 401
# --http1.1: sau một proxy HTTPS, curl tự chọn HTTP/2, mà HTTP/2 không có kiểu nâng cấp này nên cổng trả 401; trình
# duyệt mở websocket bằng HTTP/1.1.
ws_status=$(curl --http1.1 -s -o /dev/null -w '%{http_code}' --max-time 3 "$base/v1/graphql" -H 'Connection: Upgrade' \
  -H 'Upgrade: websocket' -H 'Sec-WebSocket-Version: 13' -H "Sec-WebSocket-Key: $(openssl rand -base64 16)" \
  -H 'Sec-WebSocket-Protocol: graphql-transport-ws' || true)
check "Cổng nâng cấp websocket tới Hasura cho subscription" "$ws_status" 101

IFS=$'\t' read -r status body < <(api POST "$user_a" /processes/core-approval/instances \
  '{"variables":{"title":"Kiểm thử đầu-cuối"}}')
check "user.a khởi tạo quy trình duyệt" "$status" 201
instance=$(jq -r .id <<<"$body")

task_of() { api GET "$1" /tasks | cut -f2 | jq -r --arg p "$instance" '.[] | select(.processInstanceId == $p) | .id'; }
# Xóa quy trình thử thẳng ở Flowable trong máy chủ (workflow-api không có lệnh hủy). Dùng cho hồ sơ mà bài kiểm không
# đóng được hay không cần đóng, để bảng việc demo của người duyệt không tích hồ sơ do smoke để lại.
drop_instance() {
  curl -fsS -o /dev/null -X DELETE -u "rest-admin:$FLOWABLE_ADMIN_PASSWORD" \
    "http://127.0.0.1:${FLOWABLE_PORT:-8083}/flowable-rest/service/runtime/process-instances/$1"
}

check "manager.b (tenant khác, cùng vai trò) không thấy task" "$(task_of "$manager_b")" ""
task=$(task_of "$manager_a")
check "manager.a thấy task cần duyệt" "$([[ -n "$task" ]] && echo yes)" yes
fields=$(api GET "$manager_a" /tasks | cut -f2 \
  | jq -r --arg t "$task" '.[] | select(.id == $t) | "\(.process) \(.step) \(.due != null)"')
check "Task cho biết quy trình, bước và hạn" "$fields" "core-approval review true"

IFS=$'\t' read -r status _ < <(api POST "$user_a" "/tasks/$task/complete" '{"variables":{"approved":true}}')
check "user.a (không có vai trò manager) không duyệt được" "$status" 403

IFS=$'\t' read -r status _ < <(api POST "$user_b" "/tasks/$task/complete" '{"variables":{"approved":true}}')
check "user.b (tenant khác) không duyệt được" "$status" 404

IFS=$'\t' read -r status _ < <(api POST "$manager_a" "/tasks/$task/complete" '{"variables":{"approved":true}}')
check "manager.a duyệt yêu cầu" "$status" 204

IFS=$'\t' read -r status body < <(api GET "$user_a" "/instances/$instance")
check "Quy trình kết thúc ở nhánh đã duyệt" "$(jq -r '.outcome' <<<"$body")" approved

IFS=$'\t' read -r _ body < <(api POST "$manager_a" /processes/core-approval/instances \
  '{"variables":{"title":"Tự gửi tự duyệt"}}')
instance=$(jq -r .id <<<"$body")
IFS=$'\t' read -r status body < <(api POST "$manager_a" "/tasks/$(task_of "$manager_a")/complete" \
  '{"variables":{"approved":true}}')
check "Người gửi không tự duyệt được hồ sơ của mình" "$status" 403
# Xã không còn người duyệt nào khác manager.a nên hồ sơ này không bao giờ đóng.
drop_instance "$instance"

IFS=$'\t' read -r status _ < <(api POST "$user_a" /processes/core-approval/instances \
  '{"variables":{"initiator":"gia-mao"}}')
check "Không ghi đè được biến dành riêng của lõi" "$status" 400

# Cổng sau bước duyệt đọc approved, nên người lập không đặt sẵn được biến này (ADR 0025): người duyệt hoàn thành
# mà không gửi approved thì không thành đã duyệt.
IFS=$'\t' read -r status _ < <(api POST "$user_a" /processes/core-approval/instances \
  '{"variables":{"title":"Đặt sẵn quyết định","approved":true}}')
check "Người lập không đặt sẵn được biến quyết định của bước duyệt" "$status" 400

# Trường của bước (ADR 0031): mỗi userTask khai trường nó ghi bằng formProperty. Người lập không gửi được trường của
# bước nào; người làm một bước không gửi được trường của bước khác. core-handoff có hai bước nối tiếp: `prepare`
# (vai trò user) ghi `note`, `confirm` (manager) ghi `confirmed`.
IFS=$'\t' read -r status body < <(api POST "$user_a" /processes/core-approval/instances \
  '{"variables":{"title":"Đặt sẵn ý kiến","comment":"Đồng ý"}}')
check "Người lập không gửi được trường của bước duyệt (comment)" \
  "$status $(jq -r '.error | test("comment")' <<<"$body")" "400 true"
IFS=$'\t' read -r _ body < <(api POST "$user_a" /processes/core-handoff/instances \
  '{"variables":{"title":"Kiểm thử trường của bước"}}')
instance=$(jq -r .id <<<"$body")
IFS=$'\t' read -r status _ < <(api POST "$user_a" "/tasks/$(task_of "$user_a")/complete" \
  '{"variables":{"note":"Đã chuẩn bị","confirmed":true}}')
check "Người làm bước chuẩn bị không gửi được trường của bước xác nhận" "$status" 400
IFS=$'\t' read -r status _ < <(api POST "$user_a" "/tasks/$(task_of "$user_a")/complete" \
  '{"variables":{"note":"Đã chuẩn bị"}}')
check "Người làm bước chuẩn bị gửi được trường của chính bước đó" "$status" 204
IFS=$'\t' read -r status _ < <(api POST "$manager_a" "/tasks/$(task_of "$manager_a")/complete" \
  '{"variables":{"confirmed":true,"note":"Sửa ghi chú"}}')
check "Người xác nhận không sửa được ghi chú của bước chuẩn bị" "$status" 400
IFS=$'\t' read -r status _ < <(api POST "$manager_a" "/tasks/$(task_of "$manager_a")/complete" \
  '{"variables":{"confirmed":true}}')
check "Người xác nhận hoàn thành bước của mình" "$status" 204
IFS=$'\t' read -r _ body < <(api GET "$user_a" "/instances/$instance")
check "Quy trình hai bước kết thúc" "$(jq -r .outcome <<<"$body")" "done"

# Thông báo trong ứng dụng (ADR 0073): workflow-api ghi một dòng cho mỗi người nhận, Hasura chỉ cho người nhận đọc và
# đánh dấu đã đọc. Lần quét chạy ngay sau khi lập hồ sơ hay hoàn thành bước, nên chờ tối đa 30 giây là đủ.
admin_a_early=$(token admin.a)
notices() { # TOKEN HỒ_SƠ: dòng thông báo của hồ sơ mà người giữ token đọc được
  curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $1" -H 'Content-Type: application/json' \
    -d "$(jq -nc --arg c "$2" '{query: "query ($c: String!) { core_notifications(where: {case_id: {_eq: $c}}) { id kind title task_id read_at } }", variables: {c: $c}}')" |
    jq -c '.data.core_notifications // .errors'
}
until_notice() { # TOKEN HỒ_SƠ LOẠI: số dòng loại đó, chờ tới khi có hay hết 30 giây
  local found=0
  for _ in $(seq 30); do
    found=$(notices "$1" "$2" | jq --arg k "$3" '[.[] | select(.kind == $k)] | length')
    [[ "$found" != 0 ]] && break
    sleep 1
  done
  echo "$found"
}
mark_read() { # TOKEN MÃ: số dòng được đánh dấu đã đọc (0 nếu không phải của người giữ token)
  curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $1" -H 'Content-Type: application/json' \
    -d "$(jq -nc --arg id "$2" '{query: "mutation ($id: uuid!) { update_core_notifications(where: {id: {_eq: $id}}, _set: {read_at: \"2000-01-01T00:00:00Z\"}) { affected_rows } }", variables: {id: $id}}')" |
    jq -r '.data.update_core_notifications.affected_rows // .errors[0].message'
}

IFS=$'\t' read -r _ body < <(api POST "$user_a" /processes/core-approval/instances \
  '{"variables":{"title":"Kiểm thử thông báo"}}')
instance=$(jq -r .id <<<"$body")
check "Người duyệt xã Thanh Đông nhận thông báo việc mới" "$(until_notice "$manager_a" "$instance" task)" 1
task=$(task_of "$manager_a")
notice=$(notices "$manager_a" "$instance" | jq -c '.[] | select(.kind == "task")')
check "Thông báo trỏ đúng việc, câu mặc định theo tên bước" \
  "$(jq -r '"\(.task_id == $t) \(.title)"' --arg t "$task" <<<"$notice")" "true Việc mới: Duyệt yêu cầu"
notice_id=$(jq -r .id <<<"$notice")
check "Người lập không nhận thông báo cho bước đầu do mình vừa gửi" "$(notices "$user_a" "$instance")" "[]"
check "Người khác cùng xã không đọc được thông báo của người duyệt" "$(notices "$admin_a_early" "$instance")" "[]"
check "Người duyệt xã Thanh Tây không đọc được thông báo của xã Thanh Đông" "$(notices "$manager_b" "$instance")" "[]"
check "Người khác cùng xã không đánh dấu được thông báo của người duyệt" "$(mark_read "$user_a" "$notice_id")" 0
check "Tenant khác không đánh dấu được thông báo của xã Thanh Đông" "$(mark_read "$manager_b" "$notice_id")" 0
check "Người nhận đánh dấu được đã đọc" "$(mark_read "$manager_a" "$notice_id")" 1
check "Thời điểm đọc là giờ máy chủ, không phải giá trị trình duyệt gửi" \
  "$(notices "$manager_a" "$instance" | jq -r '.[0].read_at | startswith("2000")')" false

api POST "$manager_a" "/tasks/$task/complete" \
  '{"variables":{"approved":true,"comment":"Ý kiến kín của người duyệt"}}' >/dev/null
check "Người lập nhận thông báo hồ sơ kết thúc" "$(until_notice "$user_a" "$instance" ended)" 1
ended=$(notices "$user_a" "$instance")
check "Thông báo kết thúc chỉ có kết quả, không có ý kiến hay người duyệt" \
  "$(jq -r '[.[0].title, (tostring | test("Ý kiến|manager"))] | join(" ")' <<<"$ended")" \
  "Hồ sơ của bạn đã kết thúc: Đã duyệt false"
# Đã qua ít nhất hai lần quét (sau khi lập và sau khi duyệt): quét lại không thêm dòng trùng.
check "Người duyệt nhận đúng một thông báo cho việc đó" \
  "$(notices "$manager_a" "$instance" | jq '[.[] | select(.kind == "task")] | length')" 1

# Hồ sơ sang bước sau: người lập nhận tên bước mới, không biết ai đã làm bước trước. core-handoff: bước chuẩn bị của
# vai trò user (người lập tự làm), rồi bước xác nhận của manager.
IFS=$'\t' read -r _ body < <(api POST "$user_a" /processes/core-handoff/instances \
  '{"variables":{"title":"Kiểm thử thông báo đổi bước"}}')
instance=$(jq -r .id <<<"$body")
api POST "$user_a" "/tasks/$(task_of "$user_a")/complete" '{"variables":{"note":"Đã chuẩn bị"}}' >/dev/null
check "Người lập nhận thông báo hồ sơ sang bước mới" "$(until_notice "$user_a" "$instance" step)" 1
check "Thông báo đổi bước chỉ có tên bước" \
  "$(notices "$user_a" "$instance" | jq -r '.[] | select(.kind == "step") | .title')" \
  "Hồ sơ của bạn đã sang bước: Xác nhận"
drop_instance "$instance"

# Thông báo qua email (ADR 0085): chỉ kiểm khi hộp thư demo Mailpit (profile mail, `make mail-up`) đang chạy và .env
# trỏ SMTP_HOST tới nó. Đếm thư theo liên kết tới đúng thông báo, vì hộp thư còn thư của lần chạy trước.
mailpit="http://127.0.0.1:${MAILPIT_PORT:-8025}"
if [[ "${SMTP_HOST:-}" == mailpit ]] &&
  docker compose --profile mail ps --status running --services 2>/dev/null | grep -qx mailpit; then
  check "Người duyệt bật nhận email, địa chỉ lấy từ token" \
    "$(api PUT "$manager_a" /notification-settings '{"email":true}' | cut -f1)" 204
  IFS=$'\t' read -r _ body < <(api POST "$user_a" /processes/core-approval/instances \
    '{"variables":{"title":"Kiểm thử email nội dung kín"}}')
  instance=$(jq -r .id <<<"$body")
  until_notice "$manager_a" "$instance" task >/dev/null
  notice_id=$(notices "$manager_a" "$instance" | jq -r '.[] | select(.kind == "task") | .id')
  mails_for_notice() { # in "số thư<TAB>tiêu đề<TAB>có chép tên hồ sơ"
    curl -fsS "$mailpit/api/v1/search?query=to:manager.a@demo.invalid&limit=50" | jq -r '.messages[].ID' |
      while read -r id; do curl -fsS "$mailpit/api/v1/message/$id"; done |
      jq -rs --arg n "/notices/$notice_id" \
        'map(select(.Text | contains($n))) | "\(length)\t\(.[0].Subject)\t\(any(.Text | contains("nội dung kín")))"'
  }
  mail=""
  for _ in $(seq 60); do
    mail=$(mails_for_notice)
    [[ "$mail" == 0$'\t'* ]] || break
    sleep 1
  done
  check "Việc mới cho manager.a sinh đúng một email trong Mailpit, chỉ có câu và liên kết" \
    "$mail" $'1\tViệc mới: Duyệt yêu cầu\tfalse'
  drop_instance "$instance"
else
  echo "SKIP  Email thông báo: chưa chạy \`make mail-up\` với SMTP_HOST=mailpit trong .env"
fi

# Bấm gửi hai lần gần như cùng lúc với cùng Idempotency-Key: chỉ một quy trình được tạo.
idempotency_key=$(openssl rand -hex 16)
start_once() {
  curl -s -X POST -H "Authorization: Bearer $1" -H 'Content-Type: application/json' \
    -H "Idempotency-Key: $idempotency_key" -d '{"variables":{"title":"Bấm gửi hai lần"}}' \
    "$wf/processes/core-approval/instances" | jq -r .id
}
first=$(mktemp) second=$(mktemp)
start_once "$user_a" > "$first" & start_once "$user_a" > "$second" & wait
created=$(cat "$first")
same=$([[ "$created" =~ ^[0-9a-f-]+$ && "$created" == "$(cat "$second")" ]] && echo yes)
rm -f "$first" "$second"
check "Gửi đồng thời cùng Idempotency-Key trả cùng một quy trình" "$same" yes
check "Gửi lại sau đó với cùng mã vẫn trả quy trình cũ" "$(start_once "$user_a")" "$created"
other=$(start_once "$manager_a")
check "Người khác dùng trùng mã được quy trình của riêng mình" \
  "$([[ "$other" =~ ^[0-9a-f-]+$ && "$other" != "$created" ]] && echo yes)" yes
for started in "$created" "$other"; do
  if [[ "$started" =~ ^[0-9a-f-]+$ ]]; then drop_instance "$started"; fi
done

# Tài khoản dịch vụ (ADR 0017): mở quy trình thay cho tenant ghi ở header, ngoài ra không làm được gì.
token_url="$base/auth/realms/mortise/protocol/openid-connect/token"
service=$(curl -fsS "$token_url" -d grant_type=client_credentials -d client_id=mortise-iot-bridge \
  -d "client_secret=$IOT_BRIDGE_CLIENT_SECRET" | jq -r .access_token)
claims "$service" > "$claims_file"
if scripts/contracts.sh service-token "$claims_file"; then status=ok; else status=lệch; fi
check "Token dịch vụ khớp contracts/service-token-claims.schema.json" "$status" ok
error=$(curl -s "$token_url" -d grant_type=password -d client_id=mortise-iot-bridge \
  -d "client_secret=$IOT_BRIDGE_CLIENT_SECRET" -d username=user.a -d "password=$DEMO_USER_PASSWORD" | jq -r .error)
check "Người dùng không lấy được token mang client dịch vụ, kể cả có secret" "$error" unauthorized_client

# service_start TENANT: id quy trình dịch vụ mở, hoặc mã trạng thái nếu không mở được; cùng một mã chống trùng cho
# cả bài.
service_key="smoke-$(openssl rand -hex 8)"
service_start() {
  curl -s -X POST -H "Authorization: Bearer $service" ${1:+-H "X-Mortise-Tenant: $1"} \
    -H "Idempotency-Key: $service_key" -H 'Content-Type: application/json' \
    -d '{"variables":{"title":"Hồ sơ do dịch vụ mở"}}' -w '\n%{http_code}' "$wf/processes/core-approval/instances" |
    jq -Rrs 'split("\n") | if .[1] == "201" then (.[0] | fromjson | .id) else .[1] end'
}
task_in() { api GET "$1" /tasks | cut -f2 | jq -r --arg p "$2" '.[] | select(.processInstanceId == $p) | .id'; }

opened=$(service_start xa-a)
check "Dịch vụ mở quy trình cho tenant ghi ở header" "$([[ "$opened" =~ ^[0-9a-f-]+$ ]] && echo yes)" yes
check "manager.a thấy việc do dịch vụ mở" "$([[ -n "$(task_in "$manager_a" "$opened")" ]] && echo yes)" yes
check "manager.b (tenant khác) không thấy việc đó" "$(task_in "$manager_b" "$opened")" ""
check "Cùng mã khi quy trình còn mở: không mở thêm" "$(service_start xa-a)" "$opened"
IFS=$'\t' read -r status _ < <(api POST "$manager_a" "/tasks/$(task_in "$manager_a" "$opened")/complete" \
  '{"variables":{"approved":false}}')
check "manager.a xử lý việc do dịch vụ mở" "$status" 204
reopened=$(service_start xa-a)
check "Cùng mã sau khi quy trình đã kết thúc: mở quy trình mới" \
  "$([[ "$reopened" =~ ^[0-9a-f-]+$ && "$reopened" != "$opened" ]] && echo yes)" yes
# Dọn: để bảng việc demo không tích việc do smoke để lại.
api POST "$manager_a" "/tasks/$(task_in "$manager_a" "$reopened")/complete" '{"variables":{"approved":false}}' >/dev/null

check "Dịch vụ thiếu X-Mortise-Tenant bị từ chối" "$(service_start "")" 400
for path in /tasks "/instances/$opened" /cases "/cases/$opened" /processes/core-approval/counts; do
  status=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $service" -H 'X-Mortise-Tenant: xa-a' \
    "$wf$path")
  check "Dịch vụ chỉ được mở quy trình, không đọc được ${path/$opened/<id>}" "$status" 403
done
status=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "Authorization: Bearer $user_a" -H 'X-Mortise-Tenant: xa-b' \
  -H 'Content-Type: application/json' "$wf/processes/core-approval/instances")
check "Người dùng gửi X-Mortise-Tenant bị từ chối" "$status" 400
rows=$(curl -s -X POST -H "Authorization: Bearer $service" -H 'Content-Type: application/json' -d "$query" \
  "$base/v1/graphql" | jq -r '.data.core_tenants // [] | length')
check "Token dịch vụ không đọc được dữ liệu qua Hasura" "$rows" 0
for path in /v1/files/00000000-0000-0000-0000-000000000000 /v1/context/entities; do
  status=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $service" "$base$path")
  check "Token dịch vụ không có tenant nên bị từ chối ở $path" "$status" 403
done

# Tệp (files-api trước SeaweedFS): tải lên, tải xuống đúng nội dung, cách ly tenant, giới hạn cỡ.
files="$base/v1/files"
sample=$(mktemp)
head -c 4096 /dev/urandom >"$sample"
sample_sha=$(sha256sum <"$sample" | cut -d' ' -f1)
response=$(curl -s -X POST -H "Authorization: Bearer $user_a" -H 'Content-Type: application/pdf' \
  --data-binary @"$sample" -w '\n%{http_code}' "$files?name=Bi%C3%AAn%20b%E1%BA%A3n.pdf")
status=${response##*$'\n'} body=${response%$'\n'*}
check "user.a tải tệp lên" "$status $(jq -r .size <<<"$body")" "201 4096"
file_id=$(jq -r .id <<<"$body")
check "Thông tin tệp giữ tên có dấu và băm đúng" "$(jq -r '.name + " " + .sha256' <<<"$body")" "Biên bản.pdf $sample_sha"
downloaded=$(curl -s -H "Authorization: Bearer $user_a" "$files/$file_id/content" | sha256sum | cut -d' ' -f1)
check "Tải xuống đúng nội dung đã tải lên" "$downloaded" "$sample_sha"
uploader=$(jq -r .uploadedBy <<<"$body")
status=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $user_b" "$files/$file_id/content")
check "user.b (tenant khác) không tải được tệp của tenant A" "$status" 404
status=$(curl -s -o /dev/null -w '%{http_code}' "$files/$file_id")
check "API tệp không token bị chặn tại cổng" "$status" 401
# Vượt giới hạn tần suất (core/apisix/apisix.yaml) thì cổng trả 429 dạng ErrorBody như lỗi 401, không phải trang
# HTML. Token riêng vì cổng đếm theo token: dùng $user_a thì các bước sau bị chặn tới hết phút. Gửi tới khi gặp 429,
# không chép ngưỡng vào đây; quá 200 lần mà chưa bị chặn thì kiểm báo lỗi.
limited=$(token user.a)
for _ in $(seq 1 200); do
  response=$(curl -s -w '\n%{content_type}\n%{http_code}' -H "Authorization: Bearer $limited" \
    "$files/00000000-0000-0000-0000-000000000000")
  status=${response##*$'\n'}
  [[ $status == 429 ]] && break
done
response=${response%$'\n'*}
content_type=${response##*$'\n'} body=${response%$'\n'*}
check "Vượt giới hạn tần suất của API tệp: lỗi 429 là JSON theo hợp đồng" \
  "$status $content_type $(error_shape "$body")" "429 application/json ErrorBody"
# Máy chủ trả 413 rồi đóng kết nối khi curl còn đang gửi, nên curl thoát mã khác 0 dù đã nhận đủ phản hồi.
status=$(head -c $((${FILES_MAX_BYTES:-20971520} + 1)) /dev/zero | curl -s -o /dev/null -w '%{http_code}' -X POST \
  -H "Authorization: Bearer $user_a" --data-binary @- "$files?name=qua-co.bin" || true)
check "Tệp quá giới hạn cỡ bị từ chối" "$status" 413
rm -f "$sample"

# Nhật ký thay đổi (ADR 0009): ghi đúng người làm, chuỗi băm khớp, và sửa lén thì lệnh kiểm chỉ ra đúng chỗ. Các
# lần sửa lén chạy bằng superuser trong giao dịch rồi ROLLBACK, nên không để lại gì.
sql() { docker compose exec -T postgres psql -qAtX -v ON_ERROR_STOP=1 -U postgres -d mortise "$@"; }
logged=$(sql -c "SELECT tenant_id || ' ' || actor FROM core.audit_log
  WHERE table_name = 'core.files' AND op = 'INSERT' AND row_key ->> 'id' = '$file_id'")
check "Nhật ký ghi lần tải tệp với đúng người tải và đơn vị" "$logged" "xa-a $uploader"
status=$(scripts/audit-verify.sh >/dev/null 2>&1 && echo khớp || echo lệch)
check "Chuỗi băm của nhật ký khớp" "$status" khớp
refused=$(sql -c "UPDATE core.audit_log SET actor = 'sua-len' WHERE id = (SELECT min(id) FROM core.audit_log)" 2>&1 |
  grep -c 'không được phép' || true)
check "Nhật ký không cho sửa, kể cả chủ bảng" "$refused" 1
# Tắt trigger trong giao dịch (chỉ superuser làm được) để giả lập người sửa lén rồi kiểm.
tampered=$(sql <<'SQL'
BEGIN;
SET LOCAL session_replication_role = replica;
UPDATE core.audit_log SET after = after || '{"name": "sua-len.pdf"}' WHERE id = (SELECT min(id) FROM core.audit_log);
SELECT problem FROM core.audit_verify() WHERE id = (SELECT min(id) FROM core.audit_log);
ROLLBACK;
SQL
)
check "Sửa lén một dòng: lệnh kiểm chỉ ra đúng dòng" "$tampered" "nội dung dòng này đã bị sửa"
# Hai lần sửa thật (trigger còn bật) tạo hai dòng nhật ký mới, rồi xóa lén dòng đầu trong hai dòng đó.
broken=$(sql <<SQL
BEGIN;
UPDATE core.files SET name = name WHERE id = '$file_id';
UPDATE core.files SET name = name WHERE id = '$file_id';
SET LOCAL session_replication_role = replica;
DELETE FROM core.audit_log WHERE id = (SELECT id FROM core.audit_log ORDER BY id DESC OFFSET 1 LIMIT 1);
SELECT problem FROM core.audit_verify() WHERE id = (SELECT max(id) FROM core.audit_log);
ROLLBACK;
SQL
)
check "Xóa lén một dòng ở giữa: lệnh kiểm chỉ ra chỗ đứt" "$broken" "chuỗi đứt: thiếu hoặc chèn dòng ngay trước dòng này"
status=$(scripts/audit-verify.sh >/dev/null 2>&1 && echo khớp || echo lệch)
check "Sau các lần thử, nhật ký vẫn nguyên vẹn" "$status" khớp

# Trường tùy chỉnh ở mức CSDL (ADR 0059): tenant gốc, định nghĩa, trigger kiểm `custom` trên một bảng thử; tệp chạy
# trong giao dịch rồi ROLLBACK nên không để lại gì. In dòng FAIL của ca đầu tiên sai.
result=$(sql -f - <platform/schema/tests/custom_fields.sql 2>&1 >/dev/null) && status=qua || status=lỗi
check "Trường tùy chỉnh: $(grep -c 'NOTICE:  PASS' <<<"$result" || true) ca kiểm ở CSDL" "$status" qua
[[ "$status" == qua ]] || grep -m1 -E 'FAIL|ERROR' <<<"$result" || true

# Thương hiệu của org (ADR 0108) ở mức CSDL: chỉ tenant gốc, logo tải lên là ảnh sạch của org, có nhật ký; tệp chạy
# trong giao dịch rồi ROLLBACK.
result=$(sql -f - <core/postgres/tests/org_branding.sql 2>&1 >/dev/null) && status=qua || status=lỗi
check "Thương hiệu của org: $(grep -c 'NOTICE:  PASS' <<<"$result" || true) ca kiểm ở CSDL" "$status" qua
[[ "$status" == qua ]] || grep -m1 -E 'FAIL|ERROR' <<<"$result" || true

# Lớp ghi đè cấu hình (ADR 0060): ở mức CSDL (tệp chạy trong giao dịch rồi ROLLBACK), rồi quyền ghi, đọc qua cổng.
result=$(sql -f - <platform/schema/tests/config_overrides.sql 2>&1 >/dev/null) && status=qua || status=lỗi
check "Ghi đè cấu hình: $(grep -c 'NOTICE:  PASS' <<<"$result" || true) ca kiểm ở CSDL" "$status" qua
[[ "$status" == qua ]] || grep -m1 -E 'FAIL|ERROR' <<<"$result" || true
scripts/config-overrides-smoke.sh || fail=1

# Bật, tắt gói (ADR 0065): ở mức CSDL (tệp chạy trong giao dịch rồi ROLLBACK), rồi quyền và menu qua cổng.
result=$(sql -f - <platform/schema/tests/app_states.sql 2>&1 >/dev/null) && status=qua || status=lỗi
check "Bật, tắt gói: $(grep -c 'NOTICE:  PASS' <<<"$result" || true) ca kiểm ở CSDL" "$status" qua
[[ "$status" == qua ]] || grep -m1 -E 'FAIL|ERROR' <<<"$result" || true
scripts/app-states-smoke.sh || fail=1

# Thiết lập lần đầu (ADR 0109): ở mức CSDL (tệp chạy trong giao dịch rồi ROLLBACK, kể cả trên bản cài đang chờ thiết
# lập), rồi qua cổng: ba đường /v1/setup không cần token nhưng chỉ trả open trên bản cài đang chờ; bản cài khác nhận 404
# (không có bước này) hay 410 (đã xong), đường lân cận vẫn 404 và /v1/graphql vẫn 401.
result=$(sql -f - <core/postgres/tests/setup.sql 2>&1 >/dev/null) && status=qua || status=lỗi
check "Thiết lập lần đầu: $(grep -c 'NOTICE:  PASS' <<<"$result" || true) ca kiểm ở CSDL" "$status" qua
[[ "$status" == qua ]] || grep -m1 -E 'FAIL|ERROR' <<<"$result" || true
setup_state=$(sql -c "SELECT core.setup_status()")
case "$setup_state" in
  none) setup_wanted=404 ;;
  done) setup_wanted=410 ;;
  *) setup_wanted=200 ;;
esac
check "Trang thiết lập qua cổng không cần token, đúng trạng thái $setup_state" \
  "$(curl -s -o /dev/null -w '%{http_code}' "$base/v1/setup")" "$setup_wanted"
if [[ "$setup_state" != open ]]; then
  check "Trang thiết lập: nhập mã trên bản cài $setup_state bị từ chối" \
    "$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -d '{"code":"SAI"}' \
      "$base/v1/setup/code")" "$setup_wanted"
fi
check "Đường lạ cạnh /v1/setup không mở thêm gì" \
  "$(curl -s -o /dev/null -w '%{http_code}' "$base/v1/setup/other")" 404
check "Sau khi mở /v1/setup, /v1/graphql không token vẫn bị chặn" \
  "$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -d '{"query":"{__typename}"}' \
    "$base/v1/graphql")" 401

# Danh sách tài khoản demo trên trang đăng nhập (ADR 0113): không token, không được lưu đệm. Bật khi .env có
# MORTISE_DEMO_PIN, hay khi bản cài chỉ chạy trên máy này (URL công khai localhost, cổng bind loopback) thì mở không cần
# mã. Tắt thì gửi mã nào cũng 404; bật thì mã của .env (hay không mã, ở bản cài cục bộ) mở danh sách (mã đúng xóa đếm
# lần sai, nên smoke không đẩy bản demo tới khóa tạm). Danh sách chỉ có tài khoản của org chạy bản cài: user.a (xã con
# của tinh-mau) có mặt khi org là tinh-mau hay chưa khai org, vắng mặt ở bản cài của org khác. Mã OTP demo cho trang
# nhập OTP theo cùng điều kiện: kèm mã PIN đúng, hay bản cài cục bộ không đặt mã, và chỉ cho tài khoản demo còn khóa
# OTP chung (manager.a có, user.a không có khóa OTP nên 404). Smoke không gửi mã sai vì lần sai tính chung cho cả bản
# cài; mã sai và khóa tạm kiểm ở make test (test_demo_accounts.py).
demo_pin="${MORTISE_DEMO_PIN:-}"
demo_local=false
if [[ -z "$demo_pin" && -n "${DEMO_USER_PASSWORD:-}" &&
  "${MORTISE_PUBLIC_URL:-http://localhost:9080}" =~ ^http://(([a-z0-9-]+\.)*localhost|127\.0\.0\.1|\[::1\])(:[0-9]+)?(/|$) &&
  "${MORTISE_BIND:-127.0.0.1}" =~ ^(127\.0\.0\.1|::1|\[::1\]|localhost)$ ]]; then
  demo_local=true
fi
# MORTISE_DEMO_OPEN=on mở danh sách không cần mã cả ở bản cài công khai (cập nhật 2026-12-08 của ADR 0113).
if [[ -z "$demo_pin" && -n "${DEMO_USER_PASSWORD:-}" && "${MORTISE_DEMO_OPEN:-}" == on ]]; then
  demo_local=true
fi
demo_wanted=$([[ -n "$demo_pin" || "$demo_local" == true ]] && echo true || echo false)
demo_core_listed=$([[ -z "${MORTISE_ORG_TENANT:-}" || "$MORTISE_ORG_TENANT" == tinh-mau ]] && echo true || echo false)
check "Danh sách tài khoản demo qua cổng không cần token, bật đúng theo .env" \
  "$(curl -s "$base/v1/demo-accounts" | jq -c '[.enabled, .pin]')" "[$demo_wanted,$([[ -n "$demo_pin" ]] && echo true || echo false)]"
check "Danh sách tài khoản demo không được lưu đệm" \
  "$(curl -s -D - -o /dev/null "$base/v1/demo-accounts" | tr -d '\r' | sed -n 's/^cache-control: //Ip')" no-store
if [[ -n "$demo_pin" ]]; then
  check "Danh sách tài khoản demo: mã PIN của .env mở danh sách, user.a chỉ có khi thuộc org của bản cài" \
    "$(curl -s -H 'Content-Type: application/json' -d "{\"pin\":\"$demo_pin\"}" "$base/v1/demo-accounts" |
      jq -r '[.accounts[].username] | index("user.a") != null')" "$demo_core_listed"
  check "Mã OTP demo: bản cài có mã PIN không trả mã khi thiếu mã PIN" \
    "$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -d '{"username":"manager.a"}' \
      "$base/v1/demo-accounts/otp")" "$([[ -n "${DEMO_OTP_SECRET:-}" ]] && echo 403 || echo 404)"
  if [[ -n "${DEMO_OTP_SECRET:-}" ]]; then
    check "Mã OTP demo: mã PIN của .env mở mã 6 số cho trang nhập OTP của người duyệt demo" \
      "$(curl -s -H 'Content-Type: application/json' -d "{\"pin\":\"$demo_pin\",\"username\":\"manager.a\"}" \
        "$base/v1/demo-accounts/otp" | jq -r '.code | test("^[0-9]{6}$")')" true
    check "Mã OTP demo: tài khoản không có khóa OTP chung không nhận mã, kể cả kèm mã PIN đúng" \
      "$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' \
        -d "{\"pin\":\"$demo_pin\",\"username\":\"user.a\"}" "$base/v1/demo-accounts/otp")" 404
  fi
elif [[ "$demo_local" == true ]]; then
  check "Danh sách tài khoản demo: bản cài chỉ chạy trên máy này mở danh sách không cần mã, kèm tên vai trò" \
    "$(curl -s -H 'Content-Type: application/json' -d '{}' "$base/v1/demo-accounts" |
      jq -r --arg core "$demo_core_listed" \
        '([.accounts[].username] | index("user.a") != null) == ($core == "true") and (.role_labels.user | type) == "string"')" \
    true
  if [[ -n "${DEMO_OTP_SECRET:-}" ]]; then
    check "Mã OTP demo: bản cài chỉ chạy trên máy này trả mã 6 số cho trang nhập OTP của người duyệt demo" \
      "$(curl -s -H 'Content-Type: application/json' -d '{"username":"manager.a"}' "$base/v1/demo-accounts/otp" |
        jq -r '.code | test("^[0-9]{6}$")')" true
  fi
  check "Mã OTP demo: bản cài chỉ chạy trên máy này không trả mã cho tài khoản không có khóa OTP chung" \
    "$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -d '{"username":"user.a"}' \
      "$base/v1/demo-accounts/otp")" 404
fi
if [[ -z "$demo_pin" && "$demo_local" != true ]]; then
  check "Mã OTP demo: bản cài không đặt mã PIN, không chạy riêng trên máy này thì không trả mã" \
    "$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -d '{"username":"manager.a"}' \
      "$base/v1/demo-accounts/otp")" 404
fi
if [[ -z "$demo_pin" && "$demo_local" != true ]]; then
  check "Danh sách tài khoản demo: bản cài không đặt mã PIN thì gửi mã nào cũng 404" \
    "$(curl -s -o /dev/null -w '%{http_code}' -H 'Content-Type: application/json' -d '{"pin":"1234"}' \
      "$base/v1/demo-accounts")" 404
fi

# Nguồn dữ liệu của con số (ADR 0081): chỉ quan hệ của gói đã cài, đang bật, theo đúng catalog; tệp chạy trong giao
# dịch rồi ROLLBACK. Quyền qua cổng kiểm trong smoke của gói facilities-commune (tests/lineage.sh).
result=$(sql -f - <platform/schema/tests/lineage.sql 2>&1 >/dev/null) && status=qua || status=lỗi
check "Nguồn dữ liệu: $(grep -c 'NOTICE:  PASS' <<<"$result" || true) ca kiểm ở CSDL" "$status" qua
[[ "$status" == qua ]] || grep -m1 -E 'FAIL|ERROR' <<<"$result" || true

# Tìm theo nghĩa (ADR 0080): ở mức CSDL với véc-tơ cố định (tệp chạy trong giao dịch rồi ROLLBACK), rồi qua cổng
# bằng token thật: đoạn riêng của xa-a, véc-tơ ghi tay, không cần mô hình. user.b hỏi đúng véc-tơ đó mà không nhận
# gì; user.a nhận đoạn của mình. Dòng thử nằm dưới gói `smoke-search` và bị xóa ngay sau khi hỏi.
result=$(sql -f - <platform/schema/tests/knowledge_search.sql 2>&1 >/dev/null) && status=qua || status=lỗi
check "Tìm theo nghĩa: $(grep -c 'NOTICE:  PASS' <<<"$result" || true) ca kiểm ở CSDL" "$status" qua
[[ "$status" == qua ]] || grep -m1 -E 'FAIL|ERROR' <<<"$result" || true
# Xóa trước khi ghi: lần chạy trước dừng giữa chừng thì dòng thử còn lại.
sql >/dev/null <<'SQL'
DELETE FROM platform.knowledge_documents WHERE app = 'smoke-search';
INSERT INTO platform.knowledge_documents (tenant_id, app, document_id, title, source_url, source_sha256, retrieved)
VALUES ('xa-a', 'smoke-search', 'private', 'Văn bản riêng thử', 'https://example.invalid/', 'x', '2026-11-29');
INSERT INTO platform.knowledge_passages (tenant_id, app, document_id, passage_id, position, label, text)
VALUES ('xa-a', 'smoke-search', 'private', 'secret', 0, 'Điều 1', 'Đoạn riêng của xã A.');
INSERT INTO platform.knowledge_passage_embeddings
    (tenant_id, app, document_id, passage_id, model, model_digest, content_sha256, dimensions, embedding)
VALUES ('xa-a', 'smoke-search', 'private', 'secret', 'smoke-fixed', 'sha256:smoke',
        platform.passage_content_sha256('Điều 1', 'Đoạn riêng của xã A.'), 3, '[0,0,1]');
SQL
# Cùng dạng biến với trợ lý (app/semantic.py): véc-tơ là chuỗi, documents là jsonb.
search_query=$(jq -nc --arg q 'query($v: String!, $d: jsonb!) { platform_search_passages(args: {query_vector: $v,
  model: "smoke-fixed", model_digest: "sha256:smoke", app: "smoke-search", documents: $d, k: 5})
  { tenant_id passage { passage_id } } }' '{query: $q, variables: {v: "[0,0,1]", d: ["private"]}}')
for pair in "user.a [[\"xa-a\",\"secret\"]]" "user.b []"; do
  read -r user wanted <<<"$pair"
  found=$(curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $(token "$user")" \
    -H 'Content-Type: application/json' -d "$search_query" \
    | jq -c '[.data.platform_search_passages[] | [.tenant_id, .passage.passage_id]]') || found="lỗi gọi GraphQL"
  check "Tìm theo nghĩa qua cổng: $user chỉ nhận đoạn của tenant mình" "$found" "$wanted"
done
sql -c "DELETE FROM platform.knowledge_documents WHERE app = 'smoke-search'" >/dev/null

# Quét mã độc (clamav): tệp thử EICAR bị từ chối và không để lại gì trong CSDL hay kho tệp. Chuỗi EICAR ghép
# từ hai nửa lúc chạy để chính tệp này không bị phần mềm diệt virus trên máy người phát triển nhận là nhiễm.
stored() {
  local rows objects
  rows=$(sql -c "SELECT count(*) FROM core.files WHERE tenant_id = 'xa-a'")
  objects=$(docker compose exec -T seaweedfs wget -qO- --header 'Accept: application/json' \
    'http://127.0.0.1:8888/buckets/mortise-files/xa-a/?limit=100000' | jq '.Entries | length')
  echo "$rows $objects"
}
before=$(stored)
# shellcheck disable=SC2016 # "$" là ký tự của chuỗi thử, không phải biến.
eicar='X5O!P%@AP[4\PZX54(P^)7CC)7}$'
# shellcheck disable=SC2016
eicar+='EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*'
response=$(printf '%s' "$eicar" | curl -s -X POST -H "Authorization: Bearer $user_a" \
  -H 'Content-Type: text/plain' --data-binary @- -w '\n%{http_code}' "$files?name=eicar.txt")
status=${response##*$'\n'} body=${response%$'\n'*}
check "Tệp thử EICAR bị từ chối kèm tên mẫu nhận diện" \
  "$status $(jq -r '.error | test("Eicar")' <<<"$body")" "422 true"
check "Tệp bị từ chối không để lại dòng trong core.files hay đối tượng trong kho tệp" "$(stored)" "$before"
# Tệp nén lồng 20 tầng, quá MaxRecursion của clamd: với cấu hình mặc định clamd bỏ qua phần sâu hơn và báo sạch;
# compose.yaml bật AlertExceedsMax nên tệp phải bị từ chối.
response=$(uv run --quiet --no-project python -c '
import io, sys, zipfile
data = b"x"
for level in range(20):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(f"{level}.zip", data)
    data = out.getvalue()
sys.stdout.buffer.write(data)' | curl -s -X POST -H "Authorization: Bearer $user_a" -H 'Content-Type: application/zip' \
  --data-binary @- -w '\n%{http_code}' "$files?name=long-tang.zip")
status=${response##*$'\n'} body=${response%$'\n'*}
check "Tệp nén lồng quá giới hạn quét bị từ chối" \
  "$status $(jq -r '.error | test("Limits.Exceeded")' <<<"$body")" "422 true"
check "Tệp tải lên sau khi quét có trạng thái clean" \
  "$(curl -s -H "Authorization: Bearer $user_a" "$files/$file_id" | jq -r .status)" clean

# Nhận dạng chữ (ADR 0092): chỉ kiểm khi dịch vụ ocr (profile ocr, `make ocr-up`) đang chạy. Ảnh chữ tiếng Việt vẽ bằng
# text2image trong chính container ocr, tải lên như mọi tệp; chữ phải được nhận dạng đúng, và không ai đọc thẳng được.
if docker compose --profile ocr ps --status running --services 2>/dev/null | grep -qx ocr; then
  ocr_phrase="Quyết định phân cấp quản lý chợ cho xã Thanh Đông"
  # shellcheck disable=SC2016 # $1 là đối số của sh trong container, không phải biến của script này.
  response=$(docker compose exec -T ocr sh -c 'cd /tmp && printf "%s\n" "$1" > smoke.txt &&
    text2image --text=smoke.txt --outputbase=smoke --font="Liberation Sans" --fonts_dir=/usr/share/fonts \
      --ptsize=14 >/dev/null 2>&1 && cat smoke.tif && rm -f smoke.txt smoke.tif smoke.box' _ "$ocr_phrase" |
    curl -s -X POST -H "Authorization: Bearer $user_a" -H 'Content-Type: image/tiff' --data-binary @- \
      "$files?name=ocr-smoke.tif")
  ocr_file=$(jq -r '.id // empty' <<<"$response")
  ocr_status=""
  for _ in $(seq 1 30); do
    ocr_status=$(sql -c "SELECT status FROM platform.file_texts WHERE file_id = '${ocr_file:-00000000-0000-0000-0000-000000000000}'")
    [[ -z "$ocr_status" || "$ocr_status" == working ]] || break
    sleep 2
  done
  ocr_text=$(sql -c "SELECT platform.file_text_body(pages) FROM platform.file_texts WHERE file_id = '${ocr_file:-00000000-0000-0000-0000-000000000000}'")
  check "Ảnh chữ tiếng Việt được nhận dạng sau khi quét mã độc" "$ocr_status" "done"
  check "Chữ nhận dạng có đúng câu mẫu" "$([[ "$ocr_text" == *"$ocr_phrase"* ]] && echo true)" true
  # Chữ chỉ đọc qua dòng nối của gói chứa tệp (ADR 0092, bổ sung): đọc thẳng hay tìm thẳng ở gốc bị từ chối, kể cả
  # người tải lên. Đọc, tìm qua dòng nối và cách ly trong cùng đơn vị kiểm ở smoke của gói drive.
  ocr_direct() { # in: mã lỗi của câu đọc thẳng theo mã tệp và câu tìm thẳng
    # shellcheck disable=SC2016 # $id là biến GraphQL, đi qua trường variables.
    local read='query($id: uuid!) { platform_file_texts(where: {file_id: {_eq: $id}}) { pages } }'
    local search='{ platform_file_texts_search(args: {q: "quyet dinh"}) { file_id } }'
    for body in "$(jq -n --arg q "$read" --arg id "$ocr_file" '{query: $q, variables: {id: $id}}')" \
      "$(jq -n --arg q "$search" '{query: $q}')"; do
      curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $1" -H 'Content-Type: application/json' \
        -d "$body" | jq -r '.errors[0].extensions.code // "đọc được"'
    done | paste -sd' '
  }
  check "Chữ nhận dạng không đọc, không tìm thẳng được qua GraphQL" \
    "$(ocr_direct "$user_a") $(ocr_direct "$user_b")" \
    "validation-failed validation-failed validation-failed validation-failed"
else
  echo "SKIP  Nhận dạng chữ: chưa chạy \`make ocr-up\`"
fi


# Bảng phân cấp thẩm quyền (ADR 0028): quy trình mẫu core-authority lấy vai trò của bước `decide` từ
# core.step_authorities lúc khởi tạo. Quản trị của tỉnh (tenant cha) đổi dòng của xã Thanh Đông qua GraphQL; hồ sơ lập
# sau đi theo dòng mới, hồ sơ đã lập giữ người nhận cũ. Dòng của quy trình mẫu được đặt lại lúc đầu và lúc cuối, để lần
# chạy dừng giữa chừng không làm lệch lần sau.
load_authorities() {
  uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/app-deploy.py authorities \
    --owner core contracts/examples/authority.example.yaml >/dev/null
}
reset_authorities() {
  sql -c "DELETE FROM core.step_authorities WHERE process = 'core-authority'" >/dev/null
  load_authorities
}
# authority_case TOKEN AMOUNT: in "mã trạng thái<TAB>thân phản hồi" của lần lập hồ sơ.
authority_case() {
  api POST "$1" /processes/core-authority/instances "{\"variables\":{\"title\":\"Kiểm thử phân cấp\",\"amount\":$2}}"
}
case_id() { authority_case "$@" | cut -f2 | jq -r '.id // empty'; }
seen_by() { [[ -n "$(task_in "$1" "$2")" ]] && echo thấy || echo không; }
set_root_role() { # TOKEN TENANT VAI_TRÒ: in affected_rows, hoặc mã lỗi của Hasura
  jq -nc --arg t "$2" --arg r "$3" '{query: "mutation($t: String!, $r: String!) { update_core_step_authorities(
    where: {tenant_id: {_eq: $t}, process: {_eq: \"core-authority\"}, step: {_eq: \"decide\"},
      rule: {_eq: \"default\"}},
    _set: {role: $r}) { affected_rows } }", variables: {t: $t, r: $r}}' |
    curl -s -X POST "$base/v1/graphql" -H "Authorization: Bearer $1" -H 'X-Hasura-Role: tenant_admin' \
      -H 'Content-Type: application/json' -d @- |
    jq -r '.data.update_core_step_authorities.affected_rows // .errors[0].extensions.code'
}
reset_authorities
admin_a=$(token admin.a)
admin_tinh=$(token admin.tinh)
before_case=$(case_id "$user_a" 10)
check "Bảng phân cấp: hồ sơ đầu tới manager của xã Thanh Đông" \
  "$(seen_by "$manager_a" "$before_case") $(seen_by "$admin_a" "$before_case")" "thấy không"
check "Bảng phân cấp: quản trị xã Thanh Đông không sửa được bảng của chính xã mình" "$(set_root_role "$admin_a" xa-a tenant_admin)" 0
check "Bảng phân cấp: tenant không có cha (tỉnh) không tự sửa được bảng của mình" \
  "$(set_root_role "$admin_tinh" tinh-mau tenant_admin)" 0
# Vai trò ngoài `choices` của tệp mẫu bị CSDL từ chối, kể cả khi gọi thẳng GraphQL (ADR 0086): dòng giữ vai trò cũ.
set_root_role "$admin_tinh" xa-a user >/dev/null
check "Bảng phân cấp: quản trị tỉnh không đặt được vai trò gói không cho chọn" "$(sql -c "SELECT role
  FROM core.step_authorities WHERE tenant_id = 'xa-a' AND process = 'core-authority' AND step = 'decide'
  AND rule = 'default'")" manager
check "Bảng phân cấp: quản trị tỉnh đổi dòng của xã Thanh Đông sang tenant_admin" "$(set_root_role "$admin_tinh" xa-a tenant_admin)" 1
# Cài lại gói (ở đây: nạp lại dòng mẫu của lõi) chỉ thêm dòng chưa có, không ghi đè dòng tỉnh đã sửa.
load_authorities
check "Bảng phân cấp: nạp lại dòng mặc định giữ dòng tỉnh đã sửa" "$(sql -c "SELECT role FROM core.step_authorities
  WHERE tenant_id = 'xa-a' AND process = 'core-authority' AND step = 'decide' AND rule = 'default'")" tenant_admin
check "Bảng phân cấp: nhật ký ghi đúng người sửa và xã bị sửa" "$(sql -c "SELECT tenant_id || ' ' || actor_role FROM core.audit_log
  WHERE table_name = 'core.step_authorities' AND op = 'UPDATE' AND actor = '$(claims "$admin_tinh" | jq -r .sub)'
  ORDER BY id DESC LIMIT 1")" "xa-a tenant_admin"
after_case=$(case_id "$user_a" 10)
check "Bảng phân cấp: hồ sơ lập sau tới tenant_admin, không tới manager" \
  "$(seen_by "$admin_a" "$after_case") $(seen_by "$manager_a" "$after_case")" "thấy không"
check "Bảng phân cấp: hồ sơ lập trước khi đổi vẫn ở manager" "$(seen_by "$manager_a" "$before_case")" thấy
large_case=$(case_id "$user_a" 5000)
check "Bảng phân cấp: vượt ngưỡng 1000 thì theo dòng ngưỡng (manager), không theo dòng gốc" \
  "$(seen_by "$manager_a" "$large_case") $(seen_by "$admin_a" "$large_case")" "thấy không"
IFS=$'\t' read -r status body < <(api POST "$admin_a" "/tasks/$(task_in "$admin_a" "$after_case")/complete" '{}')
check "Bảng phân cấp: tenant_admin không có otp_required (admin.a) bị từ chối vì thiếu OTP" \
  "$status $(jq -r '.error | test("OTP")' <<<"$body")" "403 true"
# admin2.a là tenant_admin có otp_required (vai trò của client mortise-web): Keycloak đòi OTP, và vai trò đó không vào
# realm_access, nên Hasura không cho chọn và workflow-api không coi là nhóm ứng viên. Chỉ thử sai một lần, như ở trên.
error=$(curl -s "$base/auth/realms/mortise/protocol/openid-connect/token" -d grant_type=password \
  -d client_id=mortise-test -d username=admin2.a -d "password=$DEMO_USER_PASSWORD" | jq -r .error)
check "Bảng phân cấp: tài khoản có otp_required thiếu mã OTP không lấy được token" "$error" invalid_grant
admin2_a=$(token admin2.a "$(otp admin2.a)")
check "Bảng phân cấp: token có otp_required ghi OTP, otp_required không nằm trong vai trò của realm" \
  "$(claims "$admin2_a" | jq -c '[(.amr | index("otp") != null), (.realm_access.roles | index("otp_required") == null)]')" \
  "[true,true]"
IFS=$'\t' read -r status _ < <(api POST "$admin2_a" "/tasks/$(task_in "$admin2_a" "$after_case")/complete" '{}')
check "Bảng phân cấp: tenant_admin có otp_required, đăng nhập kèm OTP, hoàn thành hồ sơ giao cho tenant_admin" \
  "$status" 204
for pair in "$before_case dòng gốc" "$large_case dòng ngưỡng"; do
  read -r authority_task row <<<"$pair"
  IFS=$'\t' read -r status _ < <(api POST "$manager_a" "/tasks/$(task_in "$manager_a" "$authority_task")/complete" '{}')
  check "Bảng phân cấp: manager.a có OTP hoàn thành được hồ sơ theo $row" "$status" 204
done
# Bước của tenant cha (ADR 0029): hồ sơ vượt dòng `parent` của quy trình mẫu (trên 100000) có nhóm ứng viên
# tinh-mau/manager. manager.tinh thấy và hoàn thành bước đó; người của chính xã Thanh Đông và xã cùng tỉnh không thấy
# và nhận 404; hồ sơ của xã Thanh Đông vẫn 404 với tỉnh. Đổi tạm cha của xã Thanh Đông sang xã Thanh Tây (bản cài
# demo chỉ có một tỉnh): nhóm của task vẫn mang tên tinh-mau, nên manager.tinh mất task chỉ vì workflow-api đọc tenant
# cha lúc này, và cha mới cũng không thấy; đặt lại ngay, cả khi bài dừng giữa chừng (trap).
manager_tinh=$(token manager.tinh "$(otp manager.tinh)")
parent_case=$(case_id "$user_a" 200000)
parent_task=$(task_in "$manager_tinh" "$parent_case")
check "Bước của tenant cha: manager.tinh thấy bước của xã Thanh Đông, task ghi tenant xa-a" \
  "$(api GET "$manager_tinh" /tasks | cut -f2 | jq -r --arg t "$parent_task" '.[] | select(.id == $t) | .tenant')" xa-a
seen=""
for viewer in "$manager_a" "$manager_b" "$(token leader.tinh)"; do seen+="$(seen_by "$viewer" "$parent_case") "; done
check "Bước của tenant cha: manager.a, manager.b, leader.tinh không thấy bước đó" "$seen" "không không không "
IFS=$'\t' read -r status _ < <(api POST "$manager_b" "/tasks/$parent_task/complete" '{}')
check "Bước của tenant cha: manager.b hoàn thành bằng mã task nhận 404" "$status" 404
IFS=$'\t' read -r status _ < <(api GET "$manager_tinh" "/instances/$parent_case")
check "Bước của tenant cha: tỉnh không đọc được trạng thái hồ sơ của xã Thanh Đông" "$status" 404
restore_parent() { sql -c "UPDATE core.tenants SET parent_id = 'tinh-mau' WHERE id = 'xa-a'" >/dev/null; }
trap 'rm -f "$claims_file"; restore_parent' EXIT
sql -c "UPDATE core.tenants SET parent_id = 'xa-b' WHERE id = 'xa-a'" >/dev/null
IFS=$'\t' read -r status _ < <(api POST "$manager_tinh" "/tasks/$parent_task/complete" '{}')
check "Bước của tenant cha: xã Thanh Đông đổi sang cha khác thì manager.tinh không thấy bước đó nữa, hoàn thành nhận 404" \
  "$(seen_by "$manager_tinh" "$parent_case") $status" "không 404"
check "Bước của tenant cha: cha mới (manager.b) cũng không thấy, vì nhóm của task mang tên cha lúc lập hồ sơ" \
  "$(seen_by "$manager_b" "$parent_case")" không
restore_parent
trap 'rm -f "$claims_file"' EXIT
IFS=$'\t' read -r status _ < <(api POST "$manager_tinh" "/tasks/$parent_task/complete" '{}')
check "Bước của tenant cha: manager.tinh (có OTP) hoàn thành bước của xã Thanh Đông" "$status" 204
check "Bước của tenant cha: hồ sơ của xã Thanh Đông kết thúc" \
  "$(api GET "$user_a" "/instances/$parent_case" | cut -f2 | jq -r .ended)" true

# Theo dõi hồ sơ của người lập (ADR 0032): user.a thấy hồ sơ mình lập, bước đang chờ và các bước đã qua, không thấy
# trường người xử lý ghi (note, comment, approved). Người khác cùng xã (admin.a), xã khác (user.b) và tỉnh
# (manager.tinh) không thấy hồ sơ trong danh sách và nhận đúng câu 404 của hồ sơ không có.
IFS=$'\t' read -r _ body < <(api POST "$user_a" /processes/core-handoff/instances \
  '{"variables":{"title":"Theo dõi hồ sơ"}}')
tracked=$(jq -r .id <<<"$body")
listed() { # TOKEN: bước đang chờ của hồ sơ $tracked trong danh sách của người gọi
  api GET "$1" "/cases?process=core-handoff&state=open&limit=100" | cut -f2 |
    jq -r --arg p "$tracked" '[.items[]? | select(.id == $p) | .current[].step] | join(",")'
}
check "Theo dõi hồ sơ: user.a thấy hồ sơ mình lập, đang ở bước prepare" "$(listed "$user_a")" prepare
api POST "$user_a" "/tasks/$(task_in "$user_a" "$tracked")/complete" '{"variables":{"note":"Ghi chú"}}' >/dev/null
check "Theo dõi hồ sơ: sau bước prepare, hồ sơ ở bước confirm, không thấy note của bước prepare" \
  "$(api GET "$user_a" "/cases/$tracked" | cut -f2 |
    jq -c '[.current[].step, ([.steps[] | "\(.step):\(.status)"] | join(" ")), (.variables | keys)]')" \
  '["confirm","prepare:done confirm:open",["title"]]'
not_found=$(api GET "$user_a" /cases/khong-co-ho-so)
for pair in "admin.a $admin_a" "user.b $user_b" "manager.tinh $manager_tinh"; do
  read -r name other <<<"$pair"
  check "Theo dõi hồ sơ: $name không thấy hồ sơ của user.a, mở bằng mã nhận 404 như hồ sơ không có" \
    "$(listed "$other")|$([[ "$(api GET "$other" "/cases/$tracked")" == "$not_found" ]] && echo giống)" "|giống"
done
check "Theo dõi hồ sơ: hồ sơ không có trả 404" "$(cut -f1 <<<"$not_found")" 404
api POST "$manager_a" "/tasks/$(task_in "$manager_a" "$tracked")/complete" '{"variables":{"confirmed":true}}' >/dev/null
IFS=$'\t' read -r _ body < <(api POST "$user_a" /processes/core-approval/instances \
  '{"variables":{"title":"Theo dõi kết quả"}}')
approved_case=$(jq -r .id <<<"$body")
api POST "$manager_a" "/tasks/$(task_in "$manager_a" "$approved_case")/complete" \
  '{"variables":{"approved":true,"comment":"Ý kiến của người duyệt"}}' >/dev/null
check "Theo dõi hồ sơ: hồ sơ đã duyệt có kết quả theo tên trong BPMN, không thấy approved hay comment" \
  "$(api GET "$user_a" "/cases/$approved_case" | cut -f2 | jq -c '[.outcomeName, (.variables | keys)]')" \
  '["Đã duyệt",["title"]]'
check "Theo dõi hồ sơ: bước của tỉnh ghi nhóm tinh-mau/manager; core-authority không khai trường nên không có biến" \
  "$(api GET "$user_a" "/cases/$parent_case" | cut -f2 | jq -c '[([.steps[].groups[]] | join(",")), (.variables | length)]')" \
  '["tinh-mau/manager",0]'

# Niêm phong hồ sơ (ADR 0053): quy trình mẫu core-sealed khai mortise:seal="true". Hồ sơ vào bước chờ hẹn giờ thì có
# dòng hạn; bước cuối xong thì /instances và /cases trả băm; `make seal-verify` không báo hồ sơ đó, sửa lén một trường
# của bước thẳng trong lịch sử Flowable thì báo đúng hồ sơ đó, đặt lại thì thôi báo. Lần sửa lén phải commit vì
# seal-verify đọc Flowable qua REST; trap đặt lại giá trị cả khi bài dừng giữa chừng, vì niêm phong chỉ thêm, không
# xóa được, nên để lại giá trị sửa thì seal-verify báo hồ sơ này mãi.
IFS=$'\t' read -r _ body < <(api POST "$user_a" /processes/core-sealed/instances '{"variables":{"title":"Niêm phong"}}')
sealed=$(jq -r .id <<<"$body")
api POST "$user_a" "/tasks/$(task_in "$user_a" "$sealed")/complete" '{"variables":{"note":"Ghi chú gốc"}}' >/dev/null
check "Niêm phong: hồ sơ vào bước chờ hẹn giờ thì có một dòng hạn của bước đó, ghi tenant của hồ sơ" \
  "$(sql -c "SELECT tenant_id || ' ' || process || ' ' || activity_id FROM core.case_deadlines
    WHERE case_id = '$sealed'")" "xa-a core-sealed hold"
check "Niêm phong: hồ sơ chưa kết thúc thì chưa có niêm phong" \
  "$(api GET "$user_a" "/instances/$sealed" | cut -f2 | jq -r .seal)" null
# Hẹn giờ một giây, nhưng Flowable chỉ quét hẹn giờ đến hạn theo chu kỳ của nó.
waited=0
while [[ -z "$(task_in "$manager_a" "$sealed")" ]] && ((waited < 60)); do
  sleep 3
  waited=$((waited + 3))
done
IFS=$'\t' read -r status _ < <(api POST "$manager_a" "/tasks/$(task_in "$manager_a" "$sealed")/complete" \
  '{"variables":{"confirmed":true}}')
check "Niêm phong: hết bước chờ, manager.a hoàn thành bước cuối" "$status" 204
# Hồ sơ chưa tới bước cuối (hẹn giờ không đến hạn trong lúc chờ) thì xóa, để bảng việc demo không tích hồ sơ.
[[ "$status" == 204 ]] || drop_instance "$sealed"
seal_hash=$(api GET "$manager_a" "/instances/$sealed" | cut -f2 | jq -r '.seal.hash // empty')
check "Niêm phong: bước cuối xong thì /instances trả băm SHA-256" \
  "$([[ "$seal_hash" =~ ^[0-9a-f]{64}$ ]] && echo có)" có
check "Niêm phong: người lập thấy cùng băm ở /cases/{id}" \
  "$(api GET "$user_a" "/cases/$sealed" | cut -f2 | jq -r .seal.hash)" "$seal_hash"
check "Niêm phong: bảng niêm phong chỉ giữ mã hồ sơ, tenant, quy trình và băm" \
  "$(sql -c "SELECT tenant_id || ' ' || process || ' ' || encode(hash, 'hex') FROM core.case_seals
    WHERE case_id = '$sealed'")" "xa-a core-sealed $seal_hash"
check "Niêm phong: quy trình không khai niêm phong trả seal null" \
  "$(api GET "$user_a" "/instances/$approved_case" | cut -f2 | jq -r .seal)" null
check "Niêm phong: bảng niêm phong không cho sửa, kể cả chủ bảng" \
  "$(sql -c "UPDATE core.case_seals SET process = 'khac' WHERE case_id = '$sealed'" 2>&1 |
    grep -c 'không được phép' || true)" 1
check "Niêm phong: sửa lén băm niêm phong (tắt trigger) thì khác dòng nhật ký lúc niêm phong" "$(sql <<SQL
BEGIN;
SET LOCAL session_replication_role = replica;
UPDATE core.case_seals SET hash = sha256('sua-len') WHERE case_id = '$sealed';
SELECT problem FROM core.case_seals_unlogged() WHERE case_id = '$sealed';
ROLLBACK;
SQL
)" "băm niêm phong khác băm ghi trong nhật ký lúc niêm phong"
# seal_reports: số dòng seal-verify báo cho hồ sơ $sealed (mỗi hồ sơ lệch một dòng, bắt đầu bằng mã hồ sơ).
seal_reports() { scripts/seal-verify.sh 2>&1 | grep -c "^$sealed " || true; }
check "Niêm phong: make seal-verify không báo hồ sơ vừa niêm phong" "$(seal_reports)" 0
check "Niêm phong: dòng niêm phong khớp dòng nhật ký lúc niêm phong" \
  "$(sql -c "SELECT count(*) FROM core.case_seals_unlogged() WHERE case_id = '$sealed'")" 0
flowable_sql() { docker compose exec -T postgres psql -qAtX -v ON_ERROR_STOP=1 -U postgres -d flowable "$@"; }
set_note() {
  flowable_sql -v note="$1" -v id="$sealed" >/dev/null <<'SQL'
UPDATE act_hi_varinst SET text_ = :'note' WHERE proc_inst_id_ = :'id' AND name_ = 'note';
SQL
}
trap 'rm -f "$claims_file"; set_note "Ghi chú gốc"' EXIT
set_note "Sửa lén"
check "Sửa lén ghi chú của bước trong lịch sử Flowable: make seal-verify báo đúng hồ sơ đó và thoát lỗi" \
  "$(seal_reports) $(scripts/seal-verify.sh >/dev/null 2>&1 && echo khớp || echo lệch)" "1 lệch"
check "Sửa lén ghi chú: nút Kiểm lại trên trang hồ sơ báo lệch" \
  "$(api GET "$user_a" "/cases/$sealed/seal-check" | cut -f2 | jq -r .intact)" false
set_note "Ghi chú gốc"
trap 'rm -f "$claims_file"' EXIT
check "Đặt lại ghi chú: make seal-verify không báo hồ sơ đó nữa" "$(seal_reports)" 0

# Kiểm trên giao diện (ADR 0089): người lập kiểm lại niêm phong, quản trị đơn vị kiểm chuỗi băm qua workflow-api;
# phần CSDL (sửa lén trong giao dịch rồi ROLLBACK) ở core/postgres/tests/audit_reader.sql.
check "Kiểm lại niêm phong qua API: khớp" \
  "$(api GET "$user_a" "/cases/$sealed/seal-check" | cut -f2 | jq -r '"\(.intact) \(.hash)"')" "true $seal_hash"
check "Kiểm lại niêm phong: hồ sơ của người khác trả 404" \
  "$(api GET "$manager_a" "/cases/$sealed/seal-check" | cut -f1)" 404
check "Kiểm chuỗi băm qua API: quản trị đơn vị thấy nguyên vẹn" \
  "$(api GET "$admin_a" /audit/verify | cut -f2 | jq -r .intact)" true
check "Kiểm chuỗi băm qua API: người không phải quản trị đơn vị bị từ chối" \
  "$(api GET "$user_a" /audit/verify | cut -f1)" 403
result=$(sql -f - <core/postgres/tests/audit_reader.sql 2>&1 >/dev/null) && status=qua || status=lỗi
check "Nhật ký trên giao diện: $(grep -c 'NOTICE:  PASS' <<<"$result" || true) ca kiểm ở CSDL" "$status" qua
[[ "$status" == qua ]] || grep -m1 -E 'FAIL|ERROR' <<<"$result" || true

# Số hồ sơ của một quy trình (ADR 0035): manager.a (vai trò của bước duyệt) thấy số của xã Thanh Đông; lập hồ sơ thì số
# còn mở tăng một, duyệt xong thì trở lại và số đã kết thúc tăng một; manager.b thấy số của xã Thanh Tây, không đổi theo
# xã Thanh Đông. user.a không làm bước nào của core-approval nên nhận đúng câu 404 của quy trình không có.
counts() { api GET "$1" /processes/core-approval/counts | cut -f2 | jq -c '[.open, .finished]'; }
counts_before=$(counts "$manager_a")
counts_b=$(counts "$manager_b")
IFS=$'\t' read -r _ body < <(api POST "$user_a" /processes/core-approval/instances '{"variables":{"title":"Đếm hồ sơ"}}')
counted=$(jq -r .id <<<"$body")
check "Số hồ sơ: lập một hồ sơ thì số còn mở tăng một, số đã kết thúc giữ nguyên" "$(counts "$manager_a")" \
  "$(jq -c '[.[0] + 1, .[1]]' <<<"$counts_before")"
check "Số hồ sơ: theo bước chỉ có bước review, đủ trường, không có biến hay mã hồ sơ" \
  "$(api GET "$manager_a" /processes/core-approval/counts | cut -f2 |
    jq -c '[(keys | join(",")), ([.steps[] | "\(.step):\(keys | join(","))"] | join(" "))]')" \
  '["counted_at,finished,open,overdue,process,steps","review:name,open,overdue,step"]'
api POST "$manager_a" "/tasks/$(task_in "$manager_a" "$counted")/complete" '{"variables":{"approved":false}}' >/dev/null
check "Số hồ sơ: duyệt xong thì số còn mở trở lại, số đã kết thúc tăng một" "$(counts "$manager_a")" \
  "$(jq -c '[.[0], .[1] + 1]' <<<"$counts_before")"
check "Số hồ sơ: manager.b thấy số của xã Thanh Tây, không đổi theo hồ sơ của xã Thanh Đông" "$(counts "$manager_b")" "$counts_b"
check "Số hồ sơ: user.a không có vai trò của bước nào nhận 404 như quy trình không có" \
  "$(api GET "$user_a" /processes/core-approval/counts)" "$(api GET "$manager_a" /processes/khong-co/counts |
    sed "s/khong-co/core-approval/")"
IFS=$'\t' read -r status _ < <(api POST "$user_a" /processes/core-authority/instances \
  '{"variables":{"authority_decide":"user"}}')
check "Bảng phân cấp: người lập không tự đặt được biến authority_*" "$status" 400
sql -c "DELETE FROM core.step_authorities WHERE tenant_id = 'xa-a' AND process = 'core-authority'" >/dev/null
IFS=$'\t' read -r status body < <(authority_case "$user_a" 10)
check "Bảng phân cấp: bước chưa có dòng nào thì từ chối lập hồ sơ" \
  "$status $(jq -r '.error | test("bảng phân cấp")' <<<"$body")" "409 true"
reset_authorities

# Dữ liệu thiết bị (context-api trước Scorpio, ADR 0012): ghi một thiết bị cho xa-a thẳng vào Scorpio
# qua cổng chỉ mở trong máy chủ, như cầu nối MQTT sẽ làm, rồi đọc qua cổng chung bằng token.
context="$base/v1/context/entities"
device=urn:ngsi-ld:Device:smoke-a
# Giá trị mới mỗi lần chạy: bài lịch sử bên dưới phải thấy chính lần ghi này, không phải lần ghi của lần chạy trước.
reading=$((RANDOM % 40 + 41))
status=$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:${SCORPIO_PORT:-9090}/ngsi-ld/v1/entityOperations/upsert" \
  -H 'Content-Type: application/json' -H 'NGSILD-Tenant: xa-a' \
  -d "[{\"id\":\"$device\",\"type\":\"Device\",\"humidity\":{\"type\":\"Property\",\"value\":$reading,\"observedAt\":\"$(date -u +%Y-%m-%dT%H:%M:%SZ)\"}}]")
check "Scorpio nhận số đo của thiết bị (cổng máy chủ)" "$([[ $status == 20[14] ]] && echo yes)" yes
seen() { curl -s -H "Authorization: Bearer $1" "${@:2}" "$context?type=Device" | jq -r --arg d "$device" '[.[].id] | index($d) != null'; }
check "user.a đọc được thiết bị của tenant mình qua /v1/context" "$(seen "$user_a")" true
check "user.b (tenant khác) không thấy thiết bị của tenant A" "$(seen "$user_b")" false
check "user.b tự gửi header NGSILD-Tenant của tenant A vẫn không thấy" \
  "$(seen "$user_b" -H 'NGSILD-Tenant: xa-a')" false
status=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $user_b" "$context/$device")
check "user.b đọc thẳng theo mã thiết bị của tenant A nhận 404" "$status" 404
status=$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $user_a" "$context?local=false")
check "/v1/context từ chối tham số NGSI-LD ngoài danh sách cho phép" "$status" 400
# Lịch sử số đo (API temporal của NGSI-LD) qua cùng lớp, cùng cách ly tenant. Scorpio ghi lịch sử sau khi đã trả lời
# lệnh ghi (khoảng 2,5 giây, ADR 0018), nên chờ tới khi lần ghi vừa rồi có trong lịch sử, tối đa 15 giây.
history="$base/v1/context/temporal/entities/$device?attrs=humidity&lastN=5"
latest=""
for _ in $(seq 1 30); do
  latest=$(curl -s -H "Authorization: Bearer $user_a" "$history" | jq -c '[.humidity] | flatten | .[0].value' 2>/dev/null || true)
  [[ "$latest" == "$reading" ]] && break
  sleep 0.5
done
check "user.a đọc lịch sử số đo của thiết bị tenant mình" "$latest" "$reading"
check "user.b đọc lịch sử thiết bị của tenant A nhận 404" \
  "$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $user_b" "$history")" 404
check "Đọc lịch sử phải giới hạn số lần đo (lastN)" "$(curl -s -o /dev/null -w '%{http_code}' \
  -H "Authorization: Bearer $user_a" "$base/v1/context/temporal/entities/$device?attrs=humidity")" 400
status=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H "Authorization: Bearer $user_a" -H 'Content-Type: application/json' \
  -d '{}' "$context")
check "/v1/context không nhận ghi" "$([[ $status != 2* ]] && echo yes)" yes
# Đường ngoài /v1 rơi xuống giao diện (trả index.html), nên kiểm nội dung chứ không kiểm mã trạng thái.
leaked=$(curl -s -H "Authorization: Bearer $user_a" "$base/ngsi-ld/v1/entities?type=Device" | grep -c "$device" || true)
check "Scorpio không có đường vào trực tiếp qua cổng" "$leaked" 0


# Số đo qua MQTT (Mosquitto → iot-bridge → Scorpio, ADR 0012): thiết bị demo do `make seed` cấp tài khoản. Lệnh
# gửi chạy trong container Mosquitto vì cổng MQTT không mở ra máy chủ.
# Không dừng smoke khi gửi lỗi: kết quả được kiểm ở bước đọc lại hay bằng mã thoát.
mqtt_pub() { # TÀI_KHOẢN MẬT_KHẨU CHỦ_ĐỀ NỘI_DUNG
  docker compose exec -T mosquitto mosquitto_pub -u "$1" -P "$2" -t "$3" -m "$4" -q 1 2>&1
}
# Chờ thuộc tính $3 của thiết bị $2 (đọc bằng token $1) bằng $4; số đo đi qua cầu nối nên không có ngay.
until_reading() {
  local value
  for _ in $(seq 1 30); do
    # Một lần cổng trả lỗi tạm (thân không phải JSON) chỉ là một lượt hỏi trượt, không làm dừng cả smoke.
    value=$(curl -s -H "Authorization: Bearer $1" "$context/urn:ngsi-ld:Device:$2" |
      jq -r ".$3.value // empty" 2>/dev/null || true)
    [[ "$value" == "$4" ]] && break
    sleep 0.5
  done
  echo "$value"
}
marker="$((RANDOM % 900 + 100)).5"
mqtt_pub xa-a.archive-01 "$DEMO_DEVICE_PASSWORD" mortise/xa-a/archive-01 'không phải JSON' >/dev/null || true
mqtt_pub xa-a.archive-01 "$DEMO_DEVICE_PASSWORD" mortise/xa-a/archive-01 \
  "{\"measurements\": {\"humidity\": $marker}}" >/dev/null || true
check "Số đo gửi qua MQTT tới được /v1/context của tenant mình (sau một tin hỏng)" \
  "$(until_reading "$user_a" archive-01 humidity "$marker")" "$marker"
# Thiết bị của xa-a gửi vào chủ đề của xa-b: Mosquitto bỏ tin mà không báo lỗi, nên chỉ kết luận sau khi
# một tin hợp lệ gửi sau của xa-b đã tới.
mqtt_pub xa-a.archive-01 "$DEMO_DEVICE_PASSWORD" mortise/xa-b/archive-01 \
  '{"measurements": {"spoofed": 1}}' >/dev/null || true
mqtt_pub xa-b.archive-01 "$DEMO_DEVICE_PASSWORD" mortise/xa-b/archive-01 \
  "{\"measurements\": {\"humidity\": $marker}}" >/dev/null || true
until_reading "$user_b" archive-01 humidity "$marker" >/dev/null
check "Thiết bị không gửi được số đo vào chủ đề của tenant khác" \
  "$(curl -s -H "Authorization: Bearer $user_b" "$context/urn:ngsi-ld:Device:archive-01" | jq 'has("spoofed")')" false
check "MQTT từ chối kết nối không tài khoản" \
  "$(docker compose exec -T mosquitto mosquitto_pub -t mortise/xa-a/archive-01 -m x -q 1 >/dev/null 2>&1 && echo nhận || echo từ-chối)" từ-chối
check "MQTT từ chối mật khẩu sai" \
  "$(mqtt_pub xa-a.archive-01 sai mortise/xa-a/archive-01 x >/dev/null && echo nhận || echo từ-chối)" từ-chối
# Mosquitto vẫn nhận lệnh đăng ký mortise/# của thiết bị nhưng không chuyển tin nào nó không có quyền đọc: kiểm
# rằng tin của thiết bị khác đã tới cầu nối mà thiết bị đăng ký không nhận được.
eavesdrop=$(mktemp)
docker compose exec -T mosquitto mosquitto_sub -u xa-a.archive-01 -P "$DEMO_DEVICE_PASSWORD" \
  -t 'mortise/#' -C 1 -W 6 >"$eavesdrop" 2>/dev/null &
sleep 2
mqtt_pub xa-a.meter-01 "$DEMO_DEVICE_PASSWORD" mortise/xa-a/meter-01 \
  "{\"measurements\": {\"energy\": $marker}}" >/dev/null || true
until_reading "$user_a" meter-01 energy "$marker" >/dev/null
wait
check "Thiết bị không nghe được số đo của thiết bị khác" \
  "$(until_reading "$user_a" meter-01 energy "$marker") $(wc -l <"$eavesdrop")" "$marker 0"
rm -f "$eavesdrop"

# Luật ngưỡng: luật mẫu của lõi (contracts/examples/threshold-rule.example.yaml, `testLevel` > 100 liên tục 5
# giây) mở core-approval cho tenant của thiết bị, qua tài khoản dịch vụ của cầu nối. observedAt do thiết bị gửi, nên
# hai lần đo cách nhau 10 giây gửi ngay được. Không thiết bị demo nào gửi `testLevel`.
# rule_cases TOKEN: các việc đang chờ do luật mẫu mở cho room-101.
rule_cases() {
  # Thử lại khi /tasks trả lỗi tạm; hết lượt mà vẫn không phải 200 thì jq báo lỗi và smoke dừng như trước.
  local reply
  for _ in 1 2 3 4 5; do
    reply=$(api GET "$1" /tasks)
    [[ "${reply%%$'\t'*}" == 200 ]] && break
    sleep 1
  done
  cut -f2 <<<"$reply" | jq -r '.[] | select(.variables.rule == "test-level-high"
    and .variables.ruleApp == "core" and .variables.device == "room-101") | .id'
}
# Đóng việc do lần chạy trước để lại (smoke dừng giữa chừng), để "mở đúng một hồ sơ" không phụ thuộc lần trước.
close_rule_cases() {
  local task
  for task in $(rule_cases "$manager_a"); do
    api POST "$manager_a" "/tasks/$task/complete" '{"variables":{"approved":false}}' >/dev/null
  done
}
level() { # GIÁ_TRỊ GIÂY_LÙI
  mqtt_pub xa-a.room-101 "$DEMO_DEVICE_PASSWORD" mortise/xa-a/room-101 \
    "{\"observedAt\": \"$(date -u -d "-$2 seconds" +%FT%TZ)\", \"measurements\": {\"testLevel\": $1}}" >/dev/null || true
  until_reading "$user_a" room-101 testLevel "$1" >/dev/null
}
until_cases() { # TOKEN SỐ_VIỆC
  local found
  for _ in $(seq 1 20); do
    found=$(rule_cases "$1" | grep -c . || true)
    [[ "$found" == "$2" ]] && break
    sleep 0.5
  done
  echo "$found"
}
close_rule_cases
# Bắt đầu từ một lần đo bình thường: lần chạy trước dừng giữa chừng thì số đo cuối có thể còn vượt ngưỡng.
level 10 11
level 150 10
sleep 2
check "Một lần đo vượt ngưỡng chưa đủ lâu: chưa mở hồ sơ" "$(rule_cases "$manager_a" | grep -c . || true)" 0
level 151 0
check "Vượt ngưỡng liên tục đủ lâu: manager.a có đúng một hồ sơ" "$(until_cases "$manager_a" 1)" 1
check "manager.b (tenant khác) không thấy hồ sơ đó" "$(rule_cases "$manager_b" | grep -c . || true)" 0
level 152 0
sleep 2
check "Vẫn vượt ngưỡng khi hồ sơ còn mở: không mở thêm" "$(rule_cases "$manager_a" | grep -c . || true)" 1
# Dọn: số đo về bình thường rồi đóng hồ sơ, để lần chạy sau bắt đầu từ trạng thái như lần này.
level 10 0
close_rule_cases
check "Đóng hồ sơ xong không còn việc nào của luật mẫu" "$(rule_cases "$manager_a" | grep -c . || true)" 0
# Kho lạnh (ADR 0014): xuất mọi dòng nhật ký tới lúc này sang Parquet; công cụ chỉ ghi nhận đoạn khi băm tính lại
# từ tệp khớp từng dòng, rồi xóa các dòng đó khỏi CSDL trong cùng giao dịch. Sau đó chuỗi băm vẫn phải nối
# qua đoạn đã xóa, ở CSDL (audit-verify) lẫn ở kho lạnh (cold verify), và mọi đường xóa khác vẫn bị chặn.
cold() { scripts/compose.sh run tools cold-archive "$@" 2>/dev/null; }
# Dòng sẽ được chuyển đi, làm neo như băm cuối ghi trong một bản sao lưu cũ.
cold_anchor=$(sql -c "SELECT id || ':' || encode(hash, 'hex') FROM core.audit_log
  WHERE id > coalesce((SELECT max(last_id) FROM core.audit_segments), 0) ORDER BY id LIMIT 1")
# audit_all gồm mọi đoạn (từ tệp) cộng các dòng trong CSDL sau đoạn cuối; con số này không được đổi khi chuyển.
total=$(sql -c "SELECT (SELECT coalesce(sum(rows), 0) FROM core.audit_segments) + (SELECT count(*)
  FROM core.audit_log WHERE id > coalesce((SELECT max(last_id) FROM core.audit_segments), 0))")
# Bài tải tệp ở trên vừa ghi nhật ký, nên lần xuất này luôn có dòng: chỉ nhận kết quả "đã xóa".
archived=$(cold archive --before "$(date -u -d '+1 minute' +%FT%TZ)" | grep -c 'đã xóa' || true)
check "Xuất nhật ký sang kho lạnh, băm tính lại từ tệp khớp, xóa khỏi CSDL" "$archived" 1
check "Các dòng vừa lưu trữ không còn trong CSDL" "$(sql -c "SELECT count(*) FROM core.audit_log
  WHERE id <= (SELECT max(last_id) FROM core.audit_segments) AND id >= ${cold_anchor%%:*}")" 0
in_all=$(cold query "SELECT count(*) AS n FROM audit_all" | grep -oE '│ +[0-9]+ +│' | tr -dc '0-9')
check "Truy vấn gộp kho lạnh và CSDL vẫn đếm đủ số dòng nhật ký" "$in_all" "$total"
check "Kho lạnh: tính lại chuỗi băm của mọi đoạn từ tệp" "$(cold verify >/dev/null && echo khớp || echo lệch)" khớp
check "Chuỗi băm trong CSDL nối qua đoạn đã xóa" "$(scripts/audit-verify.sh >/dev/null 2>&1 && echo khớp || echo lệch)" khớp
check "Neo của bản sao lưu cũ trỏ vào đoạn đã xóa: đối chiếu qua tệp" \
  "$(scripts/audit-verify.sh "$cold_anchor" >/dev/null 2>&1 && echo khớp || echo lệch)" khớp
# Neo ở giữa đoạn thì đối chiếu qua tệp, neo trùng dòng cuối đoạn (đoạn một dòng) thì qua core.audit_segments; cả hai
# báo "không khớp". Lỗi hạ tầng (không dựng được công cụ, S3 lỗi) không có câu đó nên không được tính là bắt được.
# audit-verify thoát mã lỗi là điều chờ đợi ở đây; `|| true` để pipefail của smoke không tính đó là lọt.
check "Neo sai trỏ vào đoạn đã xóa bị phát hiện" "$({ scripts/audit-verify.sh \
  "${cold_anchor%%:*}:$(printf '0%.0s' {1..64})" 2>&1 || true; } | grep -q 'không khớp' && echo bắt || echo lọt)" bắt
# Ghi tiếp sau khi đã xóa hết dòng cũ: dòng mới phải nối vào băm cuối của đoạn, không bắt đầu lại chuỗi.
sql -c "UPDATE core.files SET name = name WHERE id = '$file_id'" >/dev/null
check "Dòng ghi sau khi xóa nối vào băm cuối của đoạn" "$(sql -c "SELECT (SELECT prev_hash FROM core.audit_log
  WHERE id > (SELECT max(last_id) FROM core.audit_segments) ORDER BY id LIMIT 1)
  = (SELECT last_hash FROM core.audit_segments ORDER BY last_id DESC LIMIT 1)")" t
check "Ghi sau khi xóa vẫn nối vào chuỗi" "$(scripts/audit-verify.sh >/dev/null 2>&1 && echo khớp || echo lệch)" khớp
# Chủ bảng (hasura, tài khoản của Hasura) cũng không xóa được: xóa thẳng, gọi hàm xóa, hay tự ghi nhận một đoạn
# giả để che dòng đã xóa (đoạn giả làm core.audit_verify nối chuỗi qua chỗ trống).
as_owner() {
  docker compose exec -T -e PGPASSWORD="$HASURA_DB_PASSWORD" postgres \
    psql -qAtX -h 127.0.0.1 -U hasura -d mortise -c "$1" 2>&1 | grep -c 'ADR 0014' || true
}
check "Chủ bảng không xóa thẳng được dòng nhật ký" \
  "$(as_owner 'DELETE FROM core.audit_log WHERE id = (SELECT max(id) FROM core.audit_log)')" 1
check "Không xóa được qua hàm xóa ngoài giao dịch lưu trữ" \
  "$(as_owner 'SELECT core.audit_purge((SELECT max(id) FROM core.audit_segments))')" 1
check "Chủ bảng không ghi nhận được đoạn giả" "$(as_owner "INSERT INTO core.audit_segments (first_id, last_id,
  first_prev, last_hash, rows, object_key, file_sha256) SELECT id, id, prev_hash, hash, 1, 'audit_log/gia.parquet',
  '\\x00' FROM core.audit_log ORDER BY id DESC LIMIT 1")" 1

# Bộ giả lập (devices/simulator) gửi một lượt cho mọi thiết bị demo bằng tài khoản của từng thiết bị: số đo của
# thiết bị xa-a tới được /v1/context của user.a. Mã riêng, khác số đo bài MQTT ở trên đã ghi, để bài này chỉ
# qua khi chính bộ giả lập gửi.
sim_marker="$((RANDOM % 900 + 1000)).25"
if scripts/compose.sh run simulator simulator --once \
  --set xa-a/meter-01:energy="$sim_marker" >/dev/null 2>&1; then
  status=chạy
else
  status=lỗi
fi
check "Bộ giả lập gửi được số đo của mọi thiết bị demo" "$status" chạy
check "Số đo của bộ giả lập tới /v1/context" "$(until_reading "$user_a" meter-01 energy "$sim_marker")" "$sim_marker"
demo='["urn:ngsi-ld:Device:archive-01","urn:ngsi-ld:Device:meter-01","urn:ngsi-ld:Device:room-101"]'
check "user.a thấy đủ thiết bị demo của xa-a" \
  "$(curl -s -H "Authorization: Bearer $user_a" "$context?type=Device&limit=100" |
    jq --argjson demo "$demo" '[.[].id] | contains($demo)')" true

# Kho lạnh theo lịch (ADR 0087): một lần `cold-archive run` như lịch đêm, trên dữ liệu vừa có. Nguồn dữ liệu đã đóng là
# bảng thử app_cold_smoke.closed_rows (dựng ở đây, xóa ở cuối) khai delete_hot: hai dòng đóng quá hạn chuyển sang kho
# lạnh và bị xóa khỏi CSDL, dòng vừa đóng ở lại; truy vấn gộp vẫn đếm đủ. Số đo: một lần đo cũ hai phút của thiết bị
# riêng, phải nằm trong tệp của xa-a và readings_all đếm bằng Scorpio. Lần chạy thứ hai ngay sau đó không xuất lại dòng
# đã đóng nào. Chạy lại smoke vẫn qua: bảng thử dựng lại với khóa mới, tệp của lần trước nằm yên trong kho lạnh.
sql -c "DROP SCHEMA IF EXISTS app_cold_smoke CASCADE; DELETE FROM core.cold_sources WHERE app = 'cold-smoke';
  CREATE SCHEMA app_cold_smoke;
  CREATE TABLE app_cold_smoke.closed_rows (id text PRIMARY KEY, tenant_id text NOT NULL, closed_at timestamptz NOT NULL,
    note text);
  INSERT INTO app_cold_smoke.closed_rows SELECT gen_random_uuid()::text || '-' || n, 'xa-a',
    now() - (CASE WHEN n < 3 THEN 400 ELSE 0 END) * interval '1 day', 'dòng ' || n FROM generate_series(1, 3) n;
  INSERT INTO core.cold_sources (app, db_schema, relation, key_column, closed_at_column, after_days, delete_hot)
    VALUES ('cold-smoke', 'app_cold_smoke', 'closed_rows', 'id', 'closed_at', 365, true)" >/dev/null
cold_device=urn:ngsi-ld:Device:smoke-cold
scorpio_count() {
  curl -s -H 'NGSILD-Tenant: xa-a' -H 'Accept: application/json' \
    "http://127.0.0.1:${SCORPIO_PORT:-9090}/ngsi-ld/v1/temporal/entities/$cold_device?attrs=humidity&lastN=1000" |
    jq '[.humidity] | flatten | map(select(. != null)) | length'
}
cold_before=$(scorpio_count)
curl -s -o /dev/null -X POST "http://127.0.0.1:${SCORPIO_PORT:-9090}/ngsi-ld/v1/entityOperations/upsert" \
  -H 'Content-Type: application/json' -H 'NGSILD-Tenant: xa-a' \
  -d "[{\"id\":\"$cold_device\",\"type\":\"Device\",\"humidity\":{\"type\":\"Property\",\"value\":$((RANDOM % 40 + 41)),
\"observedAt\":\"$(date -u -d '-2 minutes' +%Y-%m-%dT%H:%M:%SZ)\"}}]"
# Lịch sử của Scorpio có sau lệnh ghi khoảng 2,5 giây (ADR 0018): chờ lần đo vừa rồi vào lịch sử, tối đa 15 giây.
for _ in $(seq 1 30); do
  [[ "$(scorpio_count)" -gt "${cold_before:-0}" ]] 2>/dev/null && break
  sleep 0.5
done
cold_count() { cold query "SELECT count(*) AS n FROM $1" | grep -oE '│ +[0-9]+ +│' | tr -dc '0-9'; }
closed_before=$(cold_count "closed_all WHERE app = 'cold-smoke'")
# Chỉ giữ dòng JSON: khi image chưa có, compose in cả log dựng image ra stdout trước báo cáo.
report=$(cold run --audit-days 0 --readings-days 0 | grep '^{' || true)
entry() { jq -sc --arg s "$1" '.[] | select(.source == $s)' <<<"$report"; }
check "Kho lạnh theo lịch: lần chạy ghi core.cold_runs, mọi nguồn kiểm băm qua" \
  "$(sql -c "SELECT ok AND finished_at IS NOT NULL FROM core.cold_runs ORDER BY id DESC LIMIT 1")" t
check "Dữ liệu đã đóng: hai dòng quá hạn xuất, kiểm băm, xóa khỏi CSDL" \
  "$(entry cold-smoke/closed_rows | jq -c '[.rows, .deleted, .verified]')" "[2,2,true]"
check "Dòng vừa đóng ở lại CSDL nóng" "$(sql -c "SELECT count(*) FROM app_cold_smoke.closed_rows")" 1
check "Truy vấn gộp dữ liệu đã đóng vẫn đếm đủ sau khi xóa khỏi CSDL" \
  "$(cold_count "closed_all WHERE app = 'cold-smoke'")" "$closed_before"
check "Số đo của xa-a xuất sang kho lạnh và kiểm băm" \
  "$(entry readings/xa-a | jq -r '.verified == true and .rows >= 1')" true
check "Truy vấn gộp số đo đếm bằng lịch sử của Scorpio" \
  "$(cold_count "readings_all WHERE entity_id = '$cold_device'")" "$(scorpio_count)"
check "Kho lạnh: mọi tệp xuất đọc lại khớp băm (cold verify)" \
  "$(cold verify >/dev/null && echo khớp || echo lệch)" khớp
again=$(cold run --audit-days 0 --readings-days 0 | grep '^{' || true)
check "Lần chạy thứ hai không xuất lại dòng đã đóng nào" \
  "$(jq -s '[.[] | select(.source | contains("/")) | select(.source | startswith("readings/") | not) | .rows] | add // 0' \
    <<<"$again")" 0

# Kho dữ liệu (ADR 0095): lần chạy trên đã dựng bảng tổng hợp sau khi xuất. Đọc qua cổng (/v1/lake) bằng token mới vì
# token lấy đầu bài có thể đã hết hạn: user.a chỉ thấy số của xa-a, leader.tinh (rollup_reader) thấy số của đơn vị con,
# user.b không thấy gì của xa-a và không đọc được đơn vị con; dòng gốc chỉ quản trị đơn vị đọc, băm tính lại khớp.
check "Bảng tổng hợp dựng sau lần chạy, mọi bảng không lỗi" \
  "$(jq -sc '[.[] | select(.source | startswith("lake.")) | .verified] | [length, all]' <<<"$report")" '[3,true]'
lake="$base/v1/lake"
span="from=$(date -u -d '-2 days' +%F)&to=$(date -u -d '+2 days' +%F)"
lake_get() { curl -s -H "Authorization: Bearer $1" "$lake/$2"; }
lake_a=$(lake_get "$(token user.a)" "aggregates/readings_daily?$span")
check "Kho dữ liệu: user.a chỉ nhận số của xa-a, có thiết bị vừa đo" \
  "$(jq -c --arg d "$cold_device" '[([.rows[].tenant_id] | unique), any(.rows[]; .entity_id == $d)]' <<<"$lake_a")" \
  '[["xa-a"],true]'
lake_leader=$(lake_get "$(token leader.tinh)" "aggregates/readings_daily?scope=children&$span")
check "Kho dữ liệu: leader.tinh đọc số của đơn vị con, thiết bị vừa đo thuộc xa-a" \
  "$(jq -c --arg d "$cold_device" '[([.rows[].tenant_id] | unique | . - ["xa-a", "xa-b"]),
    ([.rows[] | select(.entity_id == $d) | .tenant_id] | unique)]' <<<"$lake_leader")" '[[],["xa-a"]]'
user_b_lake=$(token user.b)
check "Kho dữ liệu: user.b không nhận dòng nào của đơn vị khác" \
  "$(lake_get "$user_b_lake" "aggregates/readings_daily?$span" | jq '[.rows[] | select(.tenant_id != "xa-b")] | length')" 0
check "Kho dữ liệu: user.b không có rollup_reader thì không đọc được đơn vị con" \
  "$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $user_b_lake" \
    "$lake/aggregates/readings_daily?scope=children")" 403
check "Kho dữ liệu: cán bộ không đọc được dòng gốc đã lưu trữ" \
  "$(curl -s -o /dev/null -w '%{http_code}' -H "Authorization: Bearer $(token user.a)" \
    "$lake/archive/rows?source=readings")" 403
admin_lake=$(token admin.a)
raw=$(lake_get "$admin_lake" "archive/rows?source=readings&size=100")
check "Kho dữ liệu: admin.a đọc lần đo đã lưu trữ của xa-a, băm tính lại khớp" \
  "$(jq -c --arg d "$cold_device" '[.rows[] | select(.key | startswith($d)) | .row_ok] | unique' <<<"$raw")" '[true]'
check "Kho dữ liệu: đọc lại tệp đã lưu trữ khớp SHA-256 và băm từng dòng" \
  "$(lake_get "$admin_lake" "archive/files/$(jq '.files[0].id' <<<"$raw")/check" | jq -r .ok)" true
sql -c "DELETE FROM core.cold_sources WHERE app = 'cold-smoke'; DROP SCHEMA app_cold_smoke CASCADE" >/dev/null

# Trang "Người dùng" (ADR 0097): admin.a tạo tài khoản ở xa-a, gán người duyệt, khóa; không sửa được tài khoản của xa-b
# và vai trò của chính mình; danh bạ core.users đọc qua Hasura chỉ có người cùng đơn vị. Tài khoản thử xóa bằng API
# quản trị của Keycloak ở cuối, rồi đồng bộ lại danh bạ để dòng của nó cũng mất.
users_api() { # TOKEN PHƯƠNG_THỨC ĐƯỜNG [THÂN]: mã HTTP, tab, thân phản hồi
  curl -s -w '\t%{http_code}' -X "$2" -H "Authorization: Bearer $1" -H 'Content-Type: application/json' \
    ${4:+-d "$4"} "$base/v1/workflow/users$3" | awk -F'\t' '{print $NF "\t" $1}'
}
admin_a=$(token admin.a)
# Token mới: các bài phía trên chạy lâu hơn thời hạn token lấy ở đầu smoke.
user_a_fresh=$(token user.a)
smoke_user="smoke.user.$(date +%s)"
created=$(users_api "$admin_a" POST "" "{\"username\":\"$smoke_user\",\"display_name\":\"Smoke $smoke_user\"}")
smoke_sub=$(cut -f2 <<<"$created" | jq -r '.user.sub // empty' 2>/dev/null || true)
check "Quản trị xã tạo tài khoản ở xã mình, nhận mật khẩu tạm một lần" \
  "$(cut -f1 <<<"$created") $(cut -f2 <<<"$created" | jq -r '(.password | length) > 10')" "201 true"
if [[ -n "$smoke_sub" ]]; then
  check "Tài khoản mới phải đổi mật khẩu ở lần đăng nhập đầu" \
    "$(kc get "users/$smoke_sub" -r mortise | jq -c .requiredActions)" '["UPDATE_PASSWORD"]'
  check "Quản trị xã gán vai trò người duyệt" \
    "$(users_api "$admin_a" PUT "/$smoke_sub/roles" '{"roles":["user","manager"],"otp_required":false}' |
      cut -f2 | jq -r '.roles | index("manager") != null')" true
  check "Quản trị xã khóa tài khoản" \
    "$(users_api "$admin_a" PUT "/$smoke_sub/enabled" '{"enabled":false}' | cut -f2 | jq -r .enabled)" false
  check "Danh bạ của xa-a có tài khoản vừa khóa, vai trò người duyệt" \
    "$(curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $user_a_fresh" -H 'Content-Type: application/json' \
      -d "{\"query\":\"{ core_users(where: {sub: {_eq: \\\"$smoke_sub\\\"}}) { enabled roles } }\"}" |
      jq -c '.data.core_users[0] | [.enabled, (.roles | index("manager") != null)]')" '[false,true]'
  check "Quản trị xã có một dòng nhật ký cho mỗi lần sửa" \
    "$(sql -c "SELECT string_agg(action, ',' ORDER BY id) FROM core.user_admin_changes WHERE target = '$smoke_sub'")" \
    "create,roles,disable"
  check "Nhật ký quản lý tài khoản không chứa mật khẩu tạm" \
    "$(sql -c "SELECT count(*) FROM core.user_admin_changes WHERE target = '$smoke_sub' \
      AND (before::text ILIKE '%password%' OR after::text ILIKE '%password%')")" 0
fi
user_b_sub=$(kc get users -r mortise -q username=user.b -q exact=true --fields id --format csv --noquotes)
admin_a_sub=$(kc get users -r mortise -q username=admin.a -q exact=true --fields id --format csv --noquotes)
check "Quản trị xa-a không khóa được tài khoản của xa-b, không tự đổi vai trò của mình" \
  "$(users_api "$admin_a" PUT "/$user_b_sub/enabled" '{"enabled":false}' | cut -f1) \
$(users_api "$admin_a" PUT "/$admin_a_sub/roles" '{"roles":["user","tenant_admin","manager"],"otp_required":false}' |
    cut -f1)" "404 403"
check "Tài khoản của xa-b vẫn mở, admin.a vẫn không có vai trò người duyệt" \
  "$(kc get "users/$user_b_sub" -r mortise | jq -r .enabled) \
$(kc get "users/$admin_a_sub/role-mappings/realm" -r mortise | jq -r 'map(.name) | index("manager") == null')" "true true"
check "Cán bộ không xem được danh sách tài khoản" "$(users_api "$user_a_fresh" GET "" | cut -f1)" 403
check "Danh bạ qua Hasura của user.a chỉ có người của xa-a" \
  "$(curl -fsS -X POST "$base/v1/graphql" -H "Authorization: Bearer $user_a_fresh" -H 'Content-Type: application/json' \
    -d '{"query":"{ core_users { tenant_id } }"}' | jq -c '[.data.core_users[].tenant_id] | unique')" '["xa-a"]'
if [[ -n "$smoke_sub" ]]; then
  kc delete "users/$smoke_sub" -r mortise
  docker compose exec -T workflow-api python -m app.users_sync >/dev/null
  check "Xóa tài khoản thử rồi đồng bộ thì danh bạ không còn dòng của nó" \
    "$(sql -c "SELECT count(*) FROM core.users WHERE sub = '$smoke_sub'")" 0
fi

exit $fail
