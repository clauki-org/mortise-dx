# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Quy tắc quản lý tài khoản của trang "Người dùng" (ADR 0097): ai được sửa, sửa tài khoản nào, gán được vai
# trò nào. Hàm thuần, không gọi mạng, để kiểm thử đủ; user_routes.py đọc Keycloak và CSDL rồi hỏi các hàm ở
# đây trước mọi lời gọi ghi lên Keycloak.
#
# Mỗi tài khoản thuộc đúng một tenant (group cùng tên trên Keycloak, claim `tenant` của token). Quản trị đơn
# vị (tenant_admin) chỉ sửa tài khoản của chính đơn vị mình, không bao giờ sửa tài khoản của chính mình, và
# chỉ gán được vai trò trong danh sách cho phép.

import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass

from .policy import Caller, Denied

ADMIN_ROLE = "tenant_admin"
# Vai trò realm sửa được trên trang. `user` không nằm ở đây: mọi tài khoản có nó qua default-roles-mortise
# (scripts/ seed.sh), Hasura cần nó trong token, nên không gỡ được. Vai trò khác của realm (do người vận hành
# gán) giữ nguyên khi đổi vai trò trên trang.
EDITABLE_ROLES = frozenset({"manager", ADMIN_ROLE, "rollup_reader"})
BASE_ROLE = "user"
# Chỉ đơn vị có đơn vị con mới có số liệu tổng hợp để đọc (ADR 0016).
ROLLUP_ROLE = "rollup_reader"

NOT_ADMIN = "Chỉ quản trị đơn vị (vai trò tenant_admin) quản lý được tài khoản."
# Cùng một lời cho tài khoản của đơn vị khác và tài khoản không có: khác lời thì người gọi dò được tài khoản
# của đơn vị khác.
NOT_IN_UNIT = "Không tìm thấy tài khoản này trong đơn vị của bạn."
SELF = (
    "Không tự đổi vai trò, khóa hay đặt lại mật khẩu của chính mình ở đây; nhờ một quản trị khác của "
    "đơn vị, hoặc đổi mật khẩu ở trang tài khoản của Keycloak."
)

# Tên đăng nhập: Keycloak đổi về chữ thường; giới hạn ký tự để tên không lẫn khoảng trắng hay ký tự khó gõ
# lại.
USERNAME = re.compile(r"[a-z0-9][a-z0-9._-]{2,49}")
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


@dataclass(frozen=True)
class Target:
    """Tài khoản bị sửa, đọc từ Keycloak ngay trước khi sửa."""

    sub: str
    groups: frozenset[str]


def check_admin(caller: Caller) -> None:
    """Kiểm trước khi đọc CSDL hay Keycloak: người không phải tenant_admin không gây được lời gọi nào ra
    ngoài."""
    if caller.service or ADMIN_ROLE not in caller.roles:
        raise Denied(403, NOT_ADMIN)


def check_target(caller: Caller, target: Target | None) -> None:
    """Tài khoản phải có và thuộc đúng một group là tenant của người gọi. Thuộc thêm group khác thì đổi vai
    trò của nó là đổi cả quyền ở tenant kia, nên cũng từ chối."""
    if target is None or target.groups != {caller.tenant}:
        raise Denied(404, NOT_IN_UNIT)
    if target.sub == caller.sub:
        raise Denied(403, SELF)


def allowed_roles(has_children: bool) -> frozenset[str]:
    return EDITABLE_ROLES if has_children else EDITABLE_ROLES - {ROLLUP_ROLE}


def check_roles(wanted: Iterable[str], has_children: bool) -> frozenset[str]:
    """Vai trò sửa được trong yêu cầu; `user` được nhắc tới cũng nhận (luôn có), vai trò khác bị từ chối cả
    yêu cầu."""
    roles = frozenset(wanted) - {BASE_ROLE}
    allowed = allowed_roles(has_children)
    outside = sorted(roles - allowed)
    if outside:
        hint = " rollup_reader chỉ gán được ở đơn vị có đơn vị con." if ROLLUP_ROLE in outside else ""
        raise Denied(403, f"Không gán được vai trò {', '.join(outside)} ở trang này.{hint}")
    return roles


def role_diff(direct: Collection[str], wanted: Collection[str]) -> tuple[frozenset[str], frozenset[str]]:
    """(thêm, gỡ) trên vai trò gán thẳng cho tài khoản, chỉ trong EDITABLE_ROLES: vai trò khác không bị gỡ."""
    current = frozenset(direct) & EDITABLE_ROLES
    target = frozenset(wanted) & EDITABLE_ROLES
    return target - current, current - target


def check_new_user(username: str, display_name: str, email: str | None) -> tuple[str, str, str | None]:
    """Chuẩn hóa và kiểm dữ liệu tạo tài khoản; trả (tên đăng nhập, tên hiển thị, email hay None)."""
    username = username.strip().lower()
    if not USERNAME.fullmatch(username):
        raise Denied(
            400,
            "Tên đăng nhập dài 3 đến 50 ký tự, chỉ gồm chữ thường không dấu, số, dấu chấm, gạch dưới, "
            "gạch ngang, bắt đầu bằng chữ hay số; ví dụ nguyen.an.",
        )
    display_name = " ".join(display_name.split())
    if not 1 <= len(display_name) <= 100:
        raise Denied(400, "Tên hiển thị dài 1 đến 100 ký tự.")
    email = (email or "").strip() or None
    if email is not None and (len(email) > 254 or not EMAIL.fullmatch(email)):
        raise Denied(400, "Email không đúng dạng; để trống nếu người này chưa có email.")
    # .invalid không bao giờ là tên miền thật (RFC 2606); seed dành nó cho tài khoản demo, và danh sách tài
    # khoản demo trên trang đăng nhập nhận ra chúng bằng email đó (ADR 0113).
    if email is not None and email.lower().endswith(".invalid"):
        raise Denied(400, "Email không đúng dạng; tên miền .invalid không nhận thư.")
    return username, display_name, email


def display_name(first: str | None, last: str | None, username: str) -> str:
    """Tên hiển thị trong danh bạ: tạo trên trang thì cả tên nằm ở firstName; tài khoản tạo nơi khác có thể có
    cả hai phần, ghép theo thứ tự của claim `name` trong token. Không có tên thì dùng tên đăng nhập."""
    return " ".join(part for part in (first, last) if part and part.strip()).strip() or username
