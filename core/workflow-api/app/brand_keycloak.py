# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đặt tên org trên trang đăng nhập Keycloak (displayName của realm) cho trang "Thương hiệu" (ADR 0108), bằng
# tài khoản dịch vụ mortise-brand-admin: scripts/seed.sh cấp manage-realm, quyền hẹp nhất Keycloak có để sửa
# realm. Chỉ có một hàm ghi và nó chỉ gửi hai trường tên; Keycloak giữ nguyên trường không gửi. Secret chỉ nằm
# trong biến môi trường của workflow-api.

import html
import time

import httpx

from .config import settings
from .policy import Denied

REALM = "mortise"

_client = httpx.Client(base_url=settings.keycloak_url, timeout=10)
_token: tuple[str, float] | None = None


def configured() -> bool:
    return bool(settings.brand_secret)


def set_display_name(name: str) -> None:
    """Tên hiển thị của realm; displayNameHtml ghi chữ đã thoát HTML vì Keycloak ưu tiên trường đó, như make
    seed."""
    body = {"displayName": name, "displayNameHtml": html.escape(name)}
    response = _send(body)
    # Token hết hạn giữa chừng: xin token mới một lần.
    if response.status_code == 401:
        global _token
        _token = None
        response = _send(body)
    if not response.is_success:
        raise Denied(502, f"Keycloak trả lỗi {response.status_code} khi đổi tên trên trang đăng nhập.")


def _send(body: dict) -> httpx.Response:
    try:
        headers = {"Authorization": f"Bearer {_access_token()}"}
        return _client.put(f"/admin/realms/{REALM}", json=body, headers=headers)
    except httpx.HTTPError as error:
        raise Denied(503, f"Không kết nối được Keycloak ({error}).") from error


def _access_token() -> str:
    global _token
    if _token and _token[1] > time.monotonic():
        return _token[0]
    response = _client.post(
        f"/realms/{REALM}/protocol/openid-connect/token",
        data={
            "grant_type": "client_credentials",
            "client_id": settings.brand_client,
            "client_secret": settings.brand_secret,
        },
    )
    if not response.is_success:
        raise Denied(502, f"Keycloak không cấp token cho {settings.brand_client} ({response.status_code}).")
    payload = response.json()
    # Trả token sớm 30 giây trước khi hết hạn, để lời gọi không mang token vừa hết hạn tới Keycloak.
    _token = (payload["access_token"], time.monotonic() + payload.get("expires_in", 60) - 30)
    return _token[0]
