# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Sinh brand.css cho theme đăng nhập Keycloak (core/keycloak/themes/mortise, ADR 0076) từ branding.json
# của bản cài (contracts/branding.schema.json). CSS không đọc được JSON, nên `make seed` gọi tệp này:
#   login-brand.py <branding.json> <brand.css>
# Tệp ra chỉ khai biến --mortise-*; mortise.css dùng chúng và có giá trị mặc định khi thiếu. Sắc độ
# chọn như giao diện (platform/web/src/theme.ts, welcome.css): nút sắc 8, di chuột và cột thương hiệu
# sắc 9, nền "tint" sắc 0, liên kết "Đăng nhập bằng cách khác" sắc 9 đậm thêm 30% của màu phụ (không
# khai thì màu chính), màu nhấn của hình minh họa sắc 4 của màu phụ, bo góc theo `radius`. Khẩu hiệu,
# ghi chú, hình minh họa lấy từ mục `welcome`.

import json
import re
import sys
from pathlib import Path

# Sắc 0, 4, 8, 9 của các bảng màu Mantine 9.8.0 mà BRAND_COLORS (platform/web/src/branding.ts) cho phép.
# Chép giá trị thay vì đọc node_modules vì seed chạy trên máy không cài phụ thuộc của giao diện.
PALETTES = {
    "blue": ("#e7f5ff", "#4dabf7", "#1971c2", "#1864ab"),
    "indigo": ("#edf2ff", "#748ffc", "#3b5bdb", "#364fc7"),
    "violet": ("#f3f0ff", "#9775fa", "#6741d9", "#5f3dc4"),
    "grape": ("#f8f0fc", "#da77f2", "#9c36b5", "#862e9c"),
    "pink": ("#fff0f6", "#f783ac", "#c2255c", "#a61e4d"),
    "dark": ("#c9c9c9", "#424242", "#1f1f1f", "#141414"),
}
DEFAULT = PALETTES["blue"]
BACKGROUNDS = {"gray": "#f8f9fa", "white": "#ffffff"}
SHADE = re.compile(r"^#[0-9a-fA-F]{6}$")
# Cùng luật với schema và branding.ts: chỉ tệp trong /brand/ của chính origin, tên không có ký tự đặc
# biệt, nên chèn thẳng vào url("...") của CSS được.
LOGO = re.compile(r"^/brand/[A-Za-z0-9][A-Za-z0-9._-]*\.(svg|png|webp)$")
RADII = (4, 6, 8)
# Bộ hình mortise.css đóng gói, cùng enum `welcome.illustration` của schema. Không khai thì mortise.css
# dùng geometric.
ILLUSTRATIONS = ("geometric", "horizon", "landscape")
# Như SYSTEM_FONTS trong theme.ts, cho bản cài khai `font: system`.
SYSTEM_FONTS = (
    'system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", "Helvetica Neue", Arial, '
    '"Liberation Sans", sans-serif'
)
# Như darken(sắc 9, 0.3) của Mantine trong theme.ts (LIGHT_TEXT_DARKEN): nhân mỗi kênh với 0,7.
LIGHT_TEXT_KEEP = 0.7
WHITE = "#ffffff"
# Ký tự phải thoát trong chuỗi CSS: \ và " đóng chuỗi sớm, xuống dòng làm hỏng khai báo, < > & để chuỗi
# không bao giờ chứa được </style> hay thực thể HTML dù tệp CSS bị chèn vào trang.
CSS_ESCAPE = re.compile(r'[\\"<>&\x00-\x1f\x7f]')
HEADER = "/* Sinh bởi scripts/login-brand.py khi make seed; sửa branding.json rồi chạy lại make seed. */\n"


def luminance(hex_color: str) -> float:
    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(first: str, second: str) -> float:
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def palette(color: object) -> tuple[str, str, str, str] | None:
    """Sắc 0, 4, 8, 9 của một bảng có tên hay mười sắc độ tự khai; None khi sai."""
    if isinstance(color, str):
        return PALETTES.get(color)
    if isinstance(color, list) and len(color) == 10:
        if all(isinstance(shade, str) and SHADE.match(shade) for shade in color):
            return (color[0].lower(), color[4].lower(), color[8].lower(), color[9].lower())
    return None


def darken(hex_color: str) -> str:
    return "#" + "".join(f"{round(int(hex_color[i : i + 2], 16) * LIGHT_TEXT_KEEP):02x}" for i in (1, 3, 5))


def css_string(value: str) -> str:
    """Chuỗi CSS trong dấu nháy kép; ký tự nguy hiểm thành mã hex, khoảng trắng sau mã kết thúc mã đó."""
    return '"' + CSS_ESCAPE.sub(lambda match: f"\\{ord(match.group()):x} ", value) + '"'


