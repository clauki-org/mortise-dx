# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Danh sách tài khoản demo cho trang đăng nhập của bản demo (ADR 0113). Không cần token: theme đăng nhập của
# Keycloak (resources/js/demo-accounts.js) gọi qua cổng trước khi có ai đăng nhập. Chỉ bật khi .env có
# MORTISE_DEMO_PIN; danh sách và mật khẩu demo chỉ trả sau khi mã đúng (demo_pin.py khóa tạm khi sai nhiều
# lần). Bản cài chỉ chạy trên máy này (settings.demo_local) không đặt mã thì danh sách mở luôn, không hỏi mã:
# người duy nhất mở được trang là người ngồi ở máy đó. MORTISE_DEMO_OPEN=on mở danh sách như vậy cả ở bản cài
# công khai, cho buổi trình bày có dữ liệu hư cấu (cập nhật 2026-12-08 của ADR 0113). Bấm một tài khoản vẫn
# đăng nhập qua Keycloak như thường, người duyệt vẫn qua bước OTP; trang nhập OTP điền sẵn mã OTP demo khi gửi
# kèm đúng mã PIN (hay ở bản cài cục bộ không đặt mã), lần sai tính chung với lần sai của danh sách, và chỉ
# cho tài khoản demo còn khóa OTP chung (tài khoản khác có khóa riêng, mã chung điền vào là sai). Tài khoản
# demo là tài khoản `make seed` tạo (email <tên>@demo.invalid); tài khoản tạo trên trang "Người dùng" không
# bao giờ vào danh sách. PIN, mật khẩu và mã OTP không vào log.
# Bản cài có org (MORTISE_ORG_TENANT) chỉ liệt kê tài khoản của org đó và các đơn vị con: tài khoản demo của
# lõi (Tỉnh Thanh Lam) có ở mọi bản cài vì smoke, e2e cần, nhưng hiện trên trang đăng nhập của công ty thì
# người xem tưởng hai org dùng chung một bản cài. Tên vai trò theo thương hiệu của org (role_labels.py, ADR
# 0117).

import math
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Response
from pydantic import BaseModel, Field

