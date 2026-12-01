# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bộ giả lập thiết bị demo (ADR 0012, ADR 0104): đóng vai từng thiết bị trong devices.yaml, đăng nhập
# Mosquitto bằng tài khoản riêng của thiết bị đó (`<tenant>.<thiết bị>`, mật khẩu DEMO_DEVICE_PASSWORD do
# `make seed` cấp) và gửi số đo vào chủ đề của nó theo contracts/device-message.schema.json, như thiết bị
# thật. Không đi tắt qua cầu nối hay Scorpio, nên chạy giả lập là kiểm cả đường MQTT. Số đo theo nhịp ngày đêm
# (rhythm.py), thỉnh thoảng một thiết bị im lặng một lúc (state.py); SIMULATOR_CONTROL=on mở thêm API điều
# khiển cho trang web (control.py).
#   --once                 gửi một lượt rồi thoát, không mất tín hiệu ngẫu nhiên (make smoke)
#   --interval GIÂY        gửi lặp lại (make simulate)
#   --set T/D:SỐ_ĐO=GIÁ_TRỊ  ép một số đo, ví dụ xa-a/archive-01:humidity=78 để thử vượt ngưỡng
#   --devices TỆP[,TỆP]    danh sách thiết bị khác devices.yaml, ví dụ dien-mat-troi.yaml của tenant dmt

import argparse
import json
import os
import sys
import time
import uuid
from datetime import UTC, datetime

import paho.mqtt.client as mqtt
import yaml

import rhythm
from state import DEFAULT_DROPOUT, Device, Simulator


def load(paths: str) -> list[Device]:
    """Đọc một hay nhiều danh sách thiết bị, cách nhau bằng dấu phẩy."""
    devices = []
    for path in paths.split(","):
        with open(path, encoding="utf-8") as file:
            entries = yaml.safe_load(file)
        for e in entries:
            device = Device(
                e["tenant"], e["device"], list(e["measurements"]), float(e.get("dropout", DEFAULT_DROPOUT))
            )
            unknown = set(device.measurements) - rhythm.START.keys()
            if unknown:
                raise SystemExit(
                    f"{path}: {device.topic} có số đo bộ giả lập không biết: {', '.join(sorted(unknown))}"
                )
            devices.append(device)
    return devices


def parse_override(text: str) -> tuple[str, str, float | bool]:
    """`xa-a/archive-01:humidity=78` thành (chủ đề, số đo, giá trị)."""
    try:
        target, assignment = text.split(":", 1)
        name, raw = assignment.split("=", 1)
    except ValueError as error:
        raise SystemExit(f"--set phải có dạng <tenant>/<thiết bị>:<số đo>=<giá trị>, nhận: {text}") from error
    if raw in {"true", "false"}:
        return f"mortise/{target}", name, raw == "true"
    try:
        return f"mortise/{target}", name, float(raw)
    except ValueError as error:
        raise SystemExit(f"--set: giá trị phải là số hay true/false, nhận: {raw}") from error


def apply_overrides(devices: list[Device], texts: list[str], source: str) -> None:
    known = {(d.topic, name): d for d in devices for name in d.measurements}
    for topic, name, value in map(parse_override, texts):
        if (topic, name) not in known:
            raise SystemExit(f"--set trỏ tới số đo không có trong {source}: {topic}:{name}")
        known[(topic, name)].overrides[name] = value


def message(device: Device, observed: str) -> bytes:
    return json.dumps({"observedAt": observed, "measurements": device.values}).encode()


def connect(device: Device, host: str, port: int, password: str) -> mqtt.Client:
    # Mã client riêng cho mỗi tiến trình: bộ giả lập của make smoke và của trang điều khiển có thể chạy cùng
    # lúc với cùng tài khoản thiết bị; trùng mã thì Mosquitto ngắt kết nối của bên kia.
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, client_id=f"sim-{device.username}-{uuid.uuid4().hex[:8]}"
    )
    client.username_pw_set(device.username, password)
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    try:
        client.connect(host, port, keepalive=30)
    except OSError as error:
        raise SystemExit(
            f"Không kết nối được Mosquitto tại {host}:{port} ({error}); kiểm tra `make ps`."
        ) from error
    client.loop_start()
    return client


class SendError(Exception):
    pass


