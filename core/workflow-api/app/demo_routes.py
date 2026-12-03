# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Danh sách tài khoản demo cho trang đăng nhập của bản demo (ADR 0113). Không cần token: theme đăng nhập của
# Keycloak (resources/js/demo-accounts.js) gọi qua cổng trước khi có ai đăng nhập. Chỉ bật khi .env có
# MORTISE_DEMO_PIN; danh sách và mật khẩu demo chỉ trả sau khi mã đúng (demo_pin.py khóa tạm khi sai nhiều
# lần). Bản cài chỉ chạy trên máy này (settings.demo_local) không đặt mã thì danh sách mở luôn, không hỏi mã:
# người duy nhất mở được trang là người ngồi ở máy đó. Bấm một tài khoản vẫn đăng nhập qua Keycloak như
# thường, người duyệt vẫn nhập OTP. Tài khoản demo là tài khoản `make seed` tạo (email <tên>@demo.invalid);
# tài khoản tạo trên trang "Người dùng" không bao giờ vào danh sách. PIN và mật khẩu không vào log.

import math
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Response
from pydantic import BaseModel, Field

from . import db, demo_otp, login_admin, user_keycloak
from .config import settings
from .demo_pin import PinGate
from .login_policy import policy_of
from .policy import Denied
from .schemas import error_responses
from .user_schemas import Strict

router = APIRouter()
gate = PinGate(settings.demo_pin if settings.demo_password else "")

Role = Literal["tenant_admin", "manager", "rollup_reader", "user"]
# Vai trò hiện trên danh sách, cao nhất trước: một tài khoản chỉ hiện vai trò cao nhất của nó.
RANK: tuple[Role, ...] = ("tenant_admin", "manager", "rollup_reader", "user")
ACCOUNTS = """
SELECT u.username, u.tenant_id, coalesce(t.name, u.tenant_id), t.parent_id IS NULL, u.roles, u.otp_required,
    coalesce(t.parent_id, u.tenant_id) = :org
FROM core.users u LEFT JOIN core.tenants t ON t.id = u.tenant_id
WHERE u.enabled AND u.sub = ANY(CAST(:subs AS text[]))
"""


class DemoState(BaseModel):
    enabled: bool = Field(description="Bản cài có mở danh sách tài khoản demo không")
    pin: bool = Field(
        description="Phải nhập mã PIN mới mở được danh sách (không, ở bản cài chỉ chạy trên máy này)"
    )


class DemoPin(Strict):
    pin: str | None = Field(
        default=None, pattern=r"^[0-9]{4}$", description="Mã PIN 4 số của bản demo; bỏ trống khi không cần mã"
    )


class DemoAccount(BaseModel):
    username: str
    unit: str = Field(description="Tên hiển thị của đơn vị")
    root: bool = Field(description="Đơn vị gốc của org (không có đơn vị cấp trên)")
    role: Role = Field(description="Vai trò cao nhất của tài khoản")
    otp: bool = Field(description="Đăng nhập phải nhập thêm mã OTP")


class DemoOtp(BaseModel):
    code: str = Field(description="Mã OTP 6 số hiện tại của tài khoản demo")


class DemoAccounts(BaseModel):
    password: str = Field(description="Mật khẩu chung của tài khoản demo (DEMO_USER_PASSWORD)")
    accounts: list[DemoAccount]


def _open() -> bool:
    """Không cần mã: bản cài chỉ chạy trên máy này, không đặt mã PIN và có mật khẩu demo để điền."""
    return settings.demo_local and bool(settings.demo_password) and not gate.enabled


@router.get("/v1/demo-accounts", response_model=DemoState)
def demo_state(response: Response) -> dict:
    """Trả 200 cả khi tắt, để trang đăng nhập của bản cài thật không có lời gọi lỗi nào."""
    response.headers["Cache-Control"] = "no-store"
    return {"enabled": gate.enabled or _open(), "pin": gate.enabled}


@router.post(
    "/v1/demo-accounts", response_model=DemoAccounts, responses=error_responses(403, 404, 429, 502, 503)
)
def demo_accounts(body: Annotated[DemoPin, Body()], response: Response) -> dict:
    """Kiểm mã (lần sai được tính) rồi trả tài khoản demo đang bật, theo đơn vị. Bản cài chỉ chạy trên máy
    này và không đặt mã thì trả luôn, không cần mã."""
    response.headers["Cache-Control"] = "no-store"
    if _open():
        return {"password": settings.demo_password, "accounts": _accounts()}
    if gate.enabled and body.pin is None:
        raise Denied(403, "Cần mã PIN 4 số để mở danh sách tài khoản demo.")
    outcome, left, wait = gate.check(body.pin or "")
    if outcome == "off":
        raise Denied(404, "Bản cài này không mở danh sách tài khoản demo.")
    if outcome == "wrong":
        raise Denied(403, f"Mã PIN không đúng; còn {left} lần thử trước khi tạm khóa.")
    if outcome == "locked":
        raise Denied(
            429, f"Nhập sai mã nhiều lần nên danh sách tạm khóa; thử lại sau {math.ceil(wait / 60)} phút."
        )
    return {"password": settings.demo_password, "accounts": _accounts()}


def _accounts() -> list[dict]:
    subs = sorted(user_keycloak.demo_subs())
    rows = db._read(lambda c: c.run(ACCOUNTS, subs=subs, org=settings.org_tenant), "tài khoản demo")
    everyone = _otp_for_all({row[1] for row in rows})
    ordered = []
    for username, tenant, unit, root, roles, otp_required, in_org in rows:
        role = next((r for r in RANK if r in roles), "user")
        account = {
            "username": username,
            "unit": unit,
            "root": root,
            "role": role,
            # manager luôn gộp otp_required của client (ADR 0011), cột otp_required chỉ ghi vai trò gán riêng.
            "otp": "manager" in roles or otp_required or tenant in everyone,
        }
        # Đơn vị của org chạy bản cài trước, đơn vị gốc trước đơn vị con; trong đơn vị, vai trò cao trước.
        ordered.append(((not in_org, not root, unit, RANK.index(role), username), account))
    return [account for _, account in sorted(ordered, key=lambda pair: pair[0])]


def _otp_for_all(tenants: set[str]) -> set[str]:
    """Đơn vị bắt mọi tài khoản nhập OTP (trang "Đăng nhập", ADR 0040). Thiếu client đọc chính sách thì coi
    như không có, danh sách vẫn mở được; nhãn OTP khi đó chỉ theo vai trò."""
    if not login_admin.configured():
        return set()
    found = set()
    for tenant in tenants:
        group = login_admin.group_id(tenant)
        if group and policy_of(login_admin.group_roles(group)).otp == "all":
            found.add(tenant)
    return found


@router.post("/v1/demo-accounts/otp", response_model=DemoOtp, responses=error_responses(404))
def demo_otp_code(response: Response) -> dict:
    """Mã OTP hiện tại của tài khoản demo, chỉ ở bản cài chỉ chạy trên máy này không đặt mã PIN; nơi khác
    404, người đăng nhập nhập mã từ ứng dụng OTP như thường."""
    response.headers["Cache-Control"] = "no-store"
    if not (_open() and settings.demo_otp_secret):
        raise Denied(404, "Bản cài này không điền sẵn mã OTP demo.")
    return {"code": demo_otp.code(settings.demo_otp_secret)}
