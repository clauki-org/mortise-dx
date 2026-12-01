# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Cấu hình của lake-api đọc từ biến môi trường (compose.yaml), riêng với công cụ kho lạnh (config.py): dịch vụ
# này dùng vai trò CSDL lake_api chỉ đọc, không bao giờ nhận mật khẩu postgres. Thiếu biến thì dừng lúc khởi
# động.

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
    db_host: str
    db_name: str
    db_user: str
    db_password: str
    s3_endpoint: str
    s3_access_key: str
    s3_secret_key: str
    bucket: str


settings = Settings(
    jwks_url=_required("KEYCLOAK_JWKS_URL"),
    issuer=_required("KEYCLOAK_ISSUER"),
    db_host=_required("LAKE_DB_HOST"),
    db_name=_required("LAKE_DB_NAME"),
    db_user=_required("LAKE_DB_USER"),
    db_password=_required("LAKE_DB_PASSWORD"),
    s3_endpoint=_required("COLD_S3_ENDPOINT"),
    s3_access_key=_required("S3_ACCESS_KEY"),
    s3_secret_key=_required("S3_SECRET_KEY"),
    bucket=_required("COLD_BUCKET"),
)