def send(client: mqtt.Client, device: Device, payload: bytes, once: bool = True) -> None:
    # Chạy lâu thì bỏ lượt khi chưa kết nối: paho giữ tin QoS 1 gửi lúc mất kết nối trong bộ nhớ và đẩy cả
    # loạt cũ khi kết nối lại, nên thiết bị chưa có tài khoản sẽ làm bộ nhớ tăng mãi. --once vẫn đợi như
    # trước.
    if not once and not client.is_connected():
        raise SendError(
            f"{device.topic} chưa kết nối được Mosquitto; tài khoản đã được cấp chưa (make seed)?"
        )
    # Chờ broker xác nhận (QoS 1): --once thoát ngay sau đó, không đợi thì tin chưa kịp đi.
    info = client.publish(device.topic, payload, qos=1)
    try:
        info.wait_for_publish(timeout=10)
    except RuntimeError as error:  # publish hỏng ngay (mất kết nối, tài khoản bị từ chối)
        raise SendError(
            f"Không gửi được tin của {device.topic} ({error}); đã chạy `make seed` chưa?"
        ) from error
    if not info.is_published():
        raise SendError(
            f"Mosquitto không xác nhận tin của {device.topic}; tài khoản đã được cấp chưa (make seed)?"
        )


def start_control(simulator: Simulator) -> None:
    """API điều khiển chỉ mở khi SIMULATOR_CONTROL=on; nạp ở đây để chế độ thường không cần mã đó."""
    from control import jwt_verifier, serve

    jwks, issuer = os.environ.get("KEYCLOAK_JWKS_URL"), os.environ.get("KEYCLOAK_ISSUER")
    if not jwks or not issuer:
        raise SystemExit("SIMULATOR_CONTROL=on cần KEYCLOAK_JWKS_URL và KEYCLOAK_ISSUER; xem compose.yaml.")
    port = int(os.environ.get("SIMULATOR_CONTROL_PORT", "8000"))
    serve(simulator, port, jwt_verifier(jwks, issuer))
    print(f"API điều khiển nghe ở cổng {port}", flush=True)


def run(args: argparse.Namespace, simulator: Simulator, clients: dict[str, mqtt.Client]) -> int:
    offset = float(os.environ.get("SIMULATOR_UTC_OFFSET", "7"))
    failing: set[str] = set()
    while True:
        moment = datetime.now(UTC)
        observed = moment.isoformat(timespec="seconds").replace("+00:00", "Z")
        sending = simulator.tick(rhythm.local_time(offset, moment), args.interval, time.monotonic())
        for device in sending:
            try:
                send(clients[device.topic], device, message(device, observed), args.once)
            except SendError as error:
                if args.once:
                    raise SystemExit(str(error)) from error
                # Chạy lâu (trang điều khiển, make simulate): thiết bị chưa có tài khoản chỉ báo một lần, vẫn
                # gửi các thiết bị khác; paho tự kết nối lại khi make seed cấp tài khoản.
                if device.topic not in failing:
                    print(error, file=sys.stderr, flush=True)
                failing.add(device.topic)
                continue
            failing.discard(device.topic)
            simulator.sent(device, observed)
        print(f"đã gửi số đo của {len(sending)}/{len(simulator.devices)} thiết bị", flush=True)
        if args.once:
            return 0
        time.sleep(args.interval)


def main() -> int:
    parser = argparse.ArgumentParser(description="Bộ giả lập thiết bị demo")
    parser.add_argument("--devices", default=os.environ.get("SIMULATOR_DEVICES", "devices.yaml"))
    parser.add_argument("--host", default=os.environ.get("MQTT_HOST", "mosquitto"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("MQTT_PORT", "1883")))
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--interval", type=float, default=5.0)
    parser.add_argument("--set", action="append", default=[], dest="overrides")
    args = parser.parse_args()
    password = os.environ.get("DEMO_DEVICE_PASSWORD")
    if not password:
        raise SystemExit("Thiếu DEMO_DEVICE_PASSWORD; chạy qua `make simulate`, lệnh này đọc .env.")

    devices = load(args.devices)
    apply_overrides(devices, args.overrides, args.devices)
    simulator = Simulator(devices, dropouts=not args.once)
    if os.environ.get("SIMULATOR_CONTROL", "off") == "on" and not args.once:
        start_control(simulator)
    clients = {device.topic: connect(device, args.host, args.port, password) for device in devices}
    try:
        return run(args, simulator, clients)
    finally:
        for client in clients.values():
            client.disconnect()
            client.loop_stop()


if __name__ == "__main__":
    sys.exit(main())
