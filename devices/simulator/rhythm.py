# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Nhịp ngày đêm của số đo giả (ADR 0104): mỗi loại số đo tính giá trị kế tiếp từ giá trị trước và giờ địa
# phương. Hàm thuần, nhận giờ và bộ sinh số ngẫu nhiên từ ngoài, để kiểm thử được mọi giờ trong ngày.
# simulate.py gọi next_value mỗi lượt gửi. Số liệu chỉ để minh họa, không theo thiết bị thật nào.
#
# Giá trị tự nhiên luôn nằm xa ngưỡng của luật mẫu (độ ẩm dưới 75%, công suất ban ngày từ 2,5 kW): bản demo
# rút ngắn thời gian giữ ngưỡng (IOT_HOLD_SECONDS_MAX) thì số đo tự trôi qua ngưỡng sẽ mở hồ sơ trước khi
# người trình diễn bấm nút, và nút bấm sau đó không mở được hồ sơ nào vì hồ sơ của luật đã mở.

import math
import random
from datetime import UTC, datetime, timedelta

# Giờ mặt trời mọc, lặn theo giờ địa phương; giữa hai giờ này đường cong công suất là nửa hình sin, đỉnh lúc
# 12 giờ.
SUNRISE, SUNSET = 6.0, 18.0
# Giờ hành chính: thứ Hai tới thứ Sáu, 7 giờ 30 tới 17 giờ.
OFFICE_START, OFFICE_END = 7.5, 17.0
# Công suất ban ngày không xuống dưới 2,5 kW: luật sản lượng thấp của gói apps/field-ops báo dưới 1 kW, nên
# chỉ nút ép hay --set mới đưa được xuống vùng đó. Ban đêm là 0, luật đó loại 0 bằng `above: 0` (ADR 0104).
POWER_FLOOR, POWER_PEAK = 2.5, 6.0
# Độ ẩm trôi trong khoảng này, dưới ngưỡng 75% của luật kho lưu trữ (apps/facilities-commune).
HUMIDITY_LOW, HUMIDITY_HIGH = 50.0, 70.0


def local_time(offset_hours: float, now: datetime | None = None) -> datetime:
    """Giờ địa phương theo SIMULATOR_UTC_OFFSET của bản cài, không theo múi giờ của container."""
    return (now or datetime.now(UTC)) + timedelta(hours=offset_hours)


def hour_of(moment: datetime) -> float:
    return moment.hour + moment.minute / 60 + moment.second / 3600


def daylight(hour: float) -> float:
    """0 ban đêm, tăng dần sau khi mặt trời mọc, 1 lúc 12 giờ."""
    if not SUNRISE <= hour < SUNSET:
        return 0.0
    return math.sin(math.pi * (hour - SUNRISE) / (SUNSET - SUNRISE))


def power(hour: float, rng: random.Random) -> float:
    if daylight(hour) == 0:
        return 0.0
    curve = POWER_FLOOR + (POWER_PEAK - POWER_FLOOR) * daylight(hour)
    return round(max(POWER_FLOOR, curve + rng.uniform(-0.3, 0.3)), 1)


def temperature(hour: float, rng: random.Random) -> float:
    # Thấp nhất khoảng 3 giờ sáng, cao nhất khoảng 15 giờ, dao động 21 tới 29 °C.
    return round(25 + 4 * math.sin(math.pi * (hour - 9) / 12) + rng.uniform(-0.3, 0.3), 1)


def humidity(previous: float, rng: random.Random) -> float:
    return round(min(HUMIDITY_HIGH, max(HUMIDITY_LOW, previous + rng.uniform(-1.5, 1.5))), 1)


def occupied(moment: datetime, rng: random.Random) -> bool:
    office = moment.weekday() < 5 and OFFICE_START <= hour_of(moment) < OFFICE_END
    return rng.random() < (0.85 if office else 0.05)


# Giá trị đầu của mỗi loại số đo, khi chưa có lần gửi nào.
START: dict[str, float | bool] = {
    "temperature": 25.0,
    "humidity": 60.0,
    "occupied": False,
    "energy": 0.0,
    "power": 0.0,
}


# Tên, đơn vị và giá trị bấm nhanh của mỗi số đo cho trang "Giả lập thiết bị"; trang chỉ hiện những gì API
# trả, nên web không phải biết số đo nào. Giá trị bấm nhanh vượt ngưỡng của luật mẫu (độ ẩm trên 75%, công
# suất dưới 1 kW). Nhãn và đơn vị trùng với platform/web/src/quantities.ts, bảng mà màn hình "Số đo thiết
# bị" dùng.
INFO: dict[str, dict] = {
    "temperature": {"label": "Nhiệt độ", "unit": "°C", "presets": [35]},
    "humidity": {"label": "Độ ẩm", "unit": "%", "presets": [78]},
    "occupied": {"label": "Có người", "unit": "", "presets": [True, False]},
    "energy": {"label": "Điện năng", "unit": "kWh", "presets": []},
    "power": {"label": "Công suất", "unit": "kW", "presets": [0.5]},
}


def next_values(
    state: dict[str, float | bool], moment: datetime, interval: float, rng: random.Random
) -> dict[str, float | bool]:
    """Giá trị kế tiếp của mọi số đo trong state, lúc `moment` (giờ địa phương), sau `interval` giây."""
    hour = hour_of(moment)
    values: dict[str, float | bool] = {}
    for name, previous in state.items():
        if name == "power":
            values[name] = power(hour, rng)
        elif name == "temperature":
            values[name] = temperature(hour, rng)
        elif name == "humidity":
            values[name] = humidity(float(previous), rng)
        elif name == "occupied":
            values[name] = occupied(moment, rng)
        elif name == "energy":
            # Công tơ có công suất cộng đúng điện năng phát trong khoảng gửi; công tơ khác cộng một lượng nhỏ.
            step = values.get("power", state.get("power"))
            added = float(step) * interval / 3600 if step is not None else rng.uniform(0.01, 0.05)
            values[name] = round(float(previous) + added, 3)
    return values
