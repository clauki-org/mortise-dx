# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần thuần của đường công khai /brand/org-logo-<id>.<đuôi> (ADR 0108): logo org tải lên trên trang "Thương
# hiệu", phục vụ không token để trang chào và trang đăng nhập vẽ được trước khi đăng nhập. Chỉ tệp đang là
# logo trong core.org_branding được trả; mọi tệp khác của files-api vẫn chỉ qua /v1/files có token.

import re

NAME = re.compile(r"^org-logo-([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.(png|webp)$")
TYPES = {"png": "image/png", "webp": "image/webp"}
# Cùng giới hạn với trigger core.org_branding_guard: tệp lớn hơn không thể là logo.
MAX_BYTES = 512 * 1024


def parse(name: str) -> tuple[str, str] | None:
    """(id tệp, kiểu ảnh) từ tên trong đường dẫn; None khi tên không phải dạng logo tải lên."""
    found = NAME.match(name)
    return (found.group(1), TYPES[found.group(2)]) if found else None


def sniff(head: bytes) -> str | None:
    """Kiểu ảnh theo chữ ký đầu tệp. Kiểu tệp trong core.files do trình duyệt khai lúc tải lên; trả một tệp
    HTML hay SVG mang nhãn image/png là để trình duyệt tự đoán, nên chỉ trả khi byte đầu đúng là PNG hay
    WebP."""
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return None