def secondary_lines(branding: dict, primary: tuple[str, ...], warnings: list[str]) -> list[str]:
    """Liên kết "Đăng nhập bằng cách khác" và màu nhấn của hình minh họa lấy từ màu phụ.

    Liên kết nằm trên nền trắng, nền sắc 0 của màu chính khi di chuột; dưới AA trên một trong hai thì dùng
    màu chính. Màu nhấn chỉ vẽ hình và vạch trên nền đậm, không phải chữ; không khai màu phụ thì không ghi,
    mortise.css dùng sắc 0 của màu chính.
    """
    shades = palette(branding["secondary_color"]) if "secondary_color" in branding else None
    if "secondary_color" in branding and shades is None:
        warnings.append("màu phụ sai; liên kết và hình trên trang đăng nhập dùng màu chính")
    text_shades = shades or primary
    text = darken(text_shades[3])
    if min(contrast(text, WHITE), contrast(text, primary[0])) < 4.5:
        warnings.append("màu phụ dưới AA; liên kết trên trang đăng nhập dùng màu chính")
        text = darken(primary[3])
    lines = [f"  --mortise-secondary-text: {text};"]
    if shades:
        lines.append(f"  --mortise-accent: {shades[1]};")
    return lines


def welcome_lines(branding: dict, warnings: list[str]) -> list[str]:
    """Khẩu hiệu, ghi chú và hình minh họa của mục welcome; giá trị sai thì bỏ riêng giá trị đó."""
    welcome = branding.get("welcome")
    if not isinstance(welcome, dict):
        return []
    lines = []
    illustration = welcome.get("illustration")
    if illustration in ILLUSTRATIONS:
        lines += [
            f"  --mortise-illustration: var(--mortise-art-{illustration});",
            f"  --mortise-illustration-accent: var(--mortise-art-{illustration}-accent);",
        ]
    elif illustration is not None:
        warnings.append(
            f"hình minh họa {illustration!r} không có trong {ILLUSTRATIONS}; trang đăng nhập dùng mặc định"
        )
    for key, variable, limit in (("tagline", "--mortise-tagline", 80), ("note", "--mortise-note", 120)):
        value = welcome.get(key)
        if isinstance(value, str) and value.strip() and len(value) <= limit:
            lines.append(f"  {variable}: {css_string(value)};")
        elif value is not None:
            warnings.append(f"welcome.{key} sai (chuỗi 1 đến {limit} ký tự); trang đăng nhập bỏ dòng này")
    return lines


def css_for(branding: dict) -> tuple[str, list[str]]:
    """Trả nội dung brand.css và các cảnh báo; giá trị sai thì dùng mặc định thay vì dừng seed."""
    warnings = []
    shades = palette(branding.get("color", "blue"))
    # Chữ trắng trên nút phải đạt 4,5:1 (WCAG AA). Giao diện bỏ cả tệp thương hiệu khi dưới mức; ở đây
    # chỉ bỏ màu, vì tên org trên trang đăng nhập vẫn đúng.
    if shades is None or min(contrast(WHITE, shades[2]), contrast(WHITE, shades[3])) < 4.5:
        warnings.append("màu chính sai hay dưới AA với chữ trắng; trang đăng nhập dùng màu mặc định")
        shades = DEFAULT
    tint, _, primary, hover = shades
    background_choice = branding.get("background", "gray")
    background = tint if background_choice == "tint" else BACKGROUNDS.get(background_choice, "#f8f9fa")
    lines = [
        f"  --mortise-primary: {primary};",
        f"  --mortise-primary-hover: {hover};",
        f"  --mortise-page-background: {background};",
        f"  --mortise-tint: {tint};",
        *secondary_lines(branding, shades, warnings),
    ]
    radius = branding.get("radius", 6)
    if radius in RADII:
        lines += [f"  --mortise-radius: {radius}px;", f"  --mortise-radius-card: {radius * 2}px;"]
    else:
        warnings.append(f"bo góc {radius!r} không có trong {RADII}; trang đăng nhập dùng bo góc mặc định")
    if branding.get("font") == "system":
        lines.append(f"  --mortise-font: {SYSTEM_FONTS};")
    logo = branding.get("logo")
    if isinstance(logo, str) and LOGO.match(logo):
        lines += [f'  --mortise-logo: url("{logo}");', "  --mortise-logo-size: 3.5rem;"]
    elif logo is not None:
        warnings.append(f"logo '{logo}' không phải tệp trong /brand/; trang đăng nhập không có logo")
    lines += welcome_lines(branding, warnings)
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
