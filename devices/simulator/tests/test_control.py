# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử API điều khiển (control.py) bằng token ký bằng khóa tạo lúc kiểm: chữ ký và issuer được kiểm thật,
# chỉ tenant_admin điều khiển được, mọi lời gọi giới hạn trong tenant của token, tenant ghi trong đường dẫn
# hay thân yêu cầu không có tác dụng; route của cổng mặc định tắt.

import json
import random
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

import jwt
import pytest
import yaml
from cryptography.hazmat.primitives.asymmetric import rsa

from control import Denied, handle, serve
from simulate import load
from state import SILENT, Simulator

ROOT = Path(__file__).resolve().parents[3]
ISSUER = "http://localhost:9080/auth/realms/mortise"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def verify(token: str) -> dict:
    try:
        return jwt.decode(
            token, KEY.public_key(), algorithms=["RS256"], issuer=ISSUER, options={"verify_aud": False}
        )
    except jwt.PyJWTError as error:
        raise Denied(401, str(error)) from error


def bearer(tenant: str = "xa-a", roles: tuple[str, ...] = ("tenant_admin",), key=KEY, **extra) -> str:
    claims = {"sub": "u", "iss": ISSUER, "tenant": [tenant], "realm_access": {"roles": list(roles)}, **extra}
    return "Bearer " + jwt.encode(claims, key, algorithm="RS256")


@pytest.fixture
def simulator() -> Simulator:
    return Simulator(load(str(ROOT / "devices/simulator/devices.yaml")), random.Random(1), dropouts=False)


def call(simulator, method, path, token, body: object = None):
    raw = json.dumps(body).encode() if body is not None else b""
    return handle(simulator, method, path, token, raw, verify)


def test_admin_lists_only_own_tenant_devices(simulator):
    status, body = call(simulator, "GET", "/v1/simulator/devices", bearer("xa-b"))
    assert status == 200
    assert {d["device"] for d in body["devices"]} == {"archive-01", "meter-01", "room-101"}
    assert body["measurements"]["humidity"]["presets"] == [78]
    assert "power" not in body["measurements"]


def test_override_then_reset(simulator):
    path = "/v1/simulator/devices/archive-01/overrides/humidity"
    status, body = call(simulator, "PUT", path, bearer(), {"value": 78})
    assert status == 200 and body["overrides"] == {"humidity": 78} and body["state"] == "override"
    xa_b = next(d for d in simulator.devices if d.tenant == "xa-b" and d.device == "archive-01")
    assert xa_b.overrides == {}
    status, body = call(simulator, "POST", "/v1/simulator/devices/archive-01/reset", bearer())
    assert status == 200 and body["overrides"] == {} and body["state"] == "normal"


def test_silence_stops_sending_until_reset(simulator):
    assert call(simulator, "POST", "/v1/simulator/devices/meter-01/silence", bearer())[1]["state"] == SILENT
    sent = lambda: {d.device for d in simulator.tick(datetime(2026, 12, 2, 12), 5, 0) if d.tenant == "xa-a"}  # noqa: E731
    assert "meter-01" not in sent()
    call(simulator, "POST", "/v1/simulator/devices/meter-01/reset", bearer())
    assert "meter-01" in sent()


def test_device_of_another_tenant_is_not_found(simulator):
    # server-room-01 chỉ có ở xa-a: quản trị xa-b nhận 404, thiết bị không đổi.
    status, _ = call(simulator, "POST", "/v1/simulator/devices/server-room-01/silence", bearer("xa-b"))
    assert status == 404
    assert all(not d.silenced for d in simulator.devices)


def test_tenant_in_body_or_query_is_ignored(simulator):
    path = "/v1/simulator/devices/archive-01/overrides/humidity?tenant=xa-a"
    status, body = call(simulator, "PUT", path.split("?")[0], bearer("xa-b"), {"value": 80, "tenant": "xa-a"})
    assert status == 200
    xa_a = next(d for d in simulator.devices if d.tenant == "xa-a" and d.device == "archive-01")
    assert xa_a.overrides == {} and body["overrides"] == {"humidity": 80}