from . import db, demo_otp, login_admin, role_labels, user_keycloak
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
# Cột cuối: tài khoản thuộc org chạy bản cài, gốc hay đơn vị con ở mọi cấp. UNION (không ALL) như
# login_store.py để parent_id lỡ thành vòng thì truy vấn vẫn dừng.
ACCOUNTS = """
WITH RECURSIVE org AS (
    SELECT id FROM core.tenants WHERE id = :org AND parent_id IS NULL
    UNION
    SELECT t.id FROM core.tenants t JOIN org ON t.parent_id = org.id
)
SELECT u.username, u.tenant_id, coalesce(t.name, u.tenant_id), t.parent_id IS NULL, u.roles, u.otp_required,
    u.tenant_id IN (SELECT id FROM org)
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


class DemoOtpAsk(DemoPin):
    username: str | None = Field(
        default=None,
        max_length=255,
        description="Tên đăng nhập đang ở trang nhập OTP; chỉ tài khoản demo còn khóa OTP chung nhận mã",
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
    role_labels: dict[Role, str] = Field(
        description="Tên gọi từng vai trò theo thương hiệu của org (role_labels của branding.json, ADR 0117)"
    )


def _open() -> bool:
    """Không cần mã: bản cài chỉ chạy trên máy này hay đã bật MORTISE_DEMO_OPEN, không đặt mã PIN và có mật
    khẩu demo để điền. Đặt mã PIN thì vẫn hỏi mã."""
    return (settings.demo_local or settings.demo_open) and bool(settings.demo_password) and not gate.enabled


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
    if not _open():
        _require_pin(body.pin, "Bản cài này không mở danh sách tài khoản demo.")
    return _listing()


def _require_pin(pin: str | None, off: str) -> None:
    """Kiểm mã PIN qua `gate` chung, báo lỗi nếu không qua. Danh sách và mã OTP dùng chung hàm này: lần sai ở
    đường nào cũng vào một bộ đếm, không có đường thứ hai để dò mã. Thiếu mã thì không tốn lượt."""
    if gate.enabled and pin is None:
        raise Denied(403, "Cần mã PIN 4 số để mở danh sách tài khoản demo.")
    outcome, left, wait = gate.check(pin or "")
    if outcome == "off":
        raise Denied(404, off)
    if outcome == "wrong":
        raise Denied(403, f"Mã PIN không đúng; còn {left} lần thử trước khi tạm khóa.")
    if outcome == "locked":
        raise Denied(
            429, f"Nhập sai mã nhiều lần nên danh sách tạm khóa; thử lại sau {math.ceil(wait / 60)} phút."
        )


def _listing() -> dict:
    return {
        "password": settings.demo_password,
        "accounts": _accounts(),
        "role_labels": role_labels.resolved(),
    }


def _accounts() -> list[dict]:
    subs = sorted(user_keycloak.demo_subs())
    rows = db._read(lambda c: c.run(ACCOUNTS, subs=subs, org=settings.org_tenant), "tài khoản demo")
    # Bản cài chưa khai org (MORTISE_ORG_TENANT trống) thì không biết org nào là của mình: liệt kê mọi
    # tài khoản demo.
    if settings.org_tenant:
        rows = [row for row in rows if row[6]]
    everyone = _otp_for_all({row[1] for row in rows})
    ordered = []
    for username, tenant, unit, root, roles, otp_required, _in_org in rows:
        role = next((r for r in RANK if r in roles), "user")
        account = {
            "username": username,
            "unit": unit,
            "root": root,
            "role": role,
            # manager luôn gộp otp_required của client (ADR 0011), cột otp_required chỉ ghi vai trò gán riêng.
            "otp": "manager" in roles or otp_required or tenant in everyone,
        }
        # Đơn vị gốc trước đơn vị con; trong đơn vị, vai trò cao trước.
        ordered.append(((not root, unit, RANK.index(role), username), account))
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


@router.post(
    "/v1/demo-accounts/otp", response_model=DemoOtp, responses=error_responses(403, 404, 429, 502, 503)
)
def demo_otp_code(response: Response, body: Annotated[DemoOtpAsk | None, Body()] = None) -> dict:
    """Mã OTP hiện tại của khóa chung, để trang nhập OTP của tài khoản demo `username` điền sẵn. Bản cài có mã
    PIN đòi đúng mã đó, như danh sách: ai có mã đã nhận mật khẩu chung của tài khoản demo, mã OTP của cùng tài
    khoản không lộ thêm gì. Bản cài chỉ chạy trên máy này không đặt mã thì không cần mã. Bản cài khác 404,
    người đăng nhập nhập mã từ ứng dụng OTP như thường."""
    response.headers["Cache-Control"] = "no-store"
    off = "Bản cài này không điền sẵn mã OTP demo."
    # Thiếu khóa thì không có gì để trả: 404 trước khi kiểm mã, không tốn lượt.
    if not settings.demo_otp_secret:
        raise Denied(404, off)
    if not _open():
        _require_pin(body.pin if body else None, off)
    # Kiểm tên sau mã PIN: kiểm trước thì người không có mã dò được tên nào là tài khoản demo mà không tốn
    # lượt. Tài khoản khác 404 chứ không 403, vì trang OTP bỏ mã PIN đã giữ khi nhận 403.
    username = (body.username or "").strip().lower() if body else ""
    if not username or not user_keycloak.configured() or not user_keycloak.shares_demo_otp(username):
        raise Denied(404, "Tài khoản này không dùng khóa OTP demo; nhập mã từ ứng dụng OTP.")
    return {"code": demo_otp.code(settings.demo_otp_secret)}
