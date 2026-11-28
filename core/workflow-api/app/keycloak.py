# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Ai trong một tenant đang giữ vai trò nào, hỏi API quản trị của Keycloak bằng tài khoản dịch vụ chỉ đọc
# mortise-workflow-api (scripts/seed.sh cấp view-users, query-groups). notify.py dùng để biết người nhận thông
# báo của một bước giao cho vai trò (ADR 0073): tenant là group cùng tên, vai trò là vai trò realm hiệu lực
# (gộp vai trò của group và vai trò gộp), đúng như claim `tenant` và `realm_access.roles` mà bảng việc dùng để
# lọc task. Không có secret thì members() trả None: người gọi bỏ qua việc báo theo vai trò thay vì đoán.

import logging
import time

import httpx

from .config import settings
from .policy import Denied

log = logging.getLogger("workflow-api.keycloak")

REALM = "mortise"
PAGE = 200
# Nhớ danh sách người của một tenant chừng này giây: một lần quét có thể có nhiều việc cùng tenant. Ngắn để
# người mới được gán vai trò nhận thông báo sau ít phút, người bị thu vai trò thôi nhận.
TTL = 60.0

_client = httpx.Client(base_url=settings.keycloak_url, timeout=10)
_token: tuple[str, float] | None = None
_members: dict[str, tuple[dict[str, frozenset[str]], float]] = {}


def configured() -> bool:
    return bool(settings.keycloak_secret)


def members(tenant: str) -> dict[str, frozenset[str]] | None:
    """sub -> vai trò realm hiệu lực của người dùng đang bật trong group `tenant`; None nếu chưa cấu hình."""
    if not configured():
        return None
    cached = _members.get(tenant)
    if cached and cached[1] > time.monotonic():
        return cached[0]
    found = _read_members(tenant)
    _members[tenant] = (found, time.monotonic() + TTL)
    return found


def holders(tenant: str, role: str) -> frozenset[str] | None:
    """sub của người trong `tenant` giữ `role`; None nếu chưa cấu hình."""
    found = members(tenant)
    if found is None:
        return None
    return frozenset(sub for sub, roles in found.items() if role in roles)


def _read_members(tenant: str) -> dict[str, frozenset[str]]:
    groups = _get(
        f"/admin/realms/{REALM}/groups", {"search": tenant, "exact": "true", "briefRepresentation": "true"}
    )
    group = next((g for g in groups if g.get("name") == tenant), None)
    if group is None:
        return {}
    users: list[dict] = []
    while True:
        query = {"first": len(users), "max": PAGE, "briefRepresentation": "true"}
        page = _get(f"/admin/realms/{REALM}/groups/{group['id']}/members", query)
        users += page
        if len(page) < PAGE:
            break
    # Mỗi người một lần gọi: API trả vai trò hiệu lực theo từng người, không theo group.
    return {
        user["id"]: frozenset(
            role["name"]
            for role in _get(f"/admin/realms/{REALM}/users/{user['id']}/role-mappings/realm/composite")
        )
        for user in users
        if user.get("enabled", True)
    }


def _get(path: str, params: dict[str, str] | None = None) -> list[dict]:
    response = _request(path, params)
    # Token hết hạn giữa chừng: xin token mới một lần.
    if response.status_code == 401:
        _forget_token()
        response = _request(path, params)
    if not response.is_success:
        raise Denied(
            502,
            f"Keycloak từ chối đọc người dùng ({response.status_code}); chạy `make seed` để cấp quyền cho "
            f"{settings.keycloak_client}.",
        )
    return response.json()


def _request(path: str, params: dict[str, str] | None) -> httpx.Response:
    try:
        return _client.get(path, params=params, headers={"Authorization": f"Bearer {_access_token()}"})
    except httpx.HTTPError as error:
        raise Denied(503, f"Không kết nối được Keycloak ({error}); kiểm tra `make ps`.") from error


def _access_token() -> str:
    global _token
    if _token and _token[1] > time.monotonic():
        return _token[0]
    try:
        response = _client.post(
            f"/realms/{REALM}/protocol/openid-connect/token",
            data={
                "grant_type": "client_credentials",
                "client_id": settings.keycloak_client,
                "client_secret": settings.keycloak_secret,
            },
        )
    except httpx.HTTPError as error:
        raise Denied(503, f"Không kết nối được Keycloak ({error}); kiểm tra `make ps`.") from error
    if not response.is_success:
        raise Denied(
            502,
            f"Keycloak không cấp token cho {settings.keycloak_client} ({response.status_code}); chạy "
            "`make env` và `make seed` để secret trong .env khớp client.",
        )
    body = response.json()
    # Trừ 30 giây để không gửi token sắp hết hạn.
    _token = (body["access_token"], time.monotonic() + max(body.get("expires_in", 60) - 30, 1))
    return _token[0]


def _forget_token() -> None:
    global _token
    _token = None
