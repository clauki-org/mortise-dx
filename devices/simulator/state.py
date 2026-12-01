# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Trạng thái của bộ giả lập trong bộ nhớ (ADR 0104): số đo hiện tại, giá trị bị ép và tình trạng im lặng của
# từng thiết bị. Vòng gửi (simulate.py) và API điều khiển (control.py) chạy ở hai luồng nên mọi thao tác đi
# qua một khóa. Khởi động lại container thì trạng thái về bình thường: đây là công cụ demo, không cần nhớ.

import random
import threading
from dataclasses import dataclass, field

import rhythm

# Mất tín hiệu ngẫu nhiên: mỗi lượt gửi, thiết bị bình thường có xác suất `dropout` (devices.yaml, mặc định
# dưới đây) im lặng trong một khoảng ngẫu nhiên. Với lượt gửi 5 giây, 0,005 là khoảng một lần mỗi 15 phút.
DEFAULT_DROPOUT = 0.005
SILENCE_SECONDS = (30.0, 120.0)

NORMAL, OVERRIDE, SILENT, DROPOUT = "normal", "override", "silent", "dropout"


@dataclass
class Device:
    tenant: str
    device: str
    measurements: list[str]
    dropout: float = DEFAULT_DROPOUT
    values: dict[str, float | bool] = field(default_factory=dict)
    overrides: dict[str, float | bool] = field(default_factory=dict)
    # Bấm "Mất tín hiệu" thì im tới khi bấm "Bình thường"; mất tín hiệu ngẫu nhiên thì im tới mốc thời gian
    # này.
    silenced: bool = False
    quiet_until: float = 0.0
    last_sent: str | None = None

    @property
    def username(self) -> str:
        return f"{self.tenant}.{self.device}"

    @property
    def topic(self) -> str:
        return f"mortise/{self.tenant}/{self.device}"

    def state(self, now: float) -> str:
        if self.silenced:
            return SILENT
        if self.quiet_until > now:
            return DROPOUT
        return OVERRIDE if self.overrides else NORMAL


class Simulator:
    def __init__(self, devices: list[Device], rng: random.Random | None = None, dropouts: bool = True):
        self._devices = devices
        self._rng = rng or random.Random()
        # --once tắt mất tín hiệu ngẫu nhiên: make smoke cần mọi thiết bị gửi đúng một lần.
        self._dropouts = dropouts
        self._lock = threading.Lock()
        for device in devices:
            device.values = {name: rhythm.START[name] for name in device.measurements}

    @property
    def devices(self) -> list[Device]:
        return self._devices

    def tick(self, local, interval: float, now: float) -> list[Device]:
        """Tính số đo kế tiếp; trả các thiết bị phải gửi ở lượt này (thiết bị im lặng không gửi)."""
        with self._lock:
            sending = []
            for device in self._devices:
                if self._quiet(device, now):
                    continue
                device.values = rhythm.next_values(device.values, local, interval, self._rng)
                # Giá trị ép được gửi lại mỗi lượt: luật có thời gian giữ cần thấy giá trị kéo dài, không phải
                # một lần.
                device.values.update(device.overrides)
                sending.append(device)
            return sending

    def _quiet(self, device: Device, now: float) -> bool:
        if device.state(now) in (SILENT, DROPOUT):
            return True
        # Thiết bị đang bị ép không tự mất tín hiệu: người trình diễn đang chờ luật thấy giá trị đó.
        if self._dropouts and not device.overrides and self._rng.random() < device.dropout:
            device.quiet_until = now + self._rng.uniform(*SILENCE_SECONDS)
            return True
        return False

    def sent(self, device: Device, observed: str) -> None:
        with self._lock:
            device.last_sent = observed

    def snapshot(self, tenant: str, now: float) -> dict:
        with self._lock:
            devices = [self._view(device, now) for device in self._devices if device.tenant == tenant]
        names = {name for device in devices for name in device["measurements"]}
        return {"devices": devices, "measurements": {name: rhythm.INFO[name] for name in sorted(names)}}

    def override(
        self, tenant: str, name: str, measurement: str, value: float | bool, now: float
    ) -> dict | None:
        with self._lock:
            device = self._find(tenant, name)
            if device is None:
                return None
            if measurement not in device.measurements:
                raise ValueError(f"Thiết bị {name} không có số đo {measurement}.")
            # Số đo đúng sai chỉ nhận true/false, số đo số chỉ nhận số: tin sai kiểu vẫn qua cầu nối nhưng
            # luật bỏ qua.
            boolean = isinstance(rhythm.START[measurement], bool)
            if isinstance(value, bool) != boolean:
                raise ValueError(f"{measurement} của {name} cần {'true hay false' if boolean else 'một số'}.")
            device.overrides[measurement] = value
            device.values[measurement] = value
            device.silenced, device.quiet_until = False, 0.0
            return self._view(device, now)

    def silence(self, tenant: str, name: str, now: float) -> dict | None:
        with self._lock:
            device = self._find(tenant, name)
            if device is None:
                return None
            device.silenced = True
            return self._view(device, now)

    def reset(self, tenant: str, name: str, now: float) -> dict | None:
        with self._lock:
            device = self._find(tenant, name)
            if device is None:
                return None
            device.overrides.clear()
            device.silenced, device.quiet_until = False, 0.0
            return self._view(device, now)

    def _find(self, tenant: str, name: str) -> Device | None:
        # Thiết bị của tenant khác coi như không có: trả 404 thay vì 403 để không lộ tên thiết bị của đơn vị
        # khác.
        return next((d for d in self._devices if d.tenant == tenant and d.device == name), None)

    @staticmethod
    def _view(device: Device, now: float) -> dict:
        return {
            "device": device.device,
            "measurements": dict(device.values),
            "overrides": dict(device.overrides),
            "state": device.state(now),
            "lastSentAt": device.last_sent,
        }
