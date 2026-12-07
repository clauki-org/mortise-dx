#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Nạp dữ liệu demo và cấu hình cần cho lõi chạy, theo thứ tự:
# - Keycloak: client kiểm thử, các tài khoản dịch vụ, địa chỉ của giao diện, tên và theme trang đăng nhập, luồng
#   OTP, tài khoản demo, chính sách đăng nhập theo tenant.
# - Tenant demo: "Tỉnh Thanh Lam" và hai xã của tỉnh, cộng tenant của mẫu cài.
# - Quyền Hasura, bảng phân cấp và quy trình mẫu, luật ngưỡng, văn bản và mục menu mẫu của lõi.
# - Tài khoản MQTT của thiết bị demo, danh bạ người dùng (users-sync), danh sách ứng dụng của trang chào.
# Chạy lại nhiều lần không lỗi.
set -euo pipefail
cd "$(dirname "$0")/.."
# .env do `make env` sinh ra và không có trong repo, nên shellcheck không đọc theo.
set -a
# shellcheck source=/dev/null
source .env
set +a

kc() { docker compose exec -T keycloak /opt/keycloak/bin/kcadm.sh "$@"; }

kc config credentials --server http://localhost:8080/auth --realm master \
  --user admin --password "$KEYCLOAK_ADMIN_PASSWORD" >/dev/null 2>&1

# Mọi người dùng mới đều có vai trò `user` (Hasura cần vai trò này trong token).
# Keycloak bỏ qua defaultRole khi import realm nên gán ở đây.
kc add-roles -r mortise --rname default-roles-mortise --rolename user >/dev/null

# Bản cài thật đặt MORTISE_DEMO_ACCOUNTS=off (ADR 0109): không client nhận mật khẩu trực tiếp, tài khoản demo của lõi
# bị khóa ở vòng lặp tài khoản bên dưới. Đọc ở đây để giá trị lạ dừng seed trước khi đổi gì.
demo_accounts="${MORTISE_DEMO_ACCOUNTS:-on}"
if [[ "$demo_accounts" != on && "$demo_accounts" != off ]]; then
  echo "MORTISE_DEMO_ACCOUNTS trong .env phải là on hay off, đang là '$demo_accounts'" >&2
  exit 1
fi

# Client chỉ dùng cho smoke và CI: còn bật password grant để lấy token bằng lệnh, không có redirect URI nên không
# dùng được cho đăng nhập qua trình duyệt. Tạo ở seed chứ không nằm trong tệp realm, để bản cài thật không có client
# nào nhận mật khẩu trực tiếp (ADR 0006). Mapper chép từ client giao diện để token mang cùng claim `tenant` và `amr`
# (ADR 0011); tạo lại mỗi lần seed để luôn khớp khi mapper của client giao diện đổi.
test_client=$(kc get clients -r mortise -q clientId=mortise-test --fields id --format csv --noquotes)
[[ -z "$test_client" ]] || kc delete "clients/$test_client" -r mortise
if [[ "$demo_accounts" == on ]]; then
  kc get clients -r mortise -q clientId=mortise-web | jq '.[0] | {
      clientId: "mortise-test", name: "Mortise DX smoke and CI", enabled: true, publicClient: true,
      standardFlowEnabled: false, implicitFlowEnabled: false, directAccessGrantsEnabled: true,
      redirectUris: [], webOrigins: [], protocolMappers: (.protocolMappers | map(del(.id)))
    }' | kc create clients -r mortise -f - -i >/dev/null
  echo "keycloak: client kiểm thử mortise-test"
else
  echo "keycloak: MORTISE_DEMO_ACCOUNTS=off, không có client kiểm thử mortise-test"
fi

# Tài khoản dịch vụ của iot-bridge (ADR 0017): mở hồ sơ khi số đo vượt ngưỡng, qua workflow-api, thay cho tenant ghi ở
# header. Chỉ bật client credentials, nên chỉ ai giữ IOT_BRIDGE_CLIENT_SECRET mới lấy được token mang azp này. Tạo ở
# seed để secret lấy từ .env. Đã có thì cập nhật chứ không xóa rồi tạo lại: tạo lại đổi `sub` của tài khoản dịch vụ, mà
# workflow-api chống mở trùng theo `sub` đó, nên hồ sơ còn mở từ trước sẽ bị mở thêm lần nữa.
bridge_spec=$(jq -n --arg secret "$IOT_BRIDGE_CLIENT_SECRET" '{
    clientId: "mortise-iot-bridge", name: "Mortise DX iot-bridge (dịch vụ)", enabled: true, publicClient: false,
    secret: $secret, serviceAccountsEnabled: true, standardFlowEnabled: false, implicitFlowEnabled: false,
    directAccessGrantsEnabled: false, redirectUris: [], webOrigins: []
  }')
bridge_client=$(kc get clients -r mortise -q clientId=mortise-iot-bridge --fields id --format csv --noquotes)
if [[ -z "$bridge_client" ]]; then
  kc create clients -r mortise -f - <<<"$bridge_spec" >/dev/null
else
  kc update "clients/$bridge_client" -r mortise -f - <<<"$bridge_spec" >/dev/null
