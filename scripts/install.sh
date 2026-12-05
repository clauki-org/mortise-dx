#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Dựng một bản cài theo mẫu presets/<mẫu>/preset.yaml bằng một lệnh (ADR 0058): kiểm mẫu, tạo .env, ghi mẫu và thư mục
# thương hiệu vào .env, dựng lõi, chạy Ollama và tải mô hình của trợ lý (trừ khi AI=off), chạy migration của gói đã cài (khi nâng cấp bản cài cũ), seed (gồm tenant và tài
# khoản của mẫu), cài các gói, nạp dữ liệu demo, áp cấu hình giao diện của org (ADR 0075), cấp mã thiết lập khi mẫu
# chờ thiết lập trên /setup (ADR 0109; mẫu đó mặc định tắt tài khoản demo của lõi). Mọi bước đều chạy lại được, nên lỗi giữa chừng thì sửa rồi chạy lại cả lệnh. Tên dự
# án compose, cổng và URL công khai không do mẫu quyết định mà nằm trong .env, đặt trước lần cài đầu (README, mục chạy
# hai bản cài).
# Gọi qua Makefile: make install PRESET=<mẫu>.
set -euo pipefail
cd "$(dirname "$0")/.."

preset="${1:-}"
if [[ ! "$preset" =~ ^[a-z0-9]+(-[a-z0-9]+)*$ || ! -f "presets/$preset/preset.yaml" ]]; then
  known=(presets/*/preset.yaml)
  known=("${known[@]#presets/}")
  echo "Cách dùng: make install PRESET=<mẫu>; mẫu có sẵn: ${known[*]%/preset.yaml}" >&2
  exit 1
fi
py=(uv run --quiet --no-project --with pyyaml==6.0.3 python)
# Trợ lý tại chỗ (ADR 0021): AI=on (mặc định) chạy Ollama và tải mô hình ghim; AI=off cho máy ít RAM hay bản cài dùng
# API mô hình bên ngoài, bật sau bằng make ai-up. Kiểm giá trị trước khi đụng tới .env.
ai="${AI:-on}"
if [[ "$ai" != on && "$ai" != off ]]; then
  echo "AI phải là on hay off, đang là '$ai'" >&2
  exit 1
fi

# set_env TÊN GIÁ_TRỊ: thay dòng của biến trong .env. Makefile và các script đọc .env bằng `sed -n 's/^TÊN=//p'`, nên
# ghi thêm một dòng trùng tên thay vì thay sẽ để hai giá trị cùng sống.
set_env() {
  local tmp
  tmp=$(mktemp .env.install.XXXXXX)
  if grep -q "^$1=" .env; then
    while IFS= read -r line; do
      [[ "$line" == "$1="* ]] && line="$1=$2"
      printf '%s\n' "$line"
    done <.env >"$tmp"
  else
    cat .env >"$tmp"
    printf '%s=%s\n' "$1" "$2" >>"$tmp"
  fi
  chmod 600 "$tmp"
  mv "$tmp" .env
}

# Dự án compose cùng tên đang chạy từ thư mục khác là bản cài khác trên cùng máy: cài tiếp ở đây sẽ dựng lại container
# của nó bằng cấu hình và mẫu của checkout này. Chỉ đọc danh sách dự án, không đụng container. CONFIRM=yes bỏ qua
# khi cố ý dựng lại bản cài đó từ một worktree khác của cùng repo.
check_project() {
  local project
  [[ "${CONFIRM:-}" != yes ]] || return 0
  project=$(docker compose config --format json | python3 -c 'import json, sys; print(json.load(sys.stdin)["name"])')
  docker compose ls --all --format json | python3 -c '
import json, os, sys
name, here = sys.argv[1], os.path.realpath("compose.yaml")
for running in json.load(sys.stdin):
    files = [os.path.realpath(f) for f in running["ConfigFiles"].split(",")]
    where = running["ConfigFiles"]
    if running["Name"] == name and here not in files:
        sys.exit(f"Dự án compose {name} đang chạy từ {where}. Đặt COMPOSE_PROJECT_NAME, "
                 "MORTISE_PORT, MORTISE_PUBLIC_URL và các cổng quản trị khác trong .env của checkout này, hoặc cài "
                 "từ checkout đang chạy dự án đó; cố ý dựng lại dự án này từ đây thì thêm CONFIRM=yes.")
' "$project"
}

scripts/contracts.sh preset "presets/$preset/preset.yaml"
"${py[@]}" scripts/preset.py check "$preset"
scripts/make-env.sh

# Mọi bước sau đọc cùng một .env: compose để biến môi trường thắng .env, còn seed.sh, app.sh nạp .env đè lên, nên một
# biến còn sót trong shell sẽ làm lõi dựng với URL này mà Keycloak được seed với URL khác.
load_env() {
  set -a
  # shellcheck source=/dev/null
  source .env
  set +a
}
load_env
check_project

plan=$("${py[@]}" scripts/preset.py plan "$preset")
branding=$(sed -n 's/^branding //p' <<<"$plan")
sample_menu=$(sed -n 's/^sample_menu //p' <<<"$plan")
mapfile -t packages < <(sed -n 's/^package //p' <<<"$plan")
mapfile -t demos < <(sed -n 's/^demo //p' <<<"$plan")
setup_root=$(sed -n 's/^setup //p' <<<"$plan")

# Thương hiệu là thư mục compose gắn vào container web lúc dựng, nên phải ghi trước `up`.
set_env MORTISE_PRESET "$preset"
set_env MORTISE_BRANDING_DIR "$branding"
# Ghi cả khi hiện (shown): cài lại bằng mẫu khác trên cùng .env thì giá trị hidden của mẫu trước không còn sót.
set_env MORTISE_SAMPLE_MENU "$sample_menu"
# Org chạy bản cài, người chỉnh thương hiệu (ADR 0108): tenant đầu tiên của mẫu, đều là tenant gốc
# (contracts/preset.schema.json). Mẫu không khai tenant (chinh-quyen) dùng tỉnh demo mà make seed tạo; seed suy ra
# theo cùng luật khi biến trống.
org_tenant=$("${py[@]}" scripts/preset.py tenants "$preset" | head -1 | cut -f1)
set_env MORTISE_ORG_TENANT "${org_tenant:-tinh-mau}"
echo ".env: MORTISE_PRESET=$preset, MORTISE_BRANDING_DIR=$branding, MORTISE_SAMPLE_MENU=$sample_menu," \
  "MORTISE_ORG_TENANT=$(sed -n 's/^MORTISE_ORG_TENANT=//p' .env)"
# Bản cài chờ thiết lập là bản cài thật của một org mới: tài khoản demo của lõi (mật khẩu chung trong .env) và client
# kiểm thử mortise-test nhận mật khẩu trực tiếp không được mở trên đó. Seed khóa chúng; `make smoke`, `make e2e` cần
# chúng nên không chạy được trên bản cài này. DEMO_ACCOUNTS=on giữ chúng khi cố ý kiểm thử trên bản cài trắng.
if [[ -n "$setup_root" ]]; then
  demo_accounts="${DEMO_ACCOUNTS:-off}"
  if [[ "$demo_accounts" != on && "$demo_accounts" != off ]]; then
    echo "DEMO_ACCOUNTS phải là on hay off, đang là '$demo_accounts'" >&2
    exit 1
  fi
  set_env MORTISE_DEMO_ACCOUNTS "$demo_accounts"
  if [[ "$demo_accounts" == off ]]; then
    echo ".env: MORTISE_DEMO_ACCOUNTS=off: tài khoản demo của lõi bị khóa, không có client mortise-test; make smoke," \
      "make e2e không chạy được trên bản cài này"
  else
    echo ".env: MORTISE_DEMO_ACCOUNTS=on (DEMO_ACCOUNTS=on): bản cài trắng giữ tài khoản demo của lõi để kiểm thử"
  fi
fi
load_env

scripts/compose.sh up -d --wait
# Mô hình sẵn sàng trước seed và cài gói, để véc-tơ của văn bản tính ngay khi nạp, không phải chạy make
# assistant-embed sau. Lần đầu tải khoảng 4,6 GB; lần sau Ollama chỉ kiểm digest.
if [[ "$ai" == on ]]; then
  scripts/ai.sh
else
  echo "AI=off: bỏ qua Ollama; trợ lý cần mô hình thì bật bằng make ai-up hay khai API trong .env"
fi
# Seed áp lại quyền Hasura của mọi gói đã cài theo tệp khai báo hiện tại. Bản cài cũ chạy code mới thì tệp có thể khai
# bảng mà migration mới của gói chưa tạo, và Hasura từ chối cả lô. Nên chạy migration của các gói đó trước. Bản cài
# mới chưa có gói nào đăng ký nên bước này không làm gì.
installed=$("${py[@]}" scripts/hasura-metadata.py installed)
for package in $installed; do scripts/app.sh "$package" migrate; done
scripts/seed.sh
for package in "${packages[@]}"; do scripts/app.sh "$package" install; done

for demo in "${demos[@]}"; do
  read -r package data <<<"$demo"
  if [[ -n "$data" ]]; then
    "${py[@]}" scripts/app-seed.py "apps/$package" "$data"
  else
    make -s seed-demo APP="$package"
  fi
done
# Cấu hình giao diện của org (ADR 0075) sau dữ liệu demo: trường tùy chỉnh bắt buộc áp trước thì trigger của bảng
# từ chối dòng demo thiếu trường đó. Ghi qua trigger kiểm của CSDL như khi quản trị org chỉnh trên giao diện.
"${py[@]}" scripts/preset-config.py apply "$preset"
echo "Đã cài mẫu $preset tại $MORTISE_PUBLIC_URL"
# Mẫu chờ thiết lập trên trình duyệt (ADR 0109): cấp mã sau cùng, khi gói đã cài và đã tắt, để trang /setup thấy đủ
# gói. Cài lại sau khi đã thiết lập thì lệnh chỉ báo /setup đã khóa.
if [[ -n "$setup_root" ]]; then
  scripts/setup-code.sh "$setup_root"
fi
