# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# API của trang thiết lập lần đầu /setup (ADR 0109): không cần token, nên mọi lối vào đều đòi mã thiết lập
# dùng một lần và chỉ mở khi bản cài còn chờ thiết lập (core.setup_state). Cổng mở riêng ba đường này, giới
# hạn tần suất theo địa chỉ (core/apisix/apisix.yaml). main.py gắn router. Thứ tự trong lần hoàn tất: kiểm dữ
# liệu gửi lên (không tốn lượt), kiểm mã (lần sai được tính), rồi một giao dịch CSDL bao quanh lời gọi
# Keycloak (setup_store.complete): tài khoản tạo ở trạng thái tắt, chỉ bật sau COMMIT. Mật khẩu tạm chỉ có
# trong phản hồi, không vào log, CSDL hay lời báo lỗi.

from typing import Annotated

from fastapi import APIRouter, Body

from . import setup_store, user_keycloak
from .policy import ADMIN_ROLE
from .schemas import error_responses
from .setup_rules import check_org_name, code_hash, plan_apps, refuse
from .setup_schemas import SetupApps, SetupCode, SetupDone, SetupRequest, SetupState
from .user_keycloak import Account
from .user_routes import temporary_password
from .user_rules import check_new_user

router = APIRouter()


@router.get("/v1/setup", response_model=SetupState, responses=error_responses(404, 410, 503))
def setup_state() -> dict:
    """Bản cài có đang chờ thiết lập không. Không có bước này thì 404, đã xong thì 410."""
    state = setup_store.status()
    if state != "open":
        refuse(state)
    return {"state": "open"}


@router.post(
    "/v1/setup/code", response_model=SetupApps, responses=error_responses(403, 404, 409, 410, 429, 503)
)
def setup_code(body: Annotated[SetupCode, Body()]) -> dict:
    """Kiểm mã (lần sai được tính) và trả gói đã cài để chọn. Danh sách gói chỉ trả sau khi mã đúng."""
    refuse(*setup_store.check(code_hash(body.code)))
    return {"apps": [_app(a) for a in setup_store.apps()]}


@router.post(
    "/v1/setup/complete",
    status_code=201,
    response_model=SetupDone,
    responses=error_responses(400, 403, 404, 409, 410, 429, 502, 503),
)
def setup_complete(body: Annotated[SetupRequest, Body()]) -> dict:
    """Đặt tên org, bật gói đã chọn, tạo quản trị đầu tiên (tenant_admin ở tenant gốc, mật khẩu tạm) và khóa
    /setup vĩnh viễn, trong một giao dịch CSDL; hai lần gửi cùng lúc chỉ một lần thành công."""
    org_name = check_org_name(body.org_name)
    username, name, email = check_new_user(body.admin.username, body.admin.display_name, body.admin.email)
    hashed = code_hash(body.code)
    refuse(*setup_store.check(hashed))
    password = temporary_password()

    def create_admin(root: str) -> Account:
        # Tắt cho tới khi CSDL COMMIT: lỗi giữa chừng mà xóa bù cũng lỗi thì tài khoản sót lại không đăng
        # nhập được.
        sub = user_keycloak.create(username, name, email, root, enabled=False)
        try:
            user_keycloak.set_password(sub, password)
            user_keycloak.change_roles(sub, frozenset({ADMIN_ROLE}), frozenset())
            return user_keycloak.account(sub, root)
        except BaseException:
            setup_store.drop(user_keycloak.delete, sub, username)
            raise

    chosen = sorted(set(body.apps))
    account = setup_store.complete(
        hashed,
        org_name,
        lambda installed: plan_apps(installed, chosen),
        create_admin,
        user_keycloak.delete,
        lambda sub: user_keycloak.set_enabled(sub, True),
    )
    user = {
        "sub": account.sub,
        "username": account.username,
        "display_name": account.display_name,
        "roles": list(account.roles),
        "otp_required": account.otp_required,
        "enabled": account.enabled,
    }
    return {"org_name": org_name, "apps": chosen, "user": user, "password": password}


def _app(app) -> dict:
    return {
        "app": app.app,
        "name": app.name,
        "description": app.description,
        "requires": list(app.requires),
        "enabled": app.enabled,
    }
