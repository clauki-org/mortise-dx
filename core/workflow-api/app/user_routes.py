# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# API của trang "Người dùng" (ADR 0097): quản trị đơn vị xem, tạo, gán vai trò, khóa, mở và đặt mật khẩu tạm
# cho tài khoản của chính đơn vị mình. main.py gắn router này. Kiểm quyền (user_rules.py) chạy trước mọi lời
# gọi ghi lên Keycloak; sửa trên Keycloak trước rồi mới ghi danh bạ và nhật ký, vì giữ giao dịch CSDL mở trong
# lúc chờ Keycloak là giữ khóa toàn cục của nhật ký thay đổi (ADR 0009). Ghi lỗi thì trả Keycloak về như cũ,
# để không có thay đổi nào không có dòng nhật ký. Mật khẩu tạm chỉ có trong phản hồi, không vào log, CSDL hay
# lời báo lỗi.

import logging
import secrets
import threading
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Path, Query

from . import db, user_keycloak, user_store
from .auth import caller_from_token
from .policy import Caller, Denied
from .schemas import error_responses
from .user_keycloak import Account
from .user_rules import allowed_roles, check_admin, check_new_user, check_roles, check_target, role_diff
from .user_schemas import EnabledChange, NewUser, RolesChange, TemporaryPassword, User, UserPage

log = logging.getLogger("workflow-api.users")
router = APIRouter()
CallerDep = Annotated[Caller, Depends(caller_from_token)]
# id của tài khoản trên Keycloak là UUID. Giá trị khác ghép vào đường của API quản trị Keycloak thành đường
# khác (ví dụ users/count), nên bị từ chối trước.
UUID = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
Sub = Annotated[str, Path(pattern=UUID, description="id của tài khoản trên Keycloak")]
# Hai lần sửa cùng một tài khoản phải lần lượt, để dòng nhật ký có đúng trạng thái trước. Khóa trong tiến
# trình chỉ đủ khi chạy một bản workflow-api, như khóa của trang "Đăng nhập".
_lock = threading.Lock()
# Không có ký tự dễ nhầm (l, 1, I, O, 0): người nhận gõ lại mật khẩu tạm từ màn hình hay giấy.
_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PASSWORD_LENGTH = 14


def temporary_password() -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(PASSWORD_LENGTH))


def _state(account: Account) -> dict:
    return {"roles": list(account.roles), "otp_required": account.otp_required, "enabled": account.enabled}


def _view(account: Account) -> dict:
    return {
        "sub": account.sub,
        **_state(account),
        "username": account.username,
        "display_name": account.display_name,
    }


def _has_children(tenant: str) -> bool:
    return bool(db.children(tenant))


@router.get("/v1/workflow/users", response_model=UserPage, responses=error_responses(403, 503))
def list_users(
    caller: CallerDep,
    q: Annotated[
        str | None, Query(max_length=100, description="Tìm trong tên đăng nhập, tên hiển thị")
    ] = None,
    role: Annotated[str | None, Query(max_length=50, description="Chỉ tài khoản có vai trò này")] = None,
    enabled: Annotated[bool | None, Query(description="true: đang mở; false: đã khóa")] = None,
    first: Annotated[int, Query(ge=0)] = 0,
    max: Annotated[int, Query(ge=1, le=200)] = 50,
) -> dict:
    """Danh bạ tài khoản của đơn vị người gọi, theo trang. Chỉ quản trị đơn vị."""
    check_admin(caller)
    users, total = user_store.page(
        caller.tenant, (q or "").strip() or None, role or None, enabled, first, max
    )
    return {
        "users": users,
        "total": total,
        "me": caller.sub,
        "assignable": sorted(allowed_roles(_has_children(caller.tenant))),
    }


@router.post(
    "/v1/workflow/users",
    status_code=201,
    response_model=TemporaryPassword,
    responses=error_responses(403, 409, 502, 503),
)
def create_user(new: Annotated[NewUser, Body()], caller: CallerDep) -> dict:
    """Tạo tài khoản trong đơn vị của người gọi với mật khẩu tạm, trả mật khẩu đó một lần. Chỉ quản trị đơn
    vị."""
    check_admin(caller)
    username, name, email = check_new_user(new.username, new.display_name, new.email)
    roles = check_roles(new.roles, _has_children(caller.tenant))
    password = temporary_password()
    with _lock:
        sub = user_keycloak.create(username, name, email, caller.tenant)
        try:
            user_keycloak.set_password(sub, password)
            user_keycloak.change_roles(sub, roles, frozenset())
            if new.otp_required:
                user_keycloak.set_otp(sub, True)
            account = user_keycloak.account(sub, caller.tenant)
            user_store.record(account, caller.sub, caller.username, "create", None, _state(account))
        except Denied:
            # Tài khoản dở dang (không mật khẩu, thiếu vai trò hay không có dòng nhật ký) thì không để lại.
            _undo(f"tạo tài khoản {username}", lambda: user_keycloak.delete(sub))
            raise
    return {"user": _view(account), "password": password}