@pytest.mark.parametrize(
    ("token", "status"),
    [
        (None, 401),
        ("Bearer abc", 401),
        (bearer(key=OTHER_KEY), 401),
        (bearer(iss="http://evil/realms/mortise"), 401),
        (bearer(roles=("manager",)), 403),
        (bearer(roles=()), 403),
    ],
)
def test_non_admin_or_bad_token_is_refused(simulator, token, status):
    for method, path in [
        ("GET", "/v1/simulator/devices"),
        ("POST", "/v1/simulator/devices/archive-01/silence"),
    ]:
        assert call(simulator, method, path, token)[0] == status
    assert all(not d.silenced for d in simulator.devices)


def test_token_without_single_tenant_is_refused(simulator):
    token = "Bearer " + jwt.encode(
        {"iss": ISSUER, "tenant": ["xa-a", "xa-b"], "realm_access": {"roles": ["tenant_admin"]}}, KEY, "RS256"
    )
    assert call(simulator, "GET", "/v1/simulator/devices", token)[0] == 403


@pytest.mark.parametrize("value", ["78", None, [1], 1e12])
def test_bad_value_is_refused(simulator, value):
    path = "/v1/simulator/devices/archive-01/overrides/humidity"
    assert call(simulator, "PUT", path, bearer(), {"value": value})[0] == 400


def test_value_of_wrong_type_is_refused(simulator):
    humidity = "/v1/simulator/devices/archive-01/overrides/humidity"
    occupied = "/v1/simulator/devices/room-101/overrides/occupied"
    assert call(simulator, "PUT", humidity, bearer(), {"value": True})[0] == 400
    assert call(simulator, "PUT", occupied, bearer(), {"value": 1})[0] == 400
    assert call(simulator, "PUT", occupied, bearer(), {"value": True})[0] == 200


def test_unknown_measurement_or_path_is_refused(simulator):
    assert (
        call(simulator, "PUT", "/v1/simulator/devices/archive-01/overrides/power", bearer(), {"value": 1})[0]
        == 400
    )
    assert call(simulator, "DELETE", "/v1/simulator/devices", bearer())[0] == 404
    assert call(simulator, "POST", "/v1/simulator/devices/../x/reset", bearer())[0] == 404


def test_http_server_answers_with_json(simulator):
    server = serve(simulator, 0, verify)
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with urllib.request.urlopen(f"{base}/healthz", timeout=5) as response:  # noqa: S310
            assert json.load(response) == {"status": "ok"}
        request = urllib.request.Request(f"{base}/v1/simulator/devices", headers={"Authorization": bearer()})  # noqa: S310
        with urllib.request.urlopen(request, timeout=5) as response:  # noqa: S310
            assert {d["device"] for d in json.load(response)["devices"]} >= {"archive-01", "server-room-01"}
        with pytest.raises(urllib.error.HTTPError) as refused:
            urllib.request.urlopen(f"{base}/v1/simulator/devices", timeout=5)  # noqa: S310
        assert refused.value.code == 401
    finally:
        server.shutdown()


def test_gateway_route_is_off_unless_enabled():
    # Cổng chỉ mở /v1/simulator khi scripts/compose.sh đặt SIMULATOR_ROUTE_STATUS=1 (SIMULATOR_CONTROL=on);
    # mặc định route tắt và đường đó rơi xuống route api-unknown, trả 404.
    routes = yaml.safe_load((ROOT / "core/apisix/apisix.yaml").read_text(encoding="utf-8"))["routes"]
    route = next(r for r in routes if r["id"] == "simulator")
    assert route["status"] == "${{SIMULATOR_ROUTE_STATUS:=0}}"
    assert route["plugin_config_id"] == "bearer-token"
    compose = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    assert (
        compose["services"]["apisix"]["environment"]["SIMULATOR_ROUTE_STATUS"]
        == "${SIMULATOR_ROUTE_STATUS:-0}"
    )
