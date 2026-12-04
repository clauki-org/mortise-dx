# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Cấu hình đọc từ biến môi trường do compose.yaml truyền vào; thiếu biến thì dừng ngay
# lúc khởi động thay vì lỗi giữa chừng.

import os
from dataclasses import dataclass


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Thiếu biến môi trường {name}; xem compose.yaml.")
    return value


@dataclass(frozen=True)
class Settings:
    mqtt_host: str
    mqtt_port: int
    mqtt_user: str
    mqtt_password: str
    scorpio_url: str
    db_host: str
    db_name: str
    db_user: str
    db_password: str
    # Mở hồ sơ khi vượt ngưỡng (watch.py): workflow-api và tài khoản dịch vụ của cầu nối (ADR 0017).
    workflow_url: str
    token_url: str
    client_id: str
    client_secret: str
    # Số lần đo gần nhất lấy về để xét một luật; chuỗi vượt ngưỡng dài hơn thì tính từ lần cũ nhất lấy được.
    rule_history: int
    # Trần thời gian giữ ngưỡng của bản demo (ADR 0104); None là dùng đúng số của luật.
    hold_seconds_max: int | None


def _rule_history() -> int:
    raw = os.environ.get("RULE_HISTORY", "").strip() or "200"
    if not raw.isdigit() or int(raw) < 1:
        raise RuntimeError(f"RULE_HISTORY phải là số nguyên dương, đang là '{raw}'; sửa trong .env.")
    return int(raw)


def _hold_max() -> int | None:
    raw = os.environ.get("IOT_HOLD_SECONDS_MAX", "").strip()
    if not raw:
        return None
    if not raw.isdigit() or int(raw) < 1:
        raise RuntimeError(
            f"IOT_HOLD_SECONDS_MAX phải là số giây dương hay để trống, đang là '{raw}'; sửa trong .env."
        )
    return int(raw)


def load() -> Settings:
    return Settings(
        mqtt_host=_required("MQTT_HOST"),
        mqtt_port=int(_required("MQTT_PORT")),
        mqtt_user=_required("MQTT_USER"),
        mqtt_password=_required("MQTT_PASSWORD"),
        scorpio_url=_required("SCORPIO_URL"),
        db_host=_required("BRIDGE_DB_HOST"),
        db_name=_required("BRIDGE_DB_NAME"),
        db_user=_required("BRIDGE_DB_USER"),
        db_password=_required("BRIDGE_DB_PASSWORD"),
        workflow_url=_required("WORKFLOW_URL"),
        token_url=_required("KEYCLOAK_TOKEN_URL"),
        client_id=_required("BRIDGE_CLIENT_ID"),
        client_secret=_required("BRIDGE_CLIENT_SECRET"),
        rule_history=_rule_history(),
        hold_seconds_max=_hold_max(),
    )
