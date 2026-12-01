# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Cấu hình của dịch vụ nhận dạng chữ, đọc từ biến môi trường (compose.yaml, dịch vụ `ocr`). Thiếu biến bắt
# buộc thì dừng ngay lúc khởi động thay vì lỗi giữa chừng. Chỉ main.py và store.py đọc module này, để kiểm thử
# engine.py, text.py, worker.py không cần biến môi trường.

import os
from dataclasses import dataclass


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Thiếu biến môi trường {name}; xem compose.yaml.")
    return value


@dataclass(frozen=True)
class Settings:
    db_host: str
    db_name: str
    db_user: str
    db_password: str
    s3_url: str
    s3_access_key: str
    s3_secret_key: str
    bucket: str
    lang: str
    poll_seconds: float
    timeout: float
    max_pages: int
    max_chars: int
    dpi: int
    max_attempts: int
    heartbeat: str


def load() -> Settings:
    return Settings(
        db_host=_required("OCR_DB_HOST"),
        db_name=_required("OCR_DB_NAME"),
        db_user=_required("OCR_DB_USER"),
        db_password=_required("OCR_DB_PASSWORD"),
        s3_url=_required("S3_URL"),
        s3_access_key=_required("S3_ACCESS_KEY"),
        s3_secret_key=_required("S3_SECRET_KEY"),
        bucket=_required("FILES_BUCKET"),
        lang=_required("OCR_LANG"),
        poll_seconds=float(_required("OCR_POLL_SECONDS")),
        timeout=float(_required("OCR_TIMEOUT_SECONDS")),
        max_pages=int(_required("OCR_MAX_PAGES")),
        max_chars=int(_required("OCR_MAX_CHARS")),
        dpi=int(_required("OCR_DPI")),
        max_attempts=int(_required("OCR_MAX_ATTEMPTS")),
        heartbeat=_required("OCR_HEARTBEAT_FILE"),
    )
