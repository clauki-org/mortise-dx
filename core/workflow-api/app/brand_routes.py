# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# API của trang "Thương hiệu" (ADR 0108). Quản trị org đọc, ghi, bỏ bản ghi thương hiệu ở
# /v1/workflow/branding (cổng kiểm token). Hai đường công khai, không token, chỉ trả thương hiệu của org chạy
# bản cài: /v1/branding cho giao diện đọc trước khi đăng nhập (404 khi chưa có bản ghi, giao diện dùng
# branding.json) và /v1/branding/login.css cho trang đăng nhập Keycloak nạp sau brand.css sinh từ tệp.
# workflow-api không cầm quyền quản trị Keycloak: tên org trên trang đăng nhập (displayName của realm) do make
# seed đặt theo bản ghi, nên đổi ở lần seed sau; màu, logo, khẩu hiệu đổi ngay qua login.css.

import json
import logging
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Body, Depends
from fastapi.responses import JSONResponse, Response

from . import brand_store, role_labels
from .auth import caller_from_token
from .brand_css import css_for
from .brand_rules import LOGO_MAX_BYTES, check_contrast, check_logo_file, check_org_admin, uploaded_logo
from .brand_schemas import Branding, BrandingAdmin
from .config import settings
from .policy import Caller, Denied
from .schemas import ErrorBody, error_responses

log = logging.getLogger("workflow-api.brand")
router = APIRouter()
CallerDep = Annotated[Caller, Depends(caller_from_token)]
# Đổi thương hiệu là có hiệu lực ở lần tải trang sau: trình duyệt hỏi lại mỗi lần.
NO_CACHE = {"Cache-Control": "no-cache"}
LOGIN_CSS_HEADER = "/* Thương hiệu chỉnh trên trang Thương hiệu (ADR 0108); trống khi org chưa chỉnh. */\n"


def _file_name() -> str | None:
    try:
        name = json.loads(Path(settings.branding_file).read_text(encoding="utf-8")).get("name")
    except (OSError, ValueError, AttributeError) as error:
        log.warning("Không đọc được tên trong %s: %s", settings.branding_file, error)
        return None
    return name if isinstance(name, str) and name.strip() else None


def _state() -> dict:
    return {
        "org_tenant": settings.org_tenant,
        "record": brand_store.record(settings.org_tenant),
        "file_name": _file_name(),
        "logo_max_bytes": LOGO_MAX_BYTES,
    }


@router.get("/v1/workflow/branding", response_model=BrandingAdmin, responses=error_responses(403, 503))
def admin_state(caller: CallerDep) -> dict:
    """Bản ghi thương hiệu đang dùng (nếu có) và tên trong branding.json của bản cài. Chỉ quản trị org."""
    check_org_admin(caller, settings.org_tenant)
    return _state()


@router.put("/v1/workflow/branding", response_model=BrandingAdmin, responses=error_responses(403, 503))
def save_branding(branding: Annotated[Branding, Body()], caller: CallerDep) -> dict:
    """Ghi thương hiệu của org; có hiệu lực ở lần tải trang sau. Logo tải lên phải là ảnh PNG, WebP đã quét
    sạch do chính người gọi tải lên trước qua /v1/files (logo đang dùng thì giữ được). Chỉ quản trị org."""
    check_org_admin(caller, settings.org_tenant)
    content = branding.as_json()
    check_contrast(content)
    logo = uploaded_logo(content.get("logo"))
    if logo is not None:
        current = brand_store.record(caller.tenant)
        kept = current is not None and current["branding"].get("logo") == content["logo"]
        check_logo_file(brand_store.logo_file(logo[0], caller.tenant), caller.sub, logo[1], kept)
    brand_store.save(caller.tenant, content, logo[0] if logo else None, caller.sub, caller.username)
    return _state()


@router.delete("/v1/workflow/branding", response_model=BrandingAdmin, responses=error_responses(403, 503))
def reset_branding(caller: CallerDep) -> dict:
    """Bỏ bản ghi: giao diện và trang đăng nhập dùng lại branding.json của bản cài. Chỉ quản trị org."""
    check_org_admin(caller, settings.org_tenant)
    brand_store.delete(caller.tenant, caller.sub)
    return _state()


@router.get(
    "/v1/branding",
    response_model=Branding,
    response_model_exclude_none=True,
    responses={404: {"model": ErrorBody}, 503: {"model": ErrorBody}},
)
def public_branding() -> JSONResponse:
    """Công khai, không token: thương hiệu org đã chỉnh trên giao diện, đúng contracts/branding.schema.json.
    404 khi chưa có bản ghi; giao diện khi đó đọc /branding.json."""
    found = brand_store.record(settings.org_tenant) if settings.org_tenant else None
    if found is None:
        return JSONResponse(
            {"error": "Org chưa chỉnh thương hiệu; dùng /branding.json."}, 404, headers=NO_CACHE
        )
    # Bản ghi lưu trước khi có role_labels (ADR 0117) không mang trường này; trả nguyên bản ghi thì
    # giao diện của bản cài chính quyền mất tên "Cán bộ" mà mẫu cài ghi trong tệp. Nên ghép tên vai trò
    # của tệp, bản ghi thắng từng khóa.
    labels = role_labels.over_file(found["branding"])
    body = {**found["branding"], "role_labels": labels} if labels else found["branding"]
    return JSONResponse(body, headers=NO_CACHE)


@router.get(
    "/v1/branding/login.css",
    response_class=Response,
    responses={200: {"description": "Biến --mortise-* của theme đăng nhập", "content": {"text/css": {}}}},
)
def login_css() -> Response:
    """Công khai, không token: biến CSS của trang đăng nhập theo thương hiệu đã chỉnh. Luôn 200: lỗi hay chưa
    có bản ghi thì trả CSS trống, trang đăng nhập dùng brand.css sinh từ tệp."""
    css = LOGIN_CSS_HEADER
    try:
        found = brand_store.record(settings.org_tenant) if settings.org_tenant else None
    except Denied as error:
        log.warning("Không đọc được thương hiệu cho trang đăng nhập: %s", error.reason)
        found = None
    if found is not None:
        css, warnings = css_for(found["branding"], LOGIN_CSS_HEADER)
        for warning in warnings:
            log.warning("Thương hiệu của org: %s", warning)
    return Response(css, media_type="text/css", headers=NO_CACHE)
