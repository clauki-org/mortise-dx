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
    jwks_url: str
    issuer: str
    flowable_url: str
    flowable_user: str
    flowable_password: str
    # Client Keycloak của dịch vụ được mở quy trình thay cho một tenant (ADR 0017). Để trống thì không có
    # dịch vụ nào.
    service_clients: frozenset[str]
    # Vai trò CSDL workflow_api: đọc bảng phân cấp thẩm quyền và bảng tenant (ADR 0028), thêm dòng niêm phong
    # và hạn của bước chờ (ADR 0053).
    db_host: str
    db_name: str
    db_user: str
    db_password: str
    # Thông báo trong ứng dụng (ADR 0073). Client Keycloak chỉ đọc người dùng và group, để biết ai trong
    # tenant giữ vai trò của bước. Để trống secret thì không báo cho vai trò, chỉ báo cho người được giao và
    # người lập.
    keycloak_url: str
    keycloak_client: str
    keycloak_secret: str
    # Đổi chính sách đăng nhập của đơn vị (ADR 0079): client Keycloak riêng có quyền gán vai trò cho group,
    # tách khỏi client chỉ đọc ở trên để lần quét thông báo không cầm quyền ghi. Để trống secret thì trang
    # "Đăng nhập" báo chưa cấu hình thay vì đoán.
    login_client: str
    login_secret: str
    # Giây giữa hai lần quét việc mới, hồ sơ kết thúc và việc sắp quá hạn; 0 là tắt hẳn thông báo.
    notify_interval: float
    # Việc còn hạn ít hơn chừng này giây thì báo sắp quá hạn.
    notify_due_within: float
    # Lúc khởi động chỉ báo sự việc trong chừng này giây trước đó: lần đầu bật không gửi thông báo cho mọi
    # việc cũ.
    notify_lookback: float


def _seconds(name: str, default: str) -> float:
    value = os.environ.get(name) or default
    try:
        seconds = float(value)
    except ValueError as error:
        raise RuntimeError(f"{name} phải là số giây, đang là '{value}'; xem compose.yaml.") from error
    if seconds < 0:
        raise RuntimeError(f"{name} không được âm; xem compose.yaml.")
    return seconds


settings = Settings(
    jwks_url=_required("KEYCLOAK_JWKS_URL"),
    issuer=_required("KEYCLOAK_ISSUER"),
    flowable_url=_required("FLOWABLE_URL"),
    flowable_user=_required("FLOWABLE_USER"),
    flowable_password=_required("FLOWABLE_PASSWORD"),
    service_clients=frozenset(c for c in os.environ.get("WORKFLOW_SERVICE_CLIENTS", "").split(",") if c),
    db_host=_required("WORKFLOW_DB_HOST"),
    db_name=_required("WORKFLOW_DB_NAME"),
    db_user=_required("WORKFLOW_DB_USER"),
    db_password=_required("WORKFLOW_DB_PASSWORD"),
    keycloak_url=_required("KEYCLOAK_ADMIN_URL"),
    keycloak_client=os.environ.get("WORKFLOW_CLIENT_ID", "mortise-workflow-api"),
    keycloak_secret=os.environ.get("WORKFLOW_CLIENT_SECRET", ""),
    login_client=os.environ.get("LOGIN_POLICY_CLIENT_ID", "mortise-login-policy"),
    login_secret=os.environ.get("LOGIN_POLICY_CLIENT_SECRET", ""),
    notify_interval=_seconds("NOTIFY_INTERVAL_SECONDS", "10"),
    notify_due_within=_seconds("NOTIFY_DUE_WITHIN_SECONDS", "86400"),
    notify_lookback=_seconds("NOTIFY_LOOKBACK_SECONDS", "3600"),
)
