#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# `make vuln-scan` và cổng quét của release.yml (ADR 0098), bằng Trivy đã ghim (scripts/security-tool.sh).
#   config            quét Dockerfile của repo tìm cấu hình sai mức HIGH, CRITICAL. Dùng bộ luật đóng sẵn trong bản Trivy
#                     đã ghim (--skip-check-update), nên cùng repo thì cùng kết quả. Ngoại lệ ở scripts/trivy-ignore.yaml.
#                     Trivy không đọc compose.yaml, nên compose không được quét bước này.
#   images [image...] quét image đã dựng trong Docker tìm lỗ hổng HIGH, CRITICAL đã có bản sửa. Không nêu image thì quét
#                     image của mọi dịch vụ có `build` trong compose.yaml, đúng tên mà compose đặt cho bản dựng tại chỗ.
# Cơ sở dữ liệu lỗ hổng tải mới mỗi lần chạy và in ngày cập nhật: ghim nó thì bỏ sót lỗ hổng công bố sau ngày ghim.
set -euo pipefail
cd "$(dirname "$0")/.."

trivy=$(scripts/security-tool.sh trivy)
cache="${MORTISE_TOOLS:-$HOME/.cache/mortise-dx/tools}/trivy-cache"
common=(--cache-dir "$cache" --quiet --skip-version-check --severity "HIGH,CRITICAL" --exit-code 1)

scan_config() {
  echo "Quét cấu hình (Dockerfile) bằng bộ luật của Trivy $("$trivy" --version | sed -n 's/^Version: //p')"
  "$trivy" config "${common[@]}" --skip-check-update --ignorefile scripts/trivy-ignore.yaml . || {
    echo "Trivy thấy cấu hình sai mức HIGH, CRITICAL ở trên. Sửa Dockerfile, hay ghi ngoại lệ hẹp kèm lý do vào" \
      "scripts/trivy-ignore.yaml (ADR 0098)." >&2
    return 1
  }
}

# Tên image của dịch vụ có build, đọc từ compose như release.yml; thiếu .env thì đọc theo .env.example.
built_images() {
  local env_file=.env
  [[ -f "$env_file" ]] || env_file=.env.example
  docker compose --env-file "$env_file" --profile '*' config --format json | python3 -c 'import json, sys
for s in json.load(sys.stdin)["services"].values():
    if "build" in s: print(s["image"])'
}

scan_images() {
  local images=("$@") failed=() image
  if [[ ${#images[@]} -eq 0 ]]; then mapfile -t images < <(built_images); fi
  # Lỗi của docker compose trong process substitution không làm script dừng; danh sách rỗng nghĩa là chưa quét gì.
  [[ ${#images[@]} -gt 0 ]] ||
    { echo "Không đọc được image nào từ compose.yaml; kiểm docker compose config hay nêu IMAGES=\"...\"." >&2; return 1; }
  "$trivy" image --cache-dir "$cache" --quiet --download-db-only ||
    { echo "Không tải được cơ sở dữ liệu lỗ hổng của Trivy. Kiểm mạng tới mirror.gcr.io và ghcr.io." >&2; return 1; }
  "$trivy" version --cache-dir "$cache"
  for image in "${images[@]}"; do
    echo "== $image"
    docker image inspect "$image" >/dev/null 2>&1 ||
      { echo "Không có image $image trong Docker; dựng trước (make up) hay nêu image khác." >&2; failed+=("$image"); continue; }
    "$trivy" image "${common[@]}" --skip-db-update --scanners vuln --ignore-unfixed "$image" || failed+=("$image")
  done
  if [[ ${#failed[@]} -gt 0 ]]; then
    echo "Image có lỗ hổng HIGH, CRITICAL đã có bản sửa, hay không quét được: ${failed[*]}. Bảng trên ghi gói và bản" \
      "sửa: nâng image gốc trong Dockerfile hay phiên bản thư viện trong uv.lock, package-lock.json rồi dựng lại." >&2
    return 1
  fi
}

case "${1:-}" in
  config) scan_config ;;
  images) shift && scan_images "$@" ;;
  *) echo "Cách dùng: $0 config | images [image...]" >&2 && exit 2 ;;
esac
