# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Cấu hình đọc từ biến môi trường do compose.yaml truyền vào; thiếu biến bắt buộc thì dừng ngay. Tuổi dữ liệu
# và giờ chạy theo lịch (ADR 0087), múi giờ của bảng tổng hợp (ADR 0095) có mặc định trong compose.yaml, đổi
# trong .env.

import os
import re
from dataclasses import dataclass


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"Thiếu biến môi trường {name}; xem compose.yaml.")
    return value


def _days(name: str) -> int:
    value = _required(name)
    if not value.isdigit():
        raise SystemExit(f"{name} phải là số ngày (số nguyên không âm), nhận: {value}; sửa trong .env.")
    return int(value)


def _offset(name: str) -> int:
    value = _required(name)
    if not re.fullmatch(r"-?[0-9]{1,2}", value) or not -12 <= int(value) <= 14:
        raise SystemExit(
            f"{name} phải là số giờ lệch so với UTC, từ -12 tới 14, nhận: {value}; sửa trong .env."
        )
    return int(value)


@dataclass(frozen=True)
class Settings:
    db_host: str
    db_name: str
    db_user: str
    db_password: str
    s3_endpoint: str
    s3_access_key: str
    s3_secret_key: str
    bucket: str
    scorpio_url: str
    audit_days: int
    readings_days: int
    schedule_at: str
    lake_utc_offset: int


def load() -> Settings:
    return Settings(
        db_host=_required("COLD_DB_HOST"),
        db_name=_required("COLD_DB_NAME"),
        db_user=_required("COLD_DB_USER"),
        db_password=_required("COLD_DB_PASSWORD"),
        s3_endpoint=_required("COLD_S3_ENDPOINT"),
        s3_access_key=_required("S3_ACCESS_KEY"),
        s3_secret_key=_required("S3_SECRET_KEY"),
        bucket=_required("COLD_BUCKET"),
        scorpio_url=_required("COLD_SCORPIO_URL"),
        audit_days=_days("COLD_AUDIT_DAYS"),
        readings_days=_days("COLD_READINGS_DAYS"),
        schedule_at=_required("COLD_SCHEDULE_AT"),
        lake_utc_offset=_offset("COLD_LAKE_UTC_OFFSET"),
    )