fi
# Tài khoản dịch vụ nhận vai trò mặc định của realm, trong đó có `user`; bỏ đi để token này không được Hasura hay dịch
# vụ khác coi là một người dùng. Đã bỏ ở lần seed trước thì lệnh không làm gì.
kc remove-roles -r mortise --uusername service-account-mortise-iot-bridge --rolename default-roles-mortise
echo "keycloak: tài khoản dịch vụ mortise-iot-bridge"

# Tài khoản dịch vụ của workflow-api cho thông báo trong ứng dụng (ADR 0073): đọc ai trong group của tenant giữ vai trò
# của bước. Chỉ quyền đọc người dùng và group của realm-management, không quyền sửa; workflow-api không giữ mật khẩu
# quản trị Keycloak. Cập nhật chứ không tạo lại, như mortise-iot-bridge. .env cũ chưa có WORKFLOW_CLIENT_SECRET thì bỏ
# qua và báo: workflow-api vẫn chạy, chỉ không báo theo vai trò.
if [[ -n "${WORKFLOW_CLIENT_SECRET:-}" ]]; then
  workflow_spec=$(jq -n --arg secret "$WORKFLOW_CLIENT_SECRET" '{
      clientId: "mortise-workflow-api", name: "Mortise DX workflow-api (dịch vụ, chỉ đọc người dùng)", enabled: true,
      publicClient: false, secret: $secret, serviceAccountsEnabled: true, standardFlowEnabled: false,
      implicitFlowEnabled: false, directAccessGrantsEnabled: false, redirectUris: [], webOrigins: []
    }')
  workflow_client=$(kc get clients -r mortise -q clientId=mortise-workflow-api --fields id --format csv --noquotes)
  if [[ -z "$workflow_client" ]]; then
    kc create clients -r mortise -f - <<<"$workflow_spec" >/dev/null
  else
    kc update "clients/$workflow_client" -r mortise -f - <<<"$workflow_spec" >/dev/null
  fi
  kc add-roles -r mortise --uusername service-account-mortise-workflow-api --cclientid realm-management \
    --rolename view-users --rolename query-groups >/dev/null
  # Như iot-bridge: token của tài khoản này không được Hasura hay dịch vụ khác coi là một người dùng.
  kc remove-roles -r mortise --uusername service-account-mortise-workflow-api --rolename default-roles-mortise
  echo "keycloak: tài khoản dịch vụ mortise-workflow-api (chỉ đọc người dùng)"
else
  echo "keycloak: .env chưa có WORKFLOW_CLIENT_SECRET, chạy \`make env\` rồi \`make seed\` để bật thông báo theo vai trò" >&2
fi

# Tài khoản dịch vụ của trang "Đăng nhập" (ADR 0079): workflow-api gán, gỡ otp_required và passkey_allowed trên group
# của tenant thay cho quản trị org, như scripts/tenant-login.sh. Keycloak không có quyền hẹp hơn manage-users cho việc
# gán vai trò lên group, nên tách client riêng khỏi mortise-workflow-api: lần quét thông báo không cầm quyền ghi, và
# sự kiện quản trị của Keycloak ghi rõ client nào đã đổi. view-clients để tìm vai trò của mortise-web. Secret chỉ nằm
# trong .env và biến môi trường của workflow-api. .env cũ chưa có secret thì bỏ qua và báo: trang báo chưa cấu hình.
if [[ -n "${LOGIN_POLICY_CLIENT_SECRET:-}" ]]; then
  login_spec=$(jq -n --arg secret "$LOGIN_POLICY_CLIENT_SECRET" '{
      clientId: "mortise-login-policy", name: "Mortise DX trang Đăng nhập (dịch vụ, gán vai trò cho group)",
      enabled: true, publicClient: false, secret: $secret, serviceAccountsEnabled: true, standardFlowEnabled: false,
      implicitFlowEnabled: false, directAccessGrantsEnabled: false, redirectUris: [], webOrigins: []
    }')
  login_client=$(kc get clients -r mortise -q clientId=mortise-login-policy --fields id --format csv --noquotes)
  if [[ -z "$login_client" ]]; then
    kc create clients -r mortise -f - <<<"$login_spec" >/dev/null
  else
    kc update "clients/$login_client" -r mortise -f - <<<"$login_spec" >/dev/null
  fi
  kc add-roles -r mortise --uusername service-account-mortise-login-policy --cclientid realm-management \
    --rolename manage-users --rolename view-users --rolename query-groups --rolename view-clients \
    --rolename query-clients >/dev/null
  kc remove-roles -r mortise --uusername service-account-mortise-login-policy --rolename default-roles-mortise
  echo "keycloak: tài khoản dịch vụ mortise-login-policy (gán vai trò đăng nhập cho group của tenant)"
else
  echo "keycloak: .env chưa có LOGIN_POLICY_CLIENT_SECRET, chạy \`make env\` rồi \`make seed\` để mở trang Đăng nhập" >&2
fi

