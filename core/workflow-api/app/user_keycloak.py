# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Gọi API quản trị Keycloak cho trang "Người dùng" (ADR 0097) bằng tài khoản dịch vụ mortise-user-admin
# (scripts/seed.sh cấp manage-users, view-users, query-users, query-groups, view-clients, query-clients của
# realm-management). Secret chỉ nằm trong biến môi trường của workflow-api; trình duyệt không bao giờ thấy nó.
# user_routes.py đã kiểm quyền (user_rules.py) trước mọi hàm ghi ở đây. Mật khẩu tạm đi qua set_password nhưng
# không bao giờ vào log hay lời báo lỗi.

import time
from dataclasses import dataclass

import httpx

from .config import settings
from .policy import Denied
from .user_rules import Target, display_name

REALM = "mortise"
WEB_CLIENT = "mortise-web"
OTP_ROLE = "otp_required"
PAGE = 200
DEMO_EMAIL = "@demo.invalid"
# Nhãn scripts/seed.sh đặt cho khóa OTP chung (DEMO_OTP_SECRET) khi gắn cho tài khoản demo; đổi ở đó thì
# đổi ở đây.
DEMO_OTP_LABEL = "demo"
# Vai trò realm có sẵn của Keycloak, không mang nghĩa gì trong Mortise DX; không đưa vào danh bạ.
_BUILTIN = ("default-roles-", "offline_access", "uma_authorization")

_client = httpx.Client(base_url=settings.keycloak_url, timeout=10)
_token: tuple[str, float] | None = None
_web_client_id: str | None = None
_BASE = f"/admin/realms/{REALM}"


@dataclass(frozen=True)
class Account:
    """Một tài khoản như danh bạ core.users lưu."""

    sub: str
    tenant: str
    username: str
    display_name: str
    roles: tuple[str, ...]
    otp_required: bool
    enabled: bool


def configured() -> bool:
    return bool(settings.user_admin_secret)


def target(sub: str) -> Target | None:
    """Tài khoản `sub` cùng các group của nó; None nếu không có."""
    if _call("GET", f"{_BASE}/users/{sub}", missing_ok=True) is None:
        return None
    return Target(sub=sub, groups=groups_of(sub))


def account(sub: str, tenant: str) -> Account:
    """Đọc lại tài khoản sau khi sửa, để danh bạ ghi đúng điều Keycloak đang giữ."""
    user = _call("GET", f"{_BASE}/users/{sub}")
    effective = _call("GET", f"{_BASE}/users/{sub}/role-mappings/realm/composite")
    return Account(
        sub=sub,
        tenant=tenant,
        username=user["username"],
        display_name=display_name(user.get("firstName"), user.get("lastName"), user["username"]),
        roles=tuple(sorted(r["name"] for r in effective if not r["name"].startswith(_BUILTIN))),
        otp_required=OTP_ROLE in {r["name"] for r in _client_roles(sub)},
        enabled=bool(user.get("enabled", True)),
    )


def create(username: str, name: str, email: str | None, tenant: str, enabled: bool = True) -> str:
    """Tạo tài khoản (mặc định đã bật), nằm sẵn trong group của tenant (một lời gọi, nên không có lúc tài
    khoản thiếu tenant); trả `sub`. Cả tên hiển thị vào firstName: tách họ, tên theo thứ tự của Keycloak sẽ
    đảo tên tiếng Việt."""
    body = {
        "username": username,
        "enabled": enabled,
        "firstName": name,
        "email": email,
        "emailVerified": False,
        "groups": [f"/{tenant}"],
    }
    response = _send("POST", f"{_BASE}/users", body, None)
    if response.status_code == 409:
        raise Denied(
            409, f"Tên đăng nhập {username} hay email này đã có (có thể ở đơn vị khác); chọn tên khác."
        )
    _raise_for(response, "POST", "users")
    return response.headers["Location"].rstrip("/").rsplit("/", 1)[-1]


def delete(sub: str) -> None:
    _call("DELETE", f"{_BASE}/users/{sub}")


