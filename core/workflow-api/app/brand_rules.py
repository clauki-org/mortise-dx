# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Luật của trang "Thương hiệu" (ADR 0108), hàm thuần để kiểm thử đủ: ai được ghi, logo tải lên có dùng được
# không, màu có đủ tương phản cho nút của trang đăng nhập không. brand_routes.py gọi các hàm này trước mọi lần
# ghi; trigger core.org_branding_guard của CSDL giữ lại các luật về tenant gốc và tệp logo nếu có đường ghi
# khác.

import re
from dataclasses import dataclass

from .brand_css import contrast, palette
from .policy import Caller, Denied

ADMIN_ROLE = "tenant_admin"
# Cùng giới hạn với trigger của CSDL: đủ cho logo 512px, giữ trang chào nhẹ.
LOGO_MAX_BYTES = 512 * 1024
# Logo tải lên phục vụ ở /brand/org-logo-<id>.<đuôi> (route brand-logo của cổng tới files-api), nên vẫn đúng
# mẫu logo của contracts/branding.schema.json mà không đổi hợp đồng. Đuôi theo kiểu tệp; SVG không nhận vì
# chạy được script.
UPLOADED_LOGO = re.compile(
    r"^/brand/org-logo-([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.(png|webp)$"
)
UPLOADED_PREFIX = "/brand/org-logo-"
LOGO_TYPES = {"png": "image/png", "webp": "image/webp"}
WHITE = "#ffffff"


@dataclass(frozen=True)
class LogoFile:
    """Thông tin tệp trong core.files mà logo trỏ tới, đã lọc theo tenant của org."""

    uploaded_by: str
    content_type: str
    size: int
    status: str


def check_org_admin(caller: Caller, org_tenant: str) -> None:
    """Chỉ quản trị của tenant gốc khai ở MORTISE_ORG_TENANT. Bản cài có thể có nhiều tenant gốc (tài khoản
    demo của lõi có mặt ở mọi bản cài, ADR 0058); thương hiệu là của cả bản cài, nên chỉ org chạy bản cài được
    đổi."""
    if caller.service or ADMIN_ROLE not in caller.roles:
        raise Denied(403, "Chỉ quản trị org đổi được thương hiệu.")
    if not org_tenant:
        raise Denied(
            503,
            "Bản cài chưa khai org (MORTISE_ORG_TENANT trong .env); "
            "báo người vận hành đặt rồi chạy `make up`.",
        )
    if caller.tenant != org_tenant:
        raise Denied(403, "Chỉ quản trị của org chạy bản cài này đổi được thương hiệu.")


def uploaded_logo(logo: str | None) -> tuple[str, str] | None:
    """(id tệp, đuôi) khi logo là tệp tải lên; None khi là tệp của thư mục thương hiệu hay không có logo."""
    found = UPLOADED_LOGO.match(logo or "")
    if found:
        return found.group(1), found.group(2)
    # Tên org-logo-* dành cho tệp tải lên (route brand-logo của cổng chuyển chúng tới files-api, không tới
    # nginx), nên tên khác dạng trên, ví dụ đuôi .svg, không bao giờ mở được.
    if (logo or "").startswith(UPLOADED_PREFIX):
        raise Denied(422, "Logo tải lên phải là ảnh PNG hay WebP.")
    return None


def check_logo_file(file: LogoFile | None, sub: str, extension: str, kept: bool) -> None:
    """Logo tải lên phải là tệp do chính người gọi tải lên (logo đang dùng thì giữ được), đã quét sạch, đúng
    kiểu ảnh và không quá cỡ: tệp khác của org (văn bản, ảnh hồ sơ) không được thành ảnh công khai trước đăng
    nhập. Tệp của người khác nhận cùng lời với tệp không có, để không dò được tệp của người khác."""
    if file is None or (not kept and file.uploaded_by != sub):
        raise Denied(422, "Không tìm thấy tệp logo; tải logo lên lại.")
    if file.status != "clean":
        raise Denied(422, "Tệp logo chưa được quét mã độc; tải logo lên lại.")
    if file.content_type != LOGO_TYPES[extension]:
        raise Denied(422, "Logo phải là ảnh PNG hay WebP.")
    if file.size > LOGO_MAX_BYTES:
        raise Denied(422, f"Logo lớn quá {LOGO_MAX_BYTES // 1024} KB; thu nhỏ ảnh rồi tải lại.")


def check_contrast(branding: dict) -> None:
    """Chữ trắng trên nút chính (sắc 8) và khi di chuột (sắc 9) phải đạt 4,5:1. Bảng màu có tên đã đạt; mười
    sắc tự khai chỉ đo được ở đây. Giao diện đo thêm các cặp khác, kể cả màu phụ (themeContrast.ts), và bỏ cả
    bản ghi khi dưới AA, nên trang kiểm đủ trước khi gửi; máy chủ giữ luật mà trang đăng nhập cần."""
    shades = palette(branding.get("color"))
    if shades is None or min(contrast(WHITE, shades[2]), contrast(WHITE, shades[3])) < 4.5:
        raise Denied(422, "Màu chính quá nhạt: chữ trắng trên nút khó đọc. Chọn màu đậm hơn.")