# Tài khoản dịch vụ của trang "Người dùng" (ADR 0097): workflow-api tạo tài khoản trong group của tenant, gán, gỡ vai
# trò, khóa, mở và đặt mật khẩu tạm thay cho quản trị đơn vị, rồi ghi danh bạ core.users. manage-users là quyền hẹp nhất
# Keycloak có cho các việc đó; client tách khỏi hai client trên để sự kiện quản trị ghi rõ trang nào đã đổi.
# view-clients, query-clients để tìm vai trò otp_required của mortise-web; query-groups, query-users để đọc group và
# thành viên. .env cũ chưa có secret thì bỏ qua và báo: trang báo chưa cấu hình.
if [[ -n "${USER_ADMIN_CLIENT_SECRET:-}" ]]; then
  user_admin_spec=$(jq -n --arg secret "$USER_ADMIN_CLIENT_SECRET" '{
      clientId: "mortise-user-admin", name: "Mortise DX trang Người dùng (dịch vụ, quản lý tài khoản của đơn vị)",
      enabled: true, publicClient: false, secret: $secret, serviceAccountsEnabled: true, standardFlowEnabled: false,
      implicitFlowEnabled: false, directAccessGrantsEnabled: false, redirectUris: [], webOrigins: []
    }')
  user_admin_client=$(kc get clients -r mortise -q clientId=mortise-user-admin --fields id --format csv --noquotes)
  if [[ -z "$user_admin_client" ]]; then
    kc create clients -r mortise -f - <<<"$user_admin_spec" >/dev/null
  else
    kc update "clients/$user_admin_client" -r mortise -f - <<<"$user_admin_spec" >/dev/null
  fi
  kc add-roles -r mortise --uusername service-account-mortise-user-admin --cclientid realm-management \
    --rolename manage-users --rolename view-users --rolename query-users --rolename query-groups \
    --rolename view-clients --rolename query-clients >/dev/null
  kc remove-roles -r mortise --uusername service-account-mortise-user-admin --rolename default-roles-mortise
  echo "keycloak: tài khoản dịch vụ mortise-user-admin (quản lý tài khoản của đơn vị)"
else
  echo "keycloak: .env chưa có USER_ADMIN_CLIENT_SECRET, chạy \`make env\` rồi \`make seed\` để mở trang Người dùng" >&2
fi

