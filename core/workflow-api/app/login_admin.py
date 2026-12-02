# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Gọi API quản trị Keycloak cho trang "Đăng nhập" (ADR 0079) bằng tài khoản dịch vụ mortise-login-policy
# (scripts/seed.sh cấp manage-users, view-users, query-groups, view-clients và query-clients của
# realm-management). Secret chỉ nằm trong biến môi
# trường của workflow-api; trình duyệt không bao giờ thấy nó. Chỉ ghi một loại thay đổi: gán hay gỡ một vai
# trò client của mortise-web trên group của tenant, như scripts/tenant-login.sh; không có hàm nào ghi lên
# người dùng.

import time

import httpx

from .config import settings
from .policy import Denied

REALM = "mortise"
WEB_CLIENT = "mortise-web"

_client = httpx.Client(base_url=settings.keycloak_url, timeout=10)
_token: tuple[str, float] | None = None
_web_client_id: str | None = None


def configured() -> bool:
    return bool(settings.login_secret)


def group_id(tenant: str) -> str | None:
    """id của group cấp cao nhất tên `tenant`. `search` của Keycloak khớp một phần tên, nên lọc lại đúng
    tên."""
    groups = _call("GET", f"/admin/realms/{REALM}/groups", params={"search": tenant, "exact": "true"})
    return next((g["id"] for g in groups if g.get("name") == tenant), None)


def group_roles(group: str) -> frozenset[str]:
    """Vai trò client của mortise-web gán thẳng cho group (không tính vai trò gộp)."""
    roles = _call("GET", f"/admin/realms/{REALM}/groups/{group}/role-mappings/clients/{_web_client()}")
    return frozenset(role["name"] for role in roles)


def set_group_role(group: str, role: str, on: bool) -> None:
    """Gán (`on`) hay gỡ vai trò client `role` của mortise-web trên group."""
    client = _web_client()
    found = _call("GET", f"/admin/realms/{REALM}/clients/{client}/roles/{role}")
    body = [{"id": found["id"], "name": found["name"]}]
    _call(
        "POST" if on else "DELETE",
        f"/admin/realms/{REALM}/groups/{group}/role-mappings/clients/{client}",
        body,
    )


def credential_types(user: str) -> frozenset[str]:
    """Loại thông tin đăng nhập người dùng đã có: password, otp, webauthn-passwordless."""
    return frozenset(c["type"] for c in _call("GET", f"/admin/realms/{REALM}/users/{user}/credentials"))


def _web_client() -> str:
    global _web_client_id
    if _web_client_id is None:
        found = _call("GET", f"/admin/realms/{REALM}/clients", params={"clientId": WEB_CLIENT})
        if not found:
            raise Denied(503, f"Realm chưa có client {WEB_CLIENT}; báo người vận hành chạy `make seed`.")
        _web_client_id = found[0]["id"]
    return _web_client_id


def _call(method: str, path: str, body: object = None, params: dict[str, str] | None = None):
    if not configured():
        raise Denied(
            503,
            "Chưa cấu hình đổi cách đăng nhập trên giao diện; báo người vận hành chạy `make env` rồi `make "
            "seed`.",
        )
    response = _send(method, path, body, params)
    # Token hết hạn giữa chừng: xin token mới một lần.
    if response.status_code == 401:
        _forget_token()
        response = _send(method, path, body, params)
    if response.status_code == 403:
        raise Denied(
            502,
            f"Keycloak từ chối {settings.login_client} ({method} {path.rsplit('/', 1)[-1]}); báo người vận "
            f"hành chạy `make seed` để cấp quyền cho tài khoản dịch vụ này.",
        )
    if not response.is_success:
        raise Denied(502, f"Keycloak trả lỗi {response.status_code} khi đổi cách đăng nhập; thử lại sau.")
    return response.json() if response.content else None


def _send(method: str, path: str, body: object, params: dict[str, str] | None) -> httpx.Response:
    try:
        headers = {"Authorization": f"Bearer {_access_token()}"}
        return _client.request(method, path, json=body, params=params, headers=headers)
    except httpx.HTTPError as error:
        raise Denied(
            503, f"Không kết nối được Keycloak ({error}); báo người vận hành kiểm tra `make ps`."
        ) from error


def _access_token() -> str:
    global _token
    if _token and _token[1] > time.monotonic():
        return _token[0]
    response = _client.post(
        f"/realms/{REALM}/protocol/openid-connect/token",
        data={
            "grant_type": "client_credentials",
            "client_id": settings.login_client,
            "client_secret": settings.login_secret,
        },
    )
    if not response.is_success:
        raise Denied(
            502,
            f"Keycloak không cấp token cho {settings.login_client} ({response.status_code}); báo người vận "
            f"hành chạy `make env` và `make seed` để secret trong .env khớp client.",
        )
    body = response.json()
    # Trừ 30 giây để không gửi token sắp hết hạn.
    _token = (body["access_token"], time.monotonic() + max(body.get("expires_in", 60) - 30, 1))
    return _token[0]


def _forget_token() -> None:
    global _token
    _token = None
