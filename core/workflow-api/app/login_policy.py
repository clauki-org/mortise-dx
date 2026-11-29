# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Quy tắc đổi chính sách đăng nhập của một đơn vị (ADR 0079): ai được đổi, đổi cho đơn vị nào, đổi gì trên
# Keycloak và khi nào phải hỏi lại người đổi để họ không tự khóa mình. Hàm thuần, không gọi mạng, để kiểm thử
# đủ; login_routes.py đọc Keycloak và CSDL rồi hỏi các hàm ở đây.
#
# Chính sách là hai vai trò client của mortise-web gán thẳng cho group của tenant (ADR 0040, 0042):
# `otp_required` bắt mọi người nhập OTP, `passkey_allowed` cho đăng nhập bằng Passkey. API chỉ gán hay gỡ đúng
# hai vai trò đó trên group, không đụng vai trò của từng người, nên người duyệt (manager gộp otp_required) và
# tài khoản được gán otp_required riêng vẫn nhập OTP dù đơn vị chọn gì.

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from typing import Literal

from .policy import Caller, Denied

OTP_ROLE = "otp_required"
PASSKEY_ROLE = "passkey_allowed"
ORG_ADMIN_ROLE = "tenant_admin"
# Giá trị của claim `amr` khi đã đăng nhập bằng Passkey (cấu hình amr-hwk của realm, ADR 0042).
PASSKEY_METHOD = "hwk"

Otp = Literal["all", "approvers"]

NOT_ORG_ADMIN = (
    "Chỉ quản trị org (quản trị của đơn vị gốc, không có đơn vị cấp trên) đổi được cách đăng nhập."
)
# Cùng một lời cho đơn vị của org khác và đơn vị không có: khác lời thì người gọi dò được tên đơn vị của org
# khác.
NOT_IN_ORG = (
    "Đơn vị này không thuộc org của bạn; chỉ đổi được cách đăng nhập của đơn vị gốc và các đơn vị con."
)


@dataclass(frozen=True)
class LoginPolicy:
    # all: mọi tài khoản của đơn vị nhập OTP; approvers: chỉ người duyệt và người được gán otp_required riêng.
    otp: Otp
    passkey: bool


@dataclass(frozen=True)
class Unit:
    id: str
    name: str
    parent: str | None


@dataclass(frozen=True)
class SelfState:
    """Thông tin đăng nhập của chính người đổi, đọc từ Keycloak và token."""

    has_otp: bool
    has_password: bool
    via_passkey: bool


def policy_of(group_roles: Collection[str]) -> LoginPolicy:
    """Chính sách đang đặt, từ vai trò client của mortise-web gán thẳng cho group của tenant."""
    return LoginPolicy(
        otp="all" if OTP_ROLE in group_roles else "approvers", passkey=PASSKEY_ROLE in group_roles
    )


def role_changes(before: LoginPolicy, after: LoginPolicy) -> list[tuple[str, bool]]:
    """Vai trò phải gán (True) hay gỡ (False) trên group để từ `before` thành `after`; rỗng nếu không đổi
    gì."""
    changes: list[tuple[str, bool]] = []
    if before.otp != after.otp:
        changes.append((OTP_ROLE, after.otp == "all"))
    if before.passkey != after.passkey:
        changes.append((PASSKEY_ROLE, after.passkey))
    return changes


def applied(before: LoginPolicy, done: Iterable[tuple[str, bool]]) -> LoginPolicy:
    """Chính sách sau khi chỉ các thay đổi trong `done` đã thành công: lỗi giữa chừng thì nhật ký ghi đúng
    điều đã xảy ra trên Keycloak, không ghi điều người đổi định làm."""
    otp, passkey = before.otp, before.passkey
    for role, on in done:
        if role == OTP_ROLE:
            otp = "all" if on else "approvers"
        elif role == PASSKEY_ROLE:
            passkey = on
    return LoginPolicy(otp=otp, passkey=passkey)


def check_admin_role(caller: Caller) -> None:
    """Kiểm trước khi đọc CSDL hay Keycloak: người không phải tenant_admin không gây được lời gọi nào ra
    ngoài."""
    if caller.service or ORG_ADMIN_ROLE not in caller.roles:
        raise Denied(403, NOT_ORG_ADMIN)


def check_root(caller: Caller, org: Collection[Unit]) -> None:
    """`org` là tenant của người gọi và các tenant con, rỗng nếu tenant đó có cha hay không có trong
    core.tenants. Đọc gốc từ CSDL, không từ token: token không nói tenant có cha hay không."""
    if not any(unit.id == caller.tenant and unit.parent is None for unit in org):
        raise Denied(403, NOT_ORG_ADMIN)


def unit_in_org(org: Collection[Unit], tenant: str) -> Unit:
    """Đơn vị `tenant` nếu thuộc org của người gọi; không thì 403, kể cả khi đơn vị không tồn tại."""
    for unit in org:
        if unit.id == tenant:
            return unit
    raise Denied(403, NOT_IN_ORG)


@dataclass(frozen=True)
class SelfRisk:
    # block: không cho đổi, xác nhận cũng không; confirm: chỉ đổi khi người đổi đã xác nhận.
    kind: Literal["block", "confirm"]
    reason: str


def self_risk(
    caller: Caller, tenant: str, before: LoginPolicy, after: LoginPolicy, me: SelfState
) -> SelfRisk | None:
    """Đổi này có làm chính người đổi không đăng nhập lại được không. Chỉ xét đơn vị của chính họ:
    đổi đơn vị khác không đổi cách họ đăng nhập, vì mỗi tài khoản thuộc đúng một tenant."""
    if tenant != caller.tenant:
        return None
    if before.passkey and not after.passkey:
        # Passkey thay mật khẩu (ADR 0042). Tài khoản không có mật khẩu thì sau khi tắt Passkey không còn cách
        # đăng nhập nào, và quản trị org là người duy nhất trong org bật lại được: chặn hẳn.
        if not me.has_password:
            return SelfRisk(
                "block",
                "Tài khoản của bạn không có mật khẩu, chỉ đăng nhập bằng Passkey. Tắt Passkey cho đơn vị "
                "của mình thì lần sau bạn không đăng nhập được; nhờ người vận hành đặt mật khẩu cho bạn "
                "trước.",
            )
        if me.via_passkey:
            return SelfRisk(
                "confirm",
                "Bạn đang đăng nhập bằng Passkey. Tắt Passkey thì lần sau bạn phải đăng nhập bằng mật "
                "khẩu; hãy chắc bạn còn nhớ mật khẩu.",
            )
    if before.otp == "approvers" and after.otp == "all" and not me.has_otp:
        # Không phải khóa hẳn: lần đăng nhập sau Keycloak hiện trang cài OTP (ADR 0040). Nhưng không có điện
        # thoại cài được ứng dụng OTP thì bạn và mọi quản trị khác của đơn vị đều kẹt ở trang đó, chỉ người
        # vận hành gỡ được; nên hỏi lại thay vì chặn.
        return SelfRisk(
            "confirm",
            "Bạn chưa cài OTP. Bắt OTP cho đơn vị của mình thì lần đăng nhập sau bạn phải quét mã QR bằng "
            "ứng dụng OTP trên điện thoại trước khi vào được; phiên đang mở vẫn dùng tiếp.",
        )
    return None


def check_self_risk(risk: SelfRisk | None, confirmed: bool) -> None:
    if risk is None:
        return
    if risk.kind == "block" or not confirmed:
        raise Denied(409, risk.reason)
