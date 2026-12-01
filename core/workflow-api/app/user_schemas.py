# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Hình dạng thân request và phản hồi của trang "Người dùng" (ADR 0097). Như schemas.py, FastAPI sinh OpenAPI
# từ đây vào contracts/workflow-api.openapi.json; đổi model thì chạy `make contracts`. Không thân nào có
# trường tenant hay group: đơn vị luôn là đơn vị trong token của người gọi.

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    # Khóa lạ là gửi nhầm hay thử chuyển tài khoản sang đơn vị khác; bỏ qua thì người gửi tưởng đã làm được.
    model_config = ConfigDict(extra="forbid")


class NewUser(Strict):
    username: str = Field(
        description="Tên đăng nhập: 3 đến 50 ký tự a-z, 0-9, dấu chấm, gạch dưới, gạch ngang"
    )
    display_name: str = Field(description="Tên hiển thị, 1 đến 100 ký tự")
    email: str | None = Field(default=None, description="Email; bỏ trống được, chưa xác minh")
    roles: list[str] = Field(
        default_factory=list, description="Vai trò thêm ngoài user, trong danh sách cho phép"
    )
    otp_required: bool = Field(default=False, description="Bắt riêng tài khoản này nhập OTP")


class RolesChange(Strict):
    roles: list[str] = Field(
        description="Vai trò sau khi đổi, trong manager, tenant_admin, rollup_reader (chỉ đơn vị có đơn "
        "vị con); user luôn có. Vai trò khác do người vận hành gán giữ nguyên"
    )
    otp_required: bool = Field(description="Bắt riêng tài khoản này nhập OTP")


class EnabledChange(Strict):
    enabled: bool = Field(description="false: khóa tài khoản và đóng mọi phiên đang mở")


class User(BaseModel):
    sub: str
    username: str
    display_name: str
    roles: list[str] = Field(description="Vai trò realm hiệu lực, như realm_access.roles của token")
    otp_required: bool
    enabled: bool
    updated_at: str | None = Field(default=None, description="Lần danh bạ ghi tài khoản này, ISO 8601")


class UserPage(BaseModel):
    users: list[User]
    total: int = Field(description="Số tài khoản khớp bộ lọc")
    me: str = Field(description="sub của người gọi: trang không cho sửa dòng này")
    assignable: list[str] = Field(description="Vai trò gán được ở đơn vị này")


class TemporaryPassword(BaseModel):
    user: User
    password: str = Field(
        description="Mật khẩu tạm, chỉ trả một lần, không lưu ở đâu; người dùng phải đổi ở lần đăng nhập đầu"
    )
