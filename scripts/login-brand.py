# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Sinh brand.css cho theme đăng nhập Keycloak (core/keycloak/themes/mortise, ADR 0076) từ branding.json
# của bản cài (contracts/branding.schema.json). CSS không đọc được JSON, nên `make seed` gọi tệp này:
#   login-brand.py <branding.json> <brand.css>
# Phần dựng biến nằm ở core/workflow-api/app/brand_css.py, nạp thẳng theo đường dẫn: workflow-api dùng cùng
# mã để phục vụ CSS của thương hiệu chỉnh trên giao diện (ADR 0108), hai bản chép sẽ lệch nhau.

import importlib.util
import json
import sys
from pathlib import Path

MODULE = Path(__file__).resolve().parent.parent / "core/workflow-api/app/brand_css.py"
HEADER = "/* Sinh bởi scripts/login-brand.py khi make seed; sửa branding.json rồi chạy lại make seed. */\n"


def load_brand_css():
    spec = importlib.util.spec_from_file_location("brand_css", MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    if len(sys.argv) != 3:
        print("cách dùng: login-brand.py <branding.json> <brand.css>", file=sys.stderr)
        return 2
    source, target = Path(sys.argv[1]), Path(sys.argv[2])
    try:
        branding = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"Không đọc được {source}: {error}. Sửa MORTISE_BRANDING_DIR hay tệp đó.", file=sys.stderr)
        return 1
    if not isinstance(branding, dict):
        print(f"{source} không phải một object JSON (contracts/branding.schema.json)", file=sys.stderr)
        return 1
    css, warnings = load_brand_css().css_for(branding, HEADER)
    for warning in warnings:
        print(f"{source}: {warning}", file=sys.stderr)
    try:
        target.write_text(css, encoding="utf-8")
    except OSError as error:
        print(f"Không ghi được {target}: {error}. Kiểm quyền ghi thư mục theme.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