@router.put(
    "/v1/workflow/users/{sub}/roles", response_model=User, responses=error_responses(403, 404, 502, 503)
)
def set_roles(sub: Sub, change: Annotated[RolesChange, Body()], caller: CallerDep) -> dict:
    """Đặt vai trò và cờ OTP riêng của một tài khoản trong đơn vị. Không đổi được vai trò của chính mình."""
    check_admin(caller)
    check_target(caller, user_keycloak.target(sub))
    wanted = check_roles(change.roles, _has_children(caller.tenant))
    with _lock:
        before = user_keycloak.account(sub, caller.tenant)
        add, remove = role_diff(user_keycloak.direct_roles(sub), wanted)
        otp = change.otp_required != before.otp_required

        def apply() -> None:
            user_keycloak.change_roles(sub, add, remove)
            if otp:
                user_keycloak.set_otp(sub, change.otp_required)

        def undo() -> None:
            user_keycloak.change_roles(sub, remove, add)
            if otp:
                user_keycloak.set_otp(sub, before.otp_required)

        if not add and not remove and not otp:
            return _view(before)
        return _view(_change(caller, before, "roles", apply, undo))


@router.put(
    "/v1/workflow/users/{sub}/enabled", response_model=User, responses=error_responses(403, 404, 502, 503)
)
def set_enabled(sub: Sub, change: Annotated[EnabledChange, Body()], caller: CallerDep) -> dict:
    """Khóa (đóng luôn mọi phiên đang mở) hay mở lại một tài khoản trong đơn vị. Không tự khóa mình."""
    check_admin(caller)
    check_target(caller, user_keycloak.target(sub))
    with _lock:
        before = user_keycloak.account(sub, caller.tenant)
        if before.enabled == change.enabled:
            return _view(before)

        def apply() -> None:
            user_keycloak.set_enabled(sub, change.enabled)
            if not change.enabled:
                user_keycloak.logout(sub)

        action = "enable" if change.enabled else "disable"
        undo = lambda: user_keycloak.set_enabled(sub, before.enabled)  # noqa: E731
        return _view(_change(caller, before, action, apply, undo))


@router.post(
    "/v1/workflow/users/{sub}/password",
    response_model=TemporaryPassword,
    responses=error_responses(403, 404, 502, 503),
)
def reset_password(sub: Sub, caller: CallerDep) -> dict:
    """Đặt mật khẩu tạm mới, đóng mọi phiên đang mở và bắt đổi ở lần đăng nhập sau; trả mật khẩu một lần."""
    check_admin(caller)
    check_target(caller, user_keycloak.target(sub))
    password = temporary_password()
    with _lock:
        before = user_keycloak.account(sub, caller.tenant)

        def apply() -> None:
            user_keycloak.set_password(sub, password)
            user_keycloak.logout(sub)

        account = _change(caller, before, "reset_password", apply, None)
    return {"user": _view(account), "password": password}


def _change(caller: Caller, before: Account, action: str, apply: Callable, undo: Callable | None) -> Account:
    try:
        apply()
    except Denied:
        # Lỗi giữa chừng (gán được vai trò này, gỡ vai trò kia lỗi): ghi đúng điều đã xảy ra trên Keycloak.
        after = user_keycloak.account(before.sub, before.tenant)
        if _state(after) != _state(before):
            user_store.record(after, caller.sub, caller.username, action, _state(before), _state(after))
        raise
    after = user_keycloak.account(before.sub, before.tenant)
    try:
        user_store.record(after, caller.sub, caller.username, action, _state(before), _state(after))
    except Denied:
        if undo is None:
            # Mật khẩu cũ không lấy lại được: báo người vận hành, không trả mật khẩu mới (quản trị đặt lại lần
            # nữa).
            log.error("Đã đặt mật khẩu tạm cho %s nhưng không ghi được nhật ký", before.username)
            raise Denied(
                503,
                f"Đã đặt mật khẩu tạm cho {before.username} nhưng không ghi được nhật ký; thử đặt lại "
                f"sau, nếu vẫn lỗi báo người vận hành kiểm tra `make ps`.",
            ) from None
        _undo(f"{action} {before.username}", undo)
        raise
    return after


def _undo(what: str, undo: Callable[[], None]) -> None:
    try:
        undo()
    except Denied as error:
        # Không trả lại được: Keycloak đã đổi mà không có dòng nhật ký. Ghi log để người vận hành thấy và sửa.
        log.error("Không trả lại được sau khi lỗi (%s): %s", what, error.reason)
        raise Denied(
            503,
            f"Đã đổi trên Keycloak nhưng không ghi được nhật ký và không trả lại được ({what}); báo "
            f"người vận hành kiểm tra tài khoản trên trang quản trị Keycloak.",
        ) from error