def set_password(sub: str, password: str) -> None:
    """Đặt mật khẩu tạm: Keycloak tự thêm việc phải làm UPDATE_PASSWORD, nên lần đăng nhập đầu phải đổi."""
    _call(
        "PUT",
        f"{_BASE}/users/{sub}/reset-password",
        {"type": "password", "value": password, "temporary": True},
    )


def direct_roles(sub: str) -> frozenset[str]:
    """Vai trò realm gán thẳng cho tài khoản (không tính vai trò gộp hay của group)."""
    return frozenset(r["name"] for r in _call("GET", f"{_BASE}/users/{sub}/role-mappings/realm"))


def change_roles(sub: str, add: frozenset[str], remove: frozenset[str]) -> None:
    # Lấy id của vai trò từ danh sách gán được và đang gán của chính tài khoản, các đường thuộc quyền quản lý
    # người dùng, để tài khoản dịch vụ không phải có thêm quyền đọc cấu hình realm.
    if add:
        found = _call("GET", f"{_BASE}/users/{sub}/role-mappings/realm/available")
        _call("POST", f"{_BASE}/users/{sub}/role-mappings/realm", [r for r in found if r["name"] in add])
    if remove:
        found = _call("GET", f"{_BASE}/users/{sub}/role-mappings/realm")
        _call("DELETE", f"{_BASE}/users/{sub}/role-mappings/realm", [r for r in found if r["name"] in remove])


def set_otp(sub: str, on: bool) -> None:
    """Gán hay gỡ vai trò client otp_required của mortise-web trên riêng tài khoản này (ADR 0011)."""
    path = f"{_BASE}/users/{sub}/role-mappings/clients/{_web_client()}"
    found = _call("GET", f"{path}/available" if on else path)
    roles = [r for r in found if r["name"] == OTP_ROLE]
    if roles:
        _call("POST" if on else "DELETE", path, roles)


def set_enabled(sub: str, on: bool) -> None:
    # Gửi lại cả bản ghi vừa đọc thay vì chỉ một trường, để PUT không đổi trường nào khác của tài khoản.
    user = _call("GET", f"{_BASE}/users/{sub}")
    _call("PUT", f"{_BASE}/users/{sub}", {**user, "enabled": on})


def logout(sub: str) -> None:
    """Đóng mọi phiên của tài khoản: khóa hay đặt lại mật khẩu mà phiên cũ còn mở thì người đó vẫn làm việc
    tiếp."""
    _call("POST", f"{_BASE}/users/{sub}/logout")


def demo_subs() -> set[str]:
    """sub của tài khoản demo do `make seed` tạo: seed đặt email <tên>@demo.invalid, trang "Người dùng" không
    nhận tên miền .invalid (user_rules.check_new_user). `email` không kèm exact là tìm theo một phần email."""
    users = _call(
        "GET", f"{_BASE}/users", params={"email": DEMO_EMAIL, "briefRepresentation": "true", "max": "1000"}
    )
    return {u["id"] for u in users if (u.get("email") or "").endswith(DEMO_EMAIL)}


def shares_demo_otp(username: str) -> bool:
    """`username` là tài khoản demo đang bật và còn khóa OTP chung mà `make seed` gắn (nhãn DEMO_OTP_LABEL).
    API quản trị không trả khóa, nên nhãn là dấu duy nhất đọc được: tài khoản demo đã cài lại OTP bằng ứng
    dụng của mình mang nhãn người đó đặt. Tìm theo `exact`, vì không kèm exact thì Keycloak tìm theo một phần
    tên."""
    users = _call(
        "GET", f"{_BASE}/users", params={"username": username, "exact": "true", "briefRepresentation": "true"}
    )
    user = next((u for u in users if u.get("username") == username), None)
    if not user or not user.get("enabled") or not (user.get("email") or "").endswith(DEMO_EMAIL):
        return False
    credentials = _call("GET", f"{_BASE}/users/{user['id']}/credentials")
    return any(c.get("type") == "otp" and c.get("userLabel") == DEMO_OTP_LABEL for c in credentials)


