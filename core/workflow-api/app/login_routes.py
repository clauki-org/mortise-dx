# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# API của trang "Đăng nhập" (ADR 0079): quản trị org xem và đổi cách đăng nhập của từng đơn vị trong org.
# main.py gắn router này. Kiểm quyền (login_policy.py) chạy trước mọi lời gọi Keycloak; đổi trên Keycloak
# trước rồi mới ghi nhật ký, vì giữ giao dịch CSDL mở trong lúc chờ Keycloak là giữ khóa toàn cục của nhật ký
# thay đổi (ADR 0009) và chặn mọi lần ghi khác. Ghi nhật ký lỗi thì trả Keycloak về như cũ, để không có thay
# đổi nào không có dòng nhật ký.

import logging
import threading
from typing import Annotated

from fastapi import APIRouter, Body, Depends

from . import keycloak, login_admin, login_store
from .auth import caller_from_token
from .login_policy import (
    PASSKEY_METHOD,
    LoginPolicy,
    SelfState,
    Unit,
    applied,
    check_admin_role,
    check_root,
    check_self_risk,
    policy_of,
    role_changes,
    self_risk,
    unit_in_org,
)
from .login_schemas import LoginPolicies, PolicyApplied, PolicyChange
from .policy import APPROVER_ROLE, Caller, Denied
from .schemas import error_responses

log = logging.getLogger("workflow-api.login")
router = APIRouter()
CallerDep = Annotated[Caller, Depends(caller_from_token)]
# Hai lần đổi cùng lúc phải lần lượt: lần sau đọc chính sách lần trước vừa đặt, nên dòng nhật ký có đúng giá
# trị trước. Khóa trong tiến trình chỉ đủ khi chạy một bản workflow-api, như khóa khởi tạo quy trình ở
# main.py.
_change_lock = threading.Lock()


def _org(caller: Caller) -> list[Unit]:
    check_admin_role(caller)
    org = login_store.org_units(caller.tenant)
    check_root(caller, org)
    return org


@router.get(
    "/v1/workflow/login-policies", response_model=LoginPolicies, responses=error_responses(403, 502, 503)
)
def list_policies(caller: CallerDep) -> dict:
    """Các đơn vị trong org của người gọi với cách đăng nhập hiện tại, và các lần đổi gần nhất. Chỉ quản trị
    org."""
    org = _org(caller)
    children = {unit.id: sum(1 for u in org if u.parent == unit.id) for unit in org}
    units = [
        {
            "tenant": unit.id,
            "name": unit.name,
            "parent": unit.parent,
            "own": unit.id == caller.tenant,
            "policy": _current(unit.id).__dict__,
            "approvers": _approvers(unit.id),
            "children": children[unit.id],
        }
        for unit in org
    ]
    me = _self_state(caller)
    return {
        "units": units,
        "me": {
            "otp_configured": me.has_otp,
            "password_configured": me.has_password,
            "via_passkey": me.via_passkey,
        },
        "changes": login_store.changes(caller.tenant),
    }


@router.post(
    "/v1/workflow/login-policies/{unit}",
    response_model=PolicyApplied,
    responses=error_responses(403, 409, 502, 503),
)
def change_policy(unit: str, change: Annotated[PolicyChange, Body()], caller: CallerDep) -> dict:
    """Đặt cách đăng nhập của đơn vị `unit` (mã tenant) trong org của người gọi; áp từ lần đăng nhập sau.
    Chỉ quản trị org.

    Không hạ được OTP của người duyệt: `approvers` chỉ gỡ yêu cầu chung của đơn vị, vai trò của từng người
    giữ nguyên.
    """
    # Tên tham số khác `tenant`: caller_from_token đã có tham số header tên đó, FastAPI sẽ nhầm thành tham số
    # đường dẫn.
    tenant = unit_in_org(_org(caller), unit).id
    after = LoginPolicy(otp=change.otp, passkey=change.passkey)
    with _change_lock:
        group = _group(tenant)
        before = policy_of(login_admin.group_roles(group))
        if before != after:
            check_self_risk(
                self_risk(caller, tenant, before, after, _self_state(caller)), change.confirm_self
            )
            after = _apply(group, tenant, caller, before, after)
    return {"tenant": tenant, "before": before.__dict__, "after": after.__dict__, "changed": before != after}


def _apply(group: str, tenant: str, caller: Caller, before: LoginPolicy, after: LoginPolicy) -> LoginPolicy:
    done: list[tuple[str, bool]] = []
    failure: Denied | None = None
    for role, on in role_changes(before, after):
        try:
            login_admin.set_group_role(group, role, on)
        except Denied as error:
            failure = error
            break
        done.append((role, on))
    reached = applied(before, done)
    if done:
        try:
            login_store.record_change(tenant, caller.tenant, caller.sub, caller.username, before, reached)
        except Denied:
            _undo(group, tenant, done)
            raise
    if failure is not None:
        raise failure
    return reached


def _undo(group: str, tenant: str, done: list[tuple[str, bool]]) -> None:
    for role, on in reversed(done):
        try:
            login_admin.set_group_role(group, role, not on)
        except Denied as error:
            # Không trả lại được: Keycloak đã đổi mà không có dòng nhật ký. Ghi log để người vận hành thấy và
            # sửa.
            log.error(
                "Không trả lại vai trò %s của tenant %s sau khi ghi nhật ký lỗi: %s",
                role,
                tenant,
                error.reason,
            )
            raise Denied(
                503,
                f"Đã đổi cách đăng nhập của {tenant} nhưng không ghi được nhật ký và không trả lại được; "
                f"báo người vận hành kiểm tra vai trò của group trên Keycloak.",
            ) from error


def _group(tenant: str) -> str:
    group = login_admin.group_id(tenant)
    if group is None:
        raise Denied(
            502,
            f"Keycloak chưa có group của đơn vị {tenant}; báo người vận hành tạo tài khoản cho đơn vị trước.",
        )
    return group


def _current(tenant: str) -> LoginPolicy:
    group = login_admin.group_id(tenant)
    # Đơn vị chưa có tài khoản nào thì chưa có group: chưa ai đăng nhập được, chính sách là mặc định.
    return policy_of(login_admin.group_roles(group) if group else ())


def _approvers(tenant: str) -> int | None:
    # Đọc bằng client chỉ đọc của thông báo (keycloak.py). Không đọc được thì để trống, trang vẫn chạy và phần
    # tư vấn nói là chưa biết, thay vì đoán là không có người duyệt.
    try:
        holders = keycloak.holders(tenant, APPROVER_ROLE)
    except Denied as error:
        log.warning("Không đọc được người duyệt của %s: %s", tenant, error.reason)
        return None
    return None if holders is None else len(holders)


def _self_state(caller: Caller) -> SelfState:
    types = login_admin.credential_types(caller.sub)
    return SelfState(
        has_otp="otp" in types,
        has_password="password" in types,
        via_passkey=PASSKEY_METHOD in caller.methods,
    )
