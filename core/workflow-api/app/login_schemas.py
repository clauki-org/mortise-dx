# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Hình dạng thân request và phản hồi của trang "Đăng nhập" (ADR 0079). Như schemas.py, FastAPI sinh OpenAPI từ
# đây vào contracts/workflow-api.openapi.json; đổi model thì chạy `make contracts`.

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Policy(BaseModel):
    otp: Literal["all", "approvers"] = Field(
        description="all: mọi tài khoản của đơn vị nhập OTP; approvers: chỉ người duyệt và người được gán "
        "otp_required riêng (mặc định)"
    )
    passkey: bool = Field(description="Cho đăng nhập bằng Passkey")


class PolicyChange(BaseModel):
    # Khóa lạ là gửi nhầm; bỏ qua thì người đổi tưởng đã đổi điều không có.
    model_config = ConfigDict(extra="forbid")

    otp: Literal["all", "approvers"]
    passkey: bool
    confirm_self: bool = Field(
        default=False,
        description="Người đổi đã đọc và chấp nhận cảnh báo về cách chính họ đăng nhập lần sau; thiếu thì "
        "đổi có rủi ro cho chính người đổi nhận 409",
    )


class Unit(BaseModel):
    tenant: str
    name: str
    parent: str | None = Field(description="Đơn vị cấp trên; null với đơn vị gốc của org")
    own: bool = Field(description="Đơn vị của chính người gọi")
    policy: Policy
    approvers: int | None = Field(
        description="Số người duyệt (vai trò manager) đang bật trong đơn vị; null khi chưa đọc được từ "
        "Keycloak"
    )
    children: int = Field(description="Số đơn vị con trực tiếp")


class Me(BaseModel):
    otp_configured: bool = Field(description="Người gọi đã cài OTP")
    password_configured: bool = Field(description="Người gọi có mật khẩu")
    via_passkey: bool = Field(description="Phiên hiện tại đăng nhập bằng Passkey (amr có hwk)")


class Change(BaseModel):
    tenant: str
    actor: str = Field(description="Tên đăng nhập của người đổi")
    before: Policy
    after: Policy
    at: str = Field(description="Thời điểm đổi, ISO 8601")


class LoginPolicies(BaseModel):
    units: list[Unit]
    me: Me
    changes: list[Change] = Field(description="Các lần đổi gần nhất trong org, mới nhất trước")


class PolicyApplied(BaseModel):
    tenant: str
    before: Policy
    after: Policy
    changed: bool = Field(description="false khi chính sách đã đúng như yêu cầu, không có gì để đổi")