# Địa chỉ đăng nhập của client giao diện theo URL công khai hiện tại: tệp realm chỉ được nạp khi Keycloak khởi động lần
# đầu, nên bản cài đổi MORTISE_PUBLIC_URL sau đó (ví dụ sang tinh.localhost khi chạy hai bản cài, ADR 0058) mà không
# đặt lại ở đây thì Keycloak từ chối redirect URI mới. Danh sách ghi đè chứ không cộng dồn, để URL cũ không còn đăng
# nhập được. Máy chủ phát triển giao diện (Vite) chạy ở địa chỉ khác URL công khai, nên nhận thêm địa chỉ đó; chỉ khi
# bản cài chạy trên máy cục bộ (URL công khai là localhost hay *.localhost), để seed chạy nhầm trên máy chủ thật không
# mở thêm địa chỉ đăng nhập.
web_client=$(kc get clients -r mortise -q clientId=mortise-web --fields id --format csv --noquotes)
public_url="${MORTISE_PUBLIC_URL:-http://localhost:9080}"
web_urls=("$public_url")
if [[ "$public_url" =~ ^http://(([a-z0-9-]+\.)*localhost|127\.0\.0\.1)(:|/|$) ]]; then
  web_urls+=("${WEB_DEV_URL:-http://localhost:5173}")
fi
kc get "clients/$web_client" -r mortise | jq '$ARGS.positional as $u |
    {redirectUris: ($u | map(. + "/*")), webOrigins: $u,
      attributes: (.attributes + {"post.logout.redirect.uris": ($u | map(. + "/*") | join("##"))})}' \
  --args "${web_urls[@]}" | kc update "clients/$web_client" -r mortise -f - >/dev/null
echo "keycloak: mortise-web đăng nhập được từ ${web_urls[*]}"

# Tên org trên trang đăng nhập của Keycloak lấy từ thương hiệu của bản cài (MORTISE_BRANDING_DIR, ADR 0043), để hai
# bản cài cạnh nhau không cùng hiện "Mortise DX". Đặt ở seed vì tệp realm chỉ nạp ở lần khởi động đầu và mỗi bản cài
# có Keycloak riêng. displayNameHtml ghi chữ đã thoát HTML: Keycloak ưu tiên trường này, và để nguyên giá trị cũ thì
# tên cũ vẫn hiện. Logo không đưa vào đây mà do theme đăng nhập vẽ (bên dưới).
brand_file="${MORTISE_BRANDING_DIR:-./platform/web/brand}/branding.json"
if ! org_name=$(jq -er '.name | select(type == "string" and test("\\S"))' "$brand_file"); then
  echo "Không đọc được tên org từ $brand_file; sửa MORTISE_BRANDING_DIR trong .env hay tệp đó rồi chạy lại make seed" >&2
  exit 1
fi
# Org chạy bản cài, người đổi thương hiệu (MORTISE_ORG_TENANT, ADR 0108). make install đặt biến; bản cài nâng cấp qua
# make env và make seed (deploy/pull-deploy.sh) có biến trống, và không được đoán là tenant demo của lõi: tài khoản demo
# admin.tinh có ở mọi bản cài, kể cả bản cài công ty. Biến trống thì suy ra: mẫu cài có tenant thì là tenant đầu tiên,
# mẫu không có tenant (chinh-quyen) thì là tinh-mau như make install; không có mẫu mà CSDL có đúng một tenant gốc ngoài
# tenant demo thì là tenant đó. Không có tenant gốc nào ngoài tenant demo là bản cài demo thuần (make up và make seed,
# bài e2e của CI): tinh-mau, vì không có org nào khác để admin.tinh chiếm quyền. Suy ra được thì ghi vào .env và dựng
# lại workflow-api để nhận biến; không (nhiều tenant gốc riêng) thì để trống, trang báo bản cài chưa khai org.
# tinh-khac không còn là tenant demo (ADR 0116) nhưng bản cài dựng trước đó còn dòng của nó trong core.tenants; bỏ khỏi
# danh sách này thì bản cài đó bị đoán org là tinh-khac.
demo_roots=(tinh-mau tinh-khac)
preset_first=""
if [[ -n "${MORTISE_PRESET:-}" ]]; then
  preset_first=$(uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/preset.py tenants "$MORTISE_PRESET" |
    head -1 | cut -f1)
fi
if [[ -z "${MORTISE_ORG_TENANT:-}" ]]; then
  org_guess=""
  if [[ -n "${MORTISE_PRESET:-}" ]]; then
    org_guess=${preset_first:-tinh-mau}
  else
    roots=$(docker compose exec -T postgres psql -qAtX -U postgres -d mortise \
      <<<"SELECT id FROM core.tenants WHERE parent_id IS NULL AND id NOT IN ('${demo_roots[0]}', '${demo_roots[1]}')" \
      2>/dev/null) || roots="?"
    # Đọc CSDL lỗi thì không đoán: chuỗi rỗng ở đây nghĩa là bản cài demo thuần, không phải lỗi.
    if [[ "$roots" == "?" ]]; then
      :
    elif [[ -z "$roots" ]]; then
      org_guess=${demo_roots[0]}
    elif [[ "$roots" != *$'\n'* ]]; then
      org_guess=$roots
    fi
  fi
  if [[ -n "$org_guess" ]]; then
    tmp_env=$(mktemp .env.seed.XXXXXX)
    { grep -v '^MORTISE_ORG_TENANT=' .env; printf 'MORTISE_ORG_TENANT=%s\n' "$org_guess"; } >"$tmp_env"
    chmod 600 "$tmp_env"
    mv "$tmp_env" .env
    MORTISE_ORG_TENANT=$org_guess
    export MORTISE_ORG_TENANT
    scripts/compose.sh up -d --wait workflow-api
    echo ".env: MORTISE_ORG_TENANT=$org_guess (org đổi thương hiệu trên trang Thương hiệu)"
  else
    echo "Chưa khai org của bản cài: đặt MORTISE_ORG_TENANT=<tenant gốc> trong .env rồi make up để mở trang" \
      "Thương hiệu" >&2
  fi
elif [[ " ${demo_roots[*]} " == *" $MORTISE_ORG_TENANT "* && -n "$preset_first" && "$preset_first" != "$MORTISE_ORG_TENANT" ]]; then
  echo "CẢNH BÁO: MORTISE_ORG_TENANT=$MORTISE_ORG_TENANT là tenant demo của lõi, mẫu cài $MORTISE_PRESET khai tenant" \
    "$preset_first: quản trị $MORTISE_ORG_TENANT đang đổi được thương hiệu của bản cài. Sửa .env thành" \
    "MORTISE_ORG_TENANT=$preset_first rồi make up." >&2
fi

# Quản trị org đã đổi thương hiệu trên giao diện (ADR 0108) thì tên trong CSDL thắng tệp. Trang "Thương hiệu" không cầm
# quyền quản trị Keycloak, nên tên trên trang đăng nhập chỉ đổi ở đây, lần make seed sau khi lưu; seed chạy lại sau mỗi
# lần dựng (deploy/pull-deploy.sh). Bảng chưa có (lõi cũ) thì dùng tệp.
if [[ -n "${MORTISE_ORG_TENANT:-}" ]]; then
  # Hỏi bảng có chưa trước: lỗi khác (CSDL không chạy, sai quyền) phải dừng seed, không lặng lẽ dùng tên trong tệp.
  has_table=$(docker compose exec -T postgres psql -qAtX -U postgres -d mortise \
    -c "SELECT to_regclass('core.org_branding') IS NOT NULL")
  if [[ "$has_table" == t ]]; then
    edited_name=$(docker compose exec -T postgres psql -qAtX -U postgres -d mortise -v t="$MORTISE_ORG_TENANT" \
      <<<"SELECT branding ->> 'name' FROM core.org_branding WHERE tenant_id = :'t'")
    [[ -z "$edited_name" ]] || org_name=$edited_name
  fi
fi
kc update realms/mortise -s "displayName=$org_name" \
  -s "displayNameHtml=$(jq -rn --arg name "$org_name" '$name | @html')" >/dev/null
echo "keycloak: trang đăng nhập mang tên $org_name"

# Theme đăng nhập tiếng Việt mang màu và logo của bản cài (ADR 0076). Realm đã có thì --import-realm bỏ qua tệp realm,
# nên seed đặt lại các trường này cho bản cài dựng trước theme. Chỉ một ngôn ngữ: Keycloak xét cả Accept-Language
# của trình duyệt, nên có thêm "en" thì trình duyệt tiếng Anh có thể nhận trang tiếng Anh.
kc update realms/mortise -s loginTheme=mortise -s internationalizationEnabled=true \
  -s 'supportedLocales=["vi"]' -s defaultLocale=vi >/dev/null
# brand.css nằm trong checkout, thư mục theme gắn vào Keycloak chỉ đọc; mỗi bản cài là một checkout nên mỗi bản có
# tệp riêng (ADR 0058).
python3 scripts/login-brand.py "$brand_file" \
  core/keycloak/themes/mortise/login/resources/css/brand.css
echo "keycloak: trang đăng nhập dùng theme mortise, tiếng Việt, màu của $brand_file"

# Tài khoản tạo trên trang "Người dùng" hay "/setup" chỉ có tên hiển thị trong firstName (tách họ, tên thì Keycloak đảo
# thứ tự tên tiếng Việt) và email không bắt buộc. Hồ sơ mặc định của Keycloak đòi email và họ, nên lần đăng nhập đầu
# mọi tài khoản đó bị chặn ở trang "Cập nhật thông tin tài khoản". Bỏ bắt buộc của hai trường này; tên vẫn bắt buộc.
kc get users/profile -r mortise |
  jq '.attributes |= map(if .name == "email" or .name == "lastName" then del(.required) else . end)' |
  kc update users/profile -r mortise -f - >/dev/null
echo "keycloak: email và họ không bắt buộc ở lần đăng nhập đầu"

# username  tenant   vai trò thêm   otp nếu phải nhập OTP. admin.<x> quản trị một tenant (tenant_admin): gói dùng vai
# trò này để tenant tự sửa dữ liệu cấu hình của mình, ví dụ phân công cán bộ. admin.tinh sửa bảng phân cấp thẩm quyền
# của các xã con (ADR 0028), manager.tinh hoàn thành bước thuộc thẩm quyền của tỉnh trong hồ sơ của xã con (ADR 0029);
# admin2.a là quản trị xã Thanh Đông có otp_required, nhận được bước mà workflow-api gán cho tenant_admin theo bảng
# phân cấp; admin.a giữ đăng nhập bằng mật khẩu. manager luôn phải nhập OTP vì gộp otp_required. `key` chỉ gắn khóa OTP
# demo, không gán vai trò: user.b vẫn đăng nhập bằng mật khẩu, nhưng khi tenant xa-b bị đặt chính sách otp (make smoke
# đặt tạm, ADR 0040) thì nhập được mã, nên kiểm được chính sách đó mà không cần tenant demo riêng.
users=(
  "user.a  xa-a  -"
  "manager.a  xa-a  manager"
  "admin.a  xa-a  tenant_admin"
  "admin2.a  xa-a  tenant_admin  otp"
  "user.b  xa-b  -  key"
  "manager.b  xa-b  manager"
  "admin.b  xa-b  tenant_admin"
  "leader.tinh  tinh-mau  rollup_reader"
  "admin.tinh  tinh-mau  tenant_admin"
  "manager.tinh  tinh-mau  manager"
)
# Họ tên hiển thị của tài khoản demo (hư cấu): ghi vào firstName, lastName để trống, nên danh bạ core.users, chuông
# thông báo, người nhận việc hiện họ tên thay cho tên đăng nhập. Tên đăng nhập trong token (preferred_username) không
# đổi. Tài khoản không có ở đây (kể cả của mẫu cài không khai `name`) giữ tên "<tên đăng nhập> Demo".
declare -A display_names=(
  [user.a]="Trần Thị Mai"
  [manager.a]="Nguyễn Văn Hùng"
  [admin.a]="Lê Minh Quân"
  [admin2.a]="Phạm Thu Hà"
  [user.b]="Hoàng Văn Nam"
  [manager.b]="Đỗ Thị Lan"
  [admin.b]="Vũ Đức Anh"
  [leader.tinh]="Bùi Quang Huy"
  [admin.tinh]="Ngô Thanh Tùng"
  [manager.tinh]="Đặng Thị Hương"
)
# Tenant demo cho đăng nhập bằng Passkey (ADR 0042: user.b đăng nhập bằng Passkey, manager.b đăng nhập bằng Passkey rồi
# vẫn nhập OTP); tenant khác giữ chính sách mặc định. Không tenant demo nào bắt mọi tài khoản nhập OTP: make smoke đặt
# tạm chính sách đó cho xa-b rồi trả lại (ADR 0040, ADR 0116).
passkey_tenants=(xa-b)
# Tenant gốc và tài khoản demo của mẫu cài đã áp (MORTISE_PRESET, presets/<mẫu>/preset.yaml, ADR 0058), thêm vào tài
# khoản của lõi chứ không thay: `make smoke` và smoke của gói đăng nhập bằng tài khoản Tỉnh Thanh Lam. Tạo ở đây, trước
# khi deploy quy trình mẫu và trước khi cài gói, vì cả hai chỉ nạp cho tenant đã có trong core.tenants.
preset_tenants=()
# Số tài khoản của lõi ở đầu danh sách, trước tài khoản của mẫu: chỉ chúng bị khóa khi MORTISE_DEMO_ACCOUNTS=off.
core_users=${#users[@]}
if [[ -n "${MORTISE_PRESET:-}" ]]; then
  preset_py=(uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/preset.py)
  accounts=$("${preset_py[@]}" accounts "$MORTISE_PRESET")
  tenants=$("${preset_py[@]}" tenants "$MORTISE_PRESET")
  [[ -z "$accounts" ]] || mapfile -t -O "${#users[@]}" users <<<"$accounts"
  [[ -z "$tenants" ]] || mapfile -t preset_tenants <<<"$tenants"
  while IFS=$'\t' read -r username name; do
    [[ -z "$username" ]] || display_names[$username]=$name
  done < <("${preset_py[@]}" names "$MORTISE_PRESET")
fi

# Tệp realm chỉ được nạp khi Keycloak khởi động lần đầu. Bản cài dựng trước khi có vai trò rollup_reader và tenant
# cha (ADR 0016) thì tạo bù ở đây (group tạo bù trong vòng lặp dưới), để không phải `make reset`.
if ! kc get roles/rollup_reader -r mortise >/dev/null 2>&1; then
  kc create roles -r mortise -s name=rollup_reader \
    -s "description=Đọc số liệu tổng hợp của các tenant con (ADR 0016)" >/dev/null
fi

# Điều kiện OTP của hai luồng đăng nhập là vai trò otp_required của client mortise-web, và manager gộp vai trò đó
# (ADR 0011). Vai trò của client nằm ở resource_access của token, không ở realm_access, nên Hasura
# không cho chọn nó và workflow-api không coi nó là nhóm ứng viên. Bản cài dựng trước đó còn điều kiện theo manager:
# tạo bù vai trò, gộp vào manager và đổi điều kiện ở đây; chạy lại không đổi gì.
if ! kc get "clients/$web_client/roles/otp_required" -r mortise >/dev/null 2>&1; then
  kc create "clients/$web_client/roles" -r mortise -s name=otp_required \
    -s "description=Phải nhập OTP khi đăng nhập (ADR 0011, ADR 0028)" >/dev/null 2>&1
fi
kc add-roles -r mortise --rname manager --cclientid mortise-web --rolename otp_required >/dev/null
for flow in "browser-mfa%20approver%20otp" "direct-grant-mfa%20approver%20otp"; do
  kc get "authentication/flows/$flow/executions" -r mortise |
    jq -r '.[] | select(.providerId == "conditional-user-role") | .authenticationConfig' |
    while read -r config; do
      kc update "authentication/config/$config" -r mortise -s 'config.condUserRole=mortise-web.otp_required' \
        >/dev/null 2>&1
    done
done
echo "keycloak: luồng đăng nhập hỏi OTP người có otp_required (mọi manager)"
# Passkey là yếu tố đầu thay mật khẩu, trước bước OTP ở trên (ADR 0042); dựng bù trên realm đã dựng trước.
scripts/passkey-flow.sh

for i in "${!users[@]}"; do
  read -r username tenant role otp <<<"${users[$i]}"
  if [[ "$demo_accounts" == off ]] && ((i < core_users)); then
    user_id=$(kc get users -r mortise -q "username=$username" -q exact=true --fields id --format csv --noquotes)
    [[ -z "$user_id" ]] || kc update "users/$user_id" -r mortise -s enabled=false
    echo "keycloak: $username đã khóa (MORTISE_DEMO_ACCOUNTS=off)"
    continue
  fi
  if [[ -z "$(kc get users -r mortise -q "username=$username" -q exact=true --fields id --format csv --noquotes)" ]]; then
    kc create users -r mortise -s "username=$username" -s enabled=true \
      -s "email=$username@demo.invalid" -s emailVerified=true \
      -s "firstName=$username" -s "lastName=Demo" >/dev/null 2>&1
  fi
  kc set-password -r mortise --username "$username" --new-password "$DEMO_USER_PASSWORD" >/dev/null
  user_id=$(kc get users -r mortise -q "username=$username" -q exact=true --fields id --format csv --noquotes)
  # Ghi cả với tài khoản đã có, để bản cài dựng trước có họ tên mà không phải tạo lại tài khoản.
  if [[ -n "${display_names[$username]:-}" ]]; then
    # Qua JSON: kcadm bỏ qua `-s lastName=` rỗng, nên đuôi "Demo" của tài khoản cũ còn nguyên.
    kc update "users/$user_id" -r mortise \
      -b "$(jq -cn --arg name "${display_names[$username]}" '{firstName: $name, lastName: ""}')" >/dev/null
  fi
  group_id=$(kc get groups -r mortise -q "search=$tenant" --fields id,name --format csv --noquotes | awk -F, -v n="$tenant" '$2==n{print $1}')
  [[ -n "$group_id" ]] || group_id=$(kc create groups -r mortise -s "name=$tenant" -i)
  kc update "users/$user_id/groups/$group_id" -r mortise -s realm=mortise -s "userId=$user_id" -s "groupId=$group_id" -n >/dev/null
  if [[ "$role" != "-" ]]; then
    kc add-roles -r mortise --uusername "$username" --rolename "$role" >/dev/null
  fi
  if [[ "$otp" == otp ]]; then
    kc add-roles -r mortise --uusername "$username" --cclientid mortise-web --rolename otp_required >/dev/null
  fi
  # Người có otp_required, riêng hay qua tenant, phải nhập mã OTP khi đăng nhập (ADR 0011, ADR 0040). Gắn sẵn khóa từ
  # .env để demo và kiểm thử không phải quét mã QR; xóa khóa cũ trước để chạy lại seed không tích nhiều khóa. Người
  # dùng thật tự cài khi đăng nhập lần đầu. Nhãn "demo" là dấu để workflow-api chỉ điền sẵn mã OTP cho tài khoản
  # còn khóa chung này (user_keycloak.DEMO_OTP_LABEL, ADR 0113).
  if [[ "$role" == manager || "$otp" == otp || "$otp" == key ]]; then
    : "${DEMO_OTP_SECRET:?Thiếu DEMO_OTP_SECRET trong .env; chạy make env}"
    kc get "users/$user_id/credentials" -r mortise | jq -r '.[] | select(.type == "otp") | .id' |
      while read -r credential; do kc delete "users/$user_id/credentials/$credential" -r mortise; done
    jq -n --arg secret "$DEMO_OTP_SECRET" '{credentials: [{
        type: "otp", userLabel: "demo",
        secretData: ({value: $secret} | tojson),
        credentialData: ({subType: "totp", digits: 6, period: 30, counter: 0, algorithm: "HmacSHA1"} | tojson)
      }]}' | kc update "users/$user_id" -r mortise -f - >/dev/null
  fi
  echo "keycloak: $username, tenant $tenant, vai trò thêm: $role${otp:+, OTP}"
