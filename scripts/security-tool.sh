#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Tải bản phát hành đã ghim của gitleaks hay Trivy, kiểm SHA-256, giữ trong bộ đệm ngoài repo rồi in đường dẫn tệp
# chạy (ADR 0098). `make secrets-scan`, `make vuln-scan` và CI cùng gọi script này, nên máy và CI chạy đúng một bản.
# Không dùng action của bên thứ ba hay tag chưa ghim: tag có thể bị đẩy lại trỏ sang mã khác, băm ghim ở đây thì không.
# Lên bản mới: đổi phiên bản và băm của mọi nền tảng, băm chép từ tệp checksums của chính bản phát hành.
# Cách dùng: scripts/security-tool.sh gitleaks|trivy
set -euo pipefail

fail() {
  echo "$1" >&2
  exit 1
}

tool="${1:-}"
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64) platform=linux-amd64 ;;
  Linux-aarch64 | Linux-arm64) platform=linux-arm64 ;;
  Darwin-x86_64) platform=darwin-amd64 ;;
  Darwin-arm64) platform=darwin-arm64 ;;
  *) fail "Chưa ghim $tool cho nền tảng $(uname -s)-$(uname -m); thêm băm của nền tảng này vào $0." ;;
esac

case "$tool" in
  gitleaks)
    version=8.30.1
    case "$platform" in
      linux-amd64) asset=linux_x64 sha=551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb ;;
      linux-arm64) asset=linux_arm64 sha=e4a487ee7ccd7d3a7f7ec08657610aa3606637dab924210b3aee62570fb4b080 ;;
      darwin-amd64) asset=darwin_x64 sha=dfe101a4db2255fc85120ac7f3d25e4342c3c20cf749f2c20a18081af1952709 ;;
      darwin-arm64) asset=darwin_arm64 sha=b40ab0ae55c505963e365f271a8d3846efbc170aa17f2607f13df610a9aeb6a5 ;;
    esac
    url="https://github.com/gitleaks/gitleaks/releases/download/v$version/gitleaks_${version}_$asset.tar.gz"
    ;;
  trivy)
    version=0.76.2
    case "$platform" in
      linux-amd64) asset=Linux-64bit sha=bc0fc726e017b8927a62b2d3531d7a84ee01769daf5c99ed866dced54089fdbf ;;
      linux-arm64) asset=Linux-ARM64 sha=ab9d51f86e6a5fb936f605faff6b593ac51bc378fff4d3e8b9d58358b9c367c3 ;;
      darwin-amd64) asset=macOS-64bit sha=e08bb9ea449ecf66c6bfb03cbb8697c503ff33d35fc585c9747e3eaeb7ed4c7b ;;
      darwin-arm64) asset=macOS-ARM64 sha=ae7ea358326960406b703c77b2ac490190797d80b306b5b50c2a27221da0a5b8 ;;
    esac
    url="https://github.com/aquasecurity/trivy/releases/download/v$version/trivy_${version}_$asset.tar.gz"
    ;;
  *) fail "Cách dùng: $0 gitleaks|trivy" ;;
esac

dir="${MORTISE_TOOLS:-$HOME/.cache/mortise-dx/tools}/$tool-$version"
binary="$dir/$tool"
if [[ ! -x "$binary" ]]; then
  mkdir -p "$dir"
  archive=$(mktemp)
  trap 'rm -f "$archive"' EXIT
  curl -fsSL --retry 3 -o "$archive" "$url" ||
    fail "Không tải được $url. Kiểm mạng tới github.com rồi chạy lại."
  # Kiểm băm trước khi giải nén: tệp sai băm không bao giờ được chạy.
  if command -v sha256sum >/dev/null; then got=$(sha256sum "$archive"); else got=$(shasum -a 256 "$archive"); fi
  [[ "${got%% *}" == "$sha" ]] ||
    fail "SHA-256 của $url là ${got%% *}, không khớp băm ghim $sha. Không chạy tệp này; xem ADR 0098."
  tar -xzf "$archive" -C "$dir" "$tool"
fi
echo "$binary"
