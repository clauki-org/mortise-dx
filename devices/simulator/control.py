# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# API điều khiển bộ giả lập cho trang "Giả lập thiết bị" (ADR 0104). Chỉ chạy khi SIMULATOR_CONTROL=on, sau
# cổng APISIX ở /v1/simulator. Cổng đã kiểm token, dịch vụ kiểm lại chữ ký và lấy tenant, vai trò từ token như
# các dịch vụ khác của lõi; tenant không bao giờ lấy từ đường dẫn hay thân yêu cầu, nên quản trị xã này không
# thấy, không điều khiển được thiết bị của xã khác.
#   GET  /v1/simulator/devices                                   thiết bị của đơn vị, số đo và tình trạng
#   PUT  /v1/simulator/devices/<thiết bị>/overrides/<số đo>      {"value": số hay true/false}: ép giá trị
#   POST /v1/simulator/devices/<thiết bị>/silence                 ngừng gửi
#   POST /v1/simulator/devices/<thiết bị>/reset                   bỏ giá trị ép, gửi lại bình thường
#   GET  /healthz                                                kiểm sức khỏe của compose

import json
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from state import Simulator

ADMIN_ROLE = "tenant_admin"
PREFIX = "/v1/simulator/devices"
_SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
_ACTION = re.compile(rf"^{PREFIX}/({_SLUG})/(silence|reset)$")
_OVERRIDE = re.compile(rf"^{PREFIX}/({_SLUG})/overrides/([a-z][A-Za-z0-9]{{0,63}})$")
MAX_BODY = 1024


@dataclass(frozen=True)
class Caller:
    tenant: str
    roles: frozenset[str]


class Denied(Exception):
    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status = status
        self.reason = reason


def jwt_verifier(jwks_url: str, issuer: str) -> Callable[[str], dict]:
    """Kiểm chữ ký bằng JWKS của Keycloak. Nạp PyJWT ở đây để --once của make smoke không cần nó."""
    import jwt

    keys = jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=300)

    def verify(token: str) -> dict:
        try:
            key = keys.get_signing_key_from_jwt(token)
            # Client công khai của Keycloak đặt aud là "account", nên không kiểm aud; issuer thì bắt buộc.
            return jwt.decode(
                token, key.key, algorithms=["RS256"], issuer=issuer, options={"verify_aud": False}
            )
        except jwt.PyJWTError as error:
            raise Denied(401, f"Access token không hợp lệ: {error}.") from error

    return verify


def caller_of(authorization: str | None, verify: Callable[[str], dict]) -> Caller:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise Denied(401, "Thiếu access token.")
    claims = verify(authorization.split(" ", 1)[1])
    tenants = claims.get("tenant") or []
    if len(tenants) != 1 or not re.fullmatch(_SLUG, str(tenants[0])):
        raise Denied(403, "Tài khoản phải thuộc đúng một tenant.")
    roles = frozenset(claims.get("realm_access", {}).get("roles", []))
    if ADMIN_ROLE not in roles:
        raise Denied(403, "Chỉ quản trị đơn vị (tenant_admin) điều khiển được bộ giả lập.")
    return Caller(tenant=tenants[0], roles=roles)


def _value_of(body: bytes) -> float | bool:
    try:
        value = json.loads(body or b"{}").get("value")
    except (ValueError, AttributeError) as error:
        raise Denied(400, 'Thân yêu cầu phải là JSON dạng {"value": 78}.') from error
    if isinstance(value, bool) or (isinstance(value, int | float) and abs(value) < 1e9):
        return value
    raise Denied(400, "value phải là số hay true/false.")


def handle(
    simulator: Simulator, method: str, path: str, authorization: str | None, body: bytes, verify: Callable
) -> tuple[int, object]:
    """Xử lý một yêu cầu; trả (mã HTTP, thân JSON). Hàm thuần trên simulator để kiểm thử không cần mạng."""
    try:
        caller = caller_of(authorization, verify)
        now = time.monotonic()
        if path == PREFIX and method == "GET":
            return 200, simulator.snapshot(caller.tenant, now)
        if (match := _OVERRIDE.match(path)) and method == "PUT":
            device, measurement = match.groups()
            try:
                found = simulator.override(caller.tenant, device, measurement, _value_of(body), now)
            except ValueError as error:
                raise Denied(400, str(error)) from error
        elif (match := _ACTION.match(path)) and method == "POST":
            device, action = match.groups()
            change = simulator.silence if action == "silence" else simulator.reset
            found = change(caller.tenant, device, now)
        else:
            raise Denied(404, "Không có API ở đường này.")
        if found is None:
            raise Denied(404, f"Đơn vị không có thiết bị giả lập {device}.")
        return 200, found
    except Denied as error:
        return error.status, {"error": error.reason}


def serve(simulator: Simulator, port: int, verify: Callable[[str], dict]) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _reply(self, status: int, body: object) -> None:
            data = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _route(self) -> None:
            if self.path == "/healthz":
                self._reply(200, {"status": "ok"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self._reply(413, {"error": "Thân yêu cầu quá lớn."})
                return
            body = self.rfile.read(length) if length else b""
            path = self.path.split("?", 1)[0]
            self._reply(
                *handle(simulator, self.command, path, self.headers.get("Authorization"), body, verify)
            )

        do_GET = do_PUT = do_POST = _route

        def log_message(self, *_args) -> None:
            # Không ghi từng yêu cầu: dòng log mặc định có cả đường dẫn, không có gì người vận hành cần.
            return

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)  # noqa: S104 - chỉ nghe trong mạng của compose
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