done
# Sau vòng lặp trên vì group của tenant có thể vừa được tạo ở đó. Lệnh tự bỏ qua khi tenant đã có chính sách, và cũng là
# đường áp chính sách cho realm đã dựng trước (tệp realm chỉ nạp lần đầu).
# Tài khoản demo tắt thì group của tenant demo có thể chưa có; chính sách của chúng chỉ phục vụ smoke.
if [[ "$demo_accounts" == on ]]; then
  for tenant in "${passkey_tenants[@]}"; do scripts/tenant-login.sh "$tenant" passkey; done
fi

# Tenant demo là dữ liệu, không phải lược đồ, nên nằm ở seed chứ không nằm trong migration:
# bản cài thật không được tự có tenant demo. Hai xã của "Tỉnh Thanh Lam", tỉnh hư cấu dùng cho demo, là con của
# tenant tỉnh (ADR 0016); cha phải có trước con vì khóa ngoại parent_id. Tên trùng tên group trong realm. Bản cài dựng
# trước ADR 0116 còn dòng, group và tài khoản của hai tenant demo cũ; seed không xóa chúng vì dữ liệu khác trỏ tới.
docker compose exec -T postgres psql -qX -v ON_ERROR_STOP=1 --username hasura --dbname mortise <<'SQL'
INSERT INTO core.tenants (id, name, parent_id) VALUES
    ('tinh-mau', 'Tỉnh Thanh Lam', NULL),
    ('xa-a', 'Xã Thanh Đông (Tỉnh Thanh Lam)', 'tinh-mau'),
    ('xa-b', 'Xã Thanh Tây (Tỉnh Thanh Lam)', 'tinh-mau')
ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name, parent_id = EXCLUDED.parent_id;
SQL
echo "postgres: tenant demo tinh-mau (cha), xa-a, xa-b"
for entry in "${preset_tenants[@]}"; do
  IFS=$'\t' read -r tenant name <<<"$entry"
  # Tên đặt trên trang /setup (ADR 0109) thắng tên trong mẫu: seed hay cài lại sau khi thiết lập không đổi tên org.
  docker compose exec -T postgres psql -qX -v ON_ERROR_STOP=1 --username hasura --dbname mortise \
    -v "id=$tenant" -v "name=$name" <<'SQL'
