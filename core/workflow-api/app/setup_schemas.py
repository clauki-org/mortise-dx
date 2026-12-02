# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Hình dạng thân request và phản hồi của trang thiết lập lần đầu (ADR 0109). FastAPI sinh OpenAPI từ đây vào
# contracts/workflow-api.openapi.json; đổi model thì chạy `make contracts`. Không thân nào có trường tenant
# hay vai trò: tenant gốc lấy từ core.setup_state, vai trò luôn là tenant_admin.

from pydantic import BaseModel, Field

from .setup_rules import CODE_MAX
from .user_schemas import Strict, User


class SetupState(BaseModel):
    state: str = Field(
        description="open: bản cài đang chờ thiết lập (đã khóa hay không có bước này thì trả lỗi)"
    )


class SetupCode(Strict):
    code: str = Field(
        max_length=CODE_MAX, description="Mã thiết lập in ra lúc cài; gạch và chữ thường đều nhận"
    )


class SetupApp(BaseModel):
    app: str
    name: str
    description: str | None = None
    requires: list[str] = Field(description="Gói phải chọn cùng thì gói này mới chạy")
    enabled: bool = Field(description="Trạng thái hiện tại; mẫu trong cài mọi gói ở trạng thái tắt")


class SetupApps(BaseModel):
    apps: list[SetupApp]


class SetupAdmin(Strict):
    username: str = Field(
        description="Tên đăng nhập: 3 đến 50 ký tự a-z, 0-9, dấu chấm, gạch dưới, gạch ngang"
    )
    display_name: str = Field(description="Tên hiển thị, 1 đến 100 ký tự")
    email: str | None = Field(default=None, description="Email; bỏ trống được, chưa xác minh")


class SetupRequest(Strict):
    code: str = Field(max_length=CODE_MAX)
    org_name: str = Field(max_length=200, description="Tên hiển thị của org (tenant gốc), 1 đến 100 ký tự")
    apps: list[str] = Field(max_length=100, description="Gói bật cho org; gói khác tắt")
    admin: SetupAdmin


class SetupDone(BaseModel):
    org_name: str
    apps: list[str] = Field(description="Gói đang bật sau khi thiết lập")
    user: User
    password: str = Field(
        description="Mật khẩu tạm của quản trị đầu tiên, chỉ trả một lần, không lưu ở đâu; đổi ở lần đăng "
        "nhập đầu"
    )