def tenant_groups() -> list[tuple[str, str]]:
    """(id, tên) của mọi group cấp cao nhất: mỗi tenant là một group cùng tên."""
    groups = _call("GET", f"{_BASE}/groups", params={"briefRepresentation": "true", "max": "10000"})
    return [(g["id"], g["name"]) for g in groups]


def member_ids(group: str) -> list[str]:
    users: list[str] = []
    while True:
        query = {"first": str(len(users)), "max": str(PAGE), "briefRepresentation": "true"}
        page = _call("GET", f"{_BASE}/groups/{group}/members", params=query)
        users += [u["id"] for u in page]
        if len(page) < PAGE:
            return users


def groups_of(sub: str) -> frozenset[str]:
    # path của group cấp cao nhất là "/<tên>"; group con (không phải tenant) giữ nguyên đường đầy đủ, nên
    # không bao giờ trùng tên tenant.
    return frozenset(g["path"].removeprefix("/") for g in _call("GET", f"{_BASE}/users/{sub}/groups"))


def _client_roles(sub: str) -> list[dict]:
    return _call("GET", f"{_BASE}/users/{sub}/role-mappings/clients/{_web_client()}")


def _web_client() -> str:
    global _web_client_id
    if _web_client_id is None:
        found = _call("GET", f"{_BASE}/clients", params={"clientId": WEB_CLIENT})
        if not found:
            raise Denied(503, f"Realm chưa có client {WEB_CLIENT}; báo người vận hành chạy `make seed`.")
        _web_client_id = found[0]["id"]
    return _web_client_id


def _call(
    method: str, path: str, body: object = None, params: dict[str, str] | None = None, missing_ok=False
):
    response = _send(method, path, body, params)
    if missing_ok and response.status_code == 404:
        return None
    _raise_for(response, method, path)
    return response.json() if response.content else None


def _raise_for(response: httpx.Response, method: str, path: str) -> None:
    if response.status_code == 403:
        raise Denied(
            502,
            f"Keycloak từ chối {settings.user_admin_client} ({method} {path.rsplit('/', 1)[-1]}); báo "
            f"người vận hành chạy `make seed` để cấp quyền cho tài khoản dịch vụ này.",
        )
    if not response.is_success:
        raise Denied(502, f"Keycloak trả lỗi {response.status_code} khi quản lý tài khoản; thử lại sau.")


def _send(method: str, path: str, body: object, params: dict[str, str] | None) -> httpx.Response:
    if not configured():
        raise Denied(
            503,
            "Chưa cấu hình quản lý tài khoản trên giao diện; báo người vận hành chạy `make env` rồi "
            "`make up` và `make seed`.",
        )
    response = _request(method, path, body, params)
    # Token hết hạn giữa chừng: xin token mới một lần.
    if response.status_code == 401:
        _forget_token()
        response = _request(method, path, body, params)
    return response


def _request(method: str, path: str, body: object, params: dict[str, str] | None) -> httpx.Response:
    try:
        headers = {"Authorization": f"Bearer {_access_token()}"}
        return _client.request(method, path, json=body, params=params, headers=headers)
    except httpx.HTTPError as error:
        # Không đưa thân yêu cầu vào lời báo: thân của set_password chứa mật khẩu tạm.
        raise Denied(
            503,
            f"Không kết nối được Keycloak ({type(error).__name__}); báo người vận hành kiểm tra `make ps`.",
        ) from error


def _access_token() -> str:
    global _token
    if _token and _token[1] > time.monotonic():
        return _token[0]
    response = _client.post(
        f"/realms/{REALM}/protocol/openid-connect/token",
        data={
            "grant_type": "client_credentials",
            "client_id": settings.user_admin_client,
            "client_secret": settings.user_admin_secret,
        },
    )
    if not response.is_success:
        raise Denied(
            502,
            f"Keycloak không cấp token cho {settings.user_admin_client} ({response.status_code}); báo "
            f"người vận hành chạy `make env` và `make seed` để secret trong .env khớp client.",
        )
    body = response.json()
    # Trừ 30 giây để không gửi token sắp hết hạn.
    _token = (body["access_token"], time.monotonic() + max(body.get("expires_in", 60) - 30, 1))
    return _token[0]


def _forget_token() -> None:
    global _token
    _token = None