INSERT INTO core.tenants (id, name, parent_id) VALUES (:'id', :'name', NULL)
ON CONFLICT (id) DO UPDATE SET parent_id = NULL,
    name = CASE WHEN EXISTS (SELECT FROM core.setup_state s WHERE s.root_tenant_id = EXCLUDED.id
                             AND s.completed_at IS NOT NULL)
                THEN core.tenants.name ELSE EXCLUDED.name END;
SQL
  # Tenant của mẫu không khai tài khoản (mẫu có setup) chưa có group từ vòng lặp tài khoản; trang /setup tạo quản trị
  # đầu tiên trong group này.
  group_id=$(kc get groups -r mortise -q "search=$tenant" --fields id,name --format csv --noquotes | awk -F, -v n="$tenant" '$2==n{print $1}')
  [[ -n "$group_id" ]] || kc create groups -r mortise -s "name=$tenant" >/dev/null
  echo "postgres: tenant $tenant của mẫu cài $MORTISE_PRESET"
done

# Quyền dữ liệu của Hasura: áp tệp khai báo theo kiểu ghi đè, nên chạy lại seed cũng sửa được quyền đã bị đổi sai.
uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/hasura-metadata.py apply

# Bảng phân cấp mặc định của quy trình mẫu core-authority (ADR 0028), nạp trước khi deploy để hồ sơ đầu tiên đã có dòng
# để chọn. Chỉ thêm dòng chưa có: dòng đã sửa giữ nguyên khi seed lại; `make smoke` tự đặt lại dòng của nó.
uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/app-deploy.py authorities \
  --owner core contracts/examples/authority.example.yaml
