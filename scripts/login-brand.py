# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Sinh brand.css cho theme đăng nhập Keycloak (core/keycloak/themes/mortise, ADR 0076) từ branding.json
# của bản cài (contracts/branding.schema.json). CSS không đọc được JSON, nên `make seed` gọi tệp này:
#   login-brand.py <branding.json> <brand.css>
# Tệp ra chỉ khai biến --mortise-*; mortise.css dùng chúng và có màu mặc định khi thiếu. Sắc độ chọn như
# giao diện (platform/web/src/theme.ts): nền nút sắc 8, di chuột sắc 9, nền "tint" sắc 0.

import json
import re
import sys
from pathlib import Path

# Sắc 0, 8, 9 của các bảng màu Mantine 9.8.0 mà BRAND_COLORS (platform/web/src/branding.ts) cho phép.
# Chép giá trị thay vì đọc node_modules vì seed chạy trên máy không cài phụ thuộc của giao diện.
PALETTES = {
    "blue": ("#e7f5ff", "#1971c2", "#1864ab"),
    "indigo": ("#edf2ff", "#3b5bdb", "#364fc7"),
    "violet": ("#f3f0ff", "#6741d9", "#5f3dc4"),
    "grape": ("#f8f0fc", "#9c36b5", "#862e9c"),
    "pink": ("#fff0f6", "#c2255c", "#a61e4d"),
    "dark": ("#c9c9c9", "#1f1f1f", "#141414"),
}
DEFAULT = PALETTES["blue"]
BACKGROUNDS = {"gray": "#f8f9fa", "white": "#ffffff"}
SHADE = re.compile(r"^#[0-9a-fA-F]{6}$")
# Cùng luật với schema và branding.ts: chỉ tệp trong /brand/ của chính origin, tên không có ký tự đặc
# biệt, nên chèn thẳng vào url("...") của CSS được.
LOGO = re.compile(r"^/brand/[A-Za-z0-9][A-Za-z0-9._-]*\.(svg|png|webp)$")
LOGO_LINES = ("  --mortise-logo-size: 4rem;", "  --mortise-logo-gap: 0.75rem;")
HEADER = "/* Sinh bởi scripts/login-brand.py khi make seed; sửa branding.json rồi chạy lại make seed. */\n"


def luminance(hex_color: str) -> float:
    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_with_white(hex_color: str) -> float:
    return 1.05 / (luminance(hex_color) + 0.05)


def palette(color: object) -> tuple[str, str, str] | None:
    if isinstance(color, str):
        return PALETTES.get(color)
    if isinstance(color, list) and len(color) == 10:
        if all(isinstance(shade, str) and SHADE.match(shade) for shade in color):
            return (color[0].lower(), color[8].lower(), color[9].lower())
    return None


def css_for(branding: dict) -> tuple[str, list[str]]:
    """Trả nội dung brand.css và các cảnh báo; giá trị sai thì dùng mặc định thay vì dừng seed."""
    warnings = []
    shades = palette(branding.get("color", "blue"))
    # Chữ trắng trên nút phải đạt 4,5:1 (WCAG AA). Giao diện bỏ cả tệp thương hiệu khi dưới mức; ở đây
    # chỉ bỏ màu, vì tên org trên trang đăng nhập vẫn đúng.
    if shades is None or min(contrast_with_white(shades[1]), contrast_with_white(shades[2])) < 4.5:
        warnings.append("màu chính sai hay dưới AA với chữ trắng; trang đăng nhập dùng màu mặc định")
        shades = DEFAULT
    tint, primary, hover = shades
    background_choice = branding.get("background", "gray")
    background = tint if background_choice == "tint" else BACKGROUNDS.get(background_choice, "#f8f9fa")
    lines = [
        f"  --mortise-primary: {primary};",
        f"  --mortise-primary-hover: {hover};",
        f"  --mortise-page-background: {background};",
    ]
    logo = branding.get("logo")
    if isinstance(logo, str) and LOGO.match(logo):
        lines += [f'  --mortise-logo: url("{logo}");', *LOGO_LINES]
    elif logo is not None:
        warnings.append(f"logo '{logo}' không phải tệp trong /brand/; trang đăng nhập không có logo")
    return HEADER + ":root {\n" + "\n".join(lines) + "\n}\n", warnings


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
    css, warnings = css_for(branding)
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
