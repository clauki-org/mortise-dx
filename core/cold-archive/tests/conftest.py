# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử không gọi PostgreSQL hay SeaweedFS; app.main chỉ đọc biến môi trường khi chạy lệnh, không lúc
# import. app.api_config (lake-api) đọc lúc import, nên đặt giá trị giả trước khi pytest import app.api.

import os

for name in (
    "KEYCLOAK_JWKS_URL",
    "KEYCLOAK_ISSUER",
    "LAKE_DB_HOST",
    "LAKE_DB_NAME",
    "LAKE_DB_USER",
    "LAKE_DB_PASSWORD",
    "COLD_S3_ENDPOINT",
    "S3_ACCESS_KEY",
    "S3_SECRET_KEY",
    "COLD_BUCKET",
):
    os.environ.setdefault(name, "http://unused.invalid")