# Quy trình mẫu dùng để kiểm thử lõi và khai báo bước của nó, cho mọi tenant có trong core.tenants; chung một bộ nạp
# với gói (scripts/app-deploy.py), nên chạy lại không deploy lại tệp không đổi. Ví dụ của hợp đồng viết cho
# core-approval nên cũng là khai báo của nó; khai báo của quy trình mẫu khác nằm cạnh BPMN. `make check-fast` đã kiểm
# tệp theo schema và theo BPMN.
uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/app-deploy.py workflows \
  --bpmn core/workflow/fixtures/*.bpmn20.xml \
  --steps contracts/examples/workflow.example.yaml core/workflow/fixtures/*.yaml
# Luật ngưỡng mẫu của lõi, mở core-approval; `make smoke` kiểm đường mở hồ sơ khi vượt ngưỡng bằng luật này.
uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/app-deploy.py rules \
  --owner core contracts/examples/threshold-rule.example.yaml
# Văn bản mẫu của lõi (hư cấu) cho trợ lý hỏi văn bản; `make smoke` kiểm mỗi tenant chỉ đọc được đoạn của mình.
uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/app-deploy.py knowledge \
  --owner core contracts/examples/knowledge.example.yaml contracts/examples/knowledge-amendment.example.yaml
# Mục menu mẫu của lõi (hỏi văn bản, hỏi dữ liệu) trên các văn bản đó, để thử trợ lý trên giao diện khi chưa gói
# nào khai văn bản; nạp cùng một lần vì bộ nạp xóa mục không có trong danh sách. Bản cài tắt nhóm này
# (MORTISE_SAMPLE_MENU=hidden, `sample_menu: false` của mẫu cài) vẫn nạp mục nhưng không đưa lên menu: xóa hẳn thì
# `make smoke` và lớp ghi đè cấu hình mất mục mà chúng kiểm.
case "${MORTISE_SAMPLE_MENU:-shown}" in
  shown) sample_menu=() ;;
  hidden) sample_menu=(--off-menu) ;;
  *)
    echo "MORTISE_SAMPLE_MENU trong .env phải là shown hay hidden, đang là '$MORTISE_SAMPLE_MENU'" >&2
    exit 1
    ;;
esac
uv run --quiet --no-project --with pyyaml==6.0.3 python scripts/app-deploy.py menu --owner core \
  "${sample_menu[@]}" scripts/core-menu.yaml
echo "flowable: quy trình đã sẵn sàng"

# Tài khoản MQTT của các thiết bị demo (ADR 0012), cùng mật khẩu DEMO_DEVICE_PASSWORD để bộ giả lập đăng nhập
# được. Danh sách thiết bị nằm ở devices/simulator/devices.yaml, chung với bộ giả lập.
: "${DEMO_DEVICE_PASSWORD:?Thiếu DEMO_DEVICE_PASSWORD trong .env; chạy make env}"
uv run --quiet --no-project --with pyyaml==6.0.3 python -c '
import sys, yaml
for entry in yaml.safe_load(open(sys.argv[1], encoding="utf-8")):
    print(entry["tenant"], entry["device"])
' devices/simulator/devices.yaml | while read -r tenant device; do
  scripts/device.sh add "$tenant" "$device" "$DEMO_DEVICE_PASSWORD" | sed 's/^/mosquitto: /'
done
# Danh sách thiết bị khác trong devices/simulator/ thuộc tenant của một mẫu cài (ví dụ dien-mat-troi.yaml cho `dmt`):
# chỉ cấp khi tenant đã có, vì bản cài không áp mẫu đó thì không có tenant, và device.sh dừng khi gặp tenant lạ.
for list in devices/simulator/*.yaml; do
  [[ "$list" == devices/simulator/devices.yaml ]] && continue
  uv run --quiet --no-project --with pyyaml==6.0.3 python -c '
import sys, yaml
for entry in yaml.safe_load(open(sys.argv[1], encoding="utf-8")):
    print(entry["tenant"], entry["device"])
' "$list" | while read -r tenant device; do
    known=$(docker compose exec -T postgres psql -qAtX -U postgres -d mortise -v t="$tenant" \
      <<<"SELECT count(*) FROM core.tenants WHERE id = :'t'")
    if [[ "$known" == 1 ]]; then
      scripts/device.sh add "$tenant" "$device" "$DEMO_DEVICE_PASSWORD" | sed 's/^/mosquitto: /'
    else
      echo "mosquitto: bỏ qua $device của $list, bản cài chưa có tenant $tenant"
    fi
  done
done

# Danh bạ người dùng (ADR 0097) sau khi đã có tài khoản và tenant demo. workflow-api dựng trước khi .env có
# USER_ADMIN_CLIENT_SECRET thì chưa có secret: báo cách sửa thay vì dừng cả seed, phần còn lại vẫn chạy được.
if ! docker compose exec -T workflow-api python -m app.users_sync; then
  echo "users-sync: chưa đồng bộ được danh bạ; chạy \`make up\` để workflow-api nhận secret mới rồi \`make users-sync\`" >&2
fi

# Danh sách ứng dụng công khai của trang chào (ADR 0077) sinh lại sau khi có tenant: gói còn bật hay không xét theo
# từng tenant gốc. Bật, tắt gói trên trang "Ứng dụng" không chạy bước này; make seed sinh lại.
scripts/welcome-apps.sh
