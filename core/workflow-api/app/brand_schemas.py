# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Dạng thương hiệu của org mà trang "Thương hiệu" gửi lên và /v1/branding trả về (ADR 0108). Chép luật của
# contracts/branding.schema.json, vì image của workflow-api không có thư mục contracts/;
# tests/test_brand_schemas.py chạy mọi ví dụ đúng và sai của hợp đồng qua model này để hai bản không lệch
# nhau. Tương phản của sắc độ tự khai kiểm ở brand_rules.py, như schema để phần đó cho giao diện đo.

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Palette = Literal["blue", "indigo", "violet", "grape", "pink", "dark"]
Shade = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Shades = Annotated[list[Shade], Field(min_length=10, max_length=10)]
Color = Palette | Shades
Illustration = Literal["geometric", "horizon", "landscape"]


def _text(limit: int) -> type[str]:
    return Annotated[str, StringConstraints(min_length=1, max_length=limit, pattern=r"\S")]  # type: ignore[return-value]


class _Strict(BaseModel):
    """Không nhận khóa lạ, và không nhận null cho trường tùy chọn: schema không cho null, và một null lọt vào
    bị model_dump bỏ đi lặng lẽ, khác với điều người gửi định ghi."""

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _no_null(cls, value: object) -> object:
        if isinstance(value, dict) and any(item is None for item in value.values()):
            raise ValueError("trường tùy chọn không ghi thì bỏ hẳn khóa, không ghi null")
        return value


class Highlight(_Strict):
    title: _text(40)
    text: _text(140)


class Contact(_Strict):
    label: _text(40)
    value: _text(120)


class Link(_Strict):
    label: _text(60)
    # Chỉ https, như schema: liên kết javascript: hay http: trên trang công khai là đường tấn công.
    url: Annotated[str, StringConstraints(max_length=300, pattern=r"^https://[^\s]+$")]


class Welcome(_Strict):
    intro: _text(600) | None = None
    note: _text(120) | None = None
    tagline: _text(80) | None = None
    highlights: Annotated[list[Highlight], Field(max_length=3)] | None = None
    illustration: Illustration | None = None
    contacts: Annotated[list[Contact], Field(max_length=6)] | None = None
    hours: Annotated[list[_text(120)], Field(max_length=4)] | None = None
    links: Annotated[list[Link], Field(max_length=6)] | None = None


class RoleLabels(_Strict):
    """Tên gọi vai trò của lõi theo cách gọi của org (ADR 0117); khóa không ghi dùng tên trung tính."""

    user: _text(40) | None = None
    manager: _text(40) | None = None
    tenant_admin: _text(40) | None = None
    rollup_reader: _text(40) | None = None


class Branding(_Strict):
    """Nội dung branding.json (contracts/branding.schema.json)."""

    name: _text(80)
    short_name: _text(24)
    assistant_name: _text(24) | None = None
    logo: (
        Annotated[str, StringConstraints(pattern=r"^/brand/[A-Za-z0-9][A-Za-z0-9._-]*\.(svg|png|webp)$")]
        | None
    ) = None
    color: Color
    secondary_color: Color | None = None
    radius: Literal[6, 4, 8] | None = None
    font: Literal["be-vietnam-pro", "system"] | None = None
    background: Literal["gray", "white", "tint"] | None = None
    welcome: Welcome | None = None
    role_labels: RoleLabels | None = None

    def as_json(self) -> dict:
        """Dạng ghi vào CSDL và trả cho giao diện: đúng các khóa người gửi đã ghi."""
        return self.model_dump(mode="json", exclude_none=True)


class BrandingRecord(BaseModel):
    """Bản ghi thương hiệu của org cho trang "Thương hiệu"."""

    branding: dict = Field(description="Nội dung đúng contracts/branding.schema.json")
    updated_by: str = Field(description="Tên đăng nhập của người sửa gần nhất")
    updated_at: str


class BrandingAdmin(BaseModel):
    """Trạng thái cho trang "Thương hiệu": bản ghi đang dùng (nếu có) và tên trong branding.json của bản
    cài."""

    org_tenant: str
    record: BrandingRecord | None
    file_name: str | None = Field(
        description="Tên trong branding.json của thư mục thương hiệu; None khi không đọc được"
    )
    logo_max_bytes: int
