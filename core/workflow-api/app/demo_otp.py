# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Mã OTP hiện tại của tài khoản demo (TOTP, RFC 6238: SHA1, 6 số, 30 giây), tính từ khóa chung
# DEMO_OTP_SECRET mà `make seed` gắn cho mọi tài khoản demo phải nhập OTP, giống scripts/otp.py.
# demo_routes.py trả mã để trang nhập OTP của tài khoản demo còn khóa chung điền sẵn (ADR 0113): ở bản cài
# chỉ chạy trên máy này, hay khi kèm đúng mã PIN của bản demo; bản cài khác và tài khoản khác vẫn nhập mã từ
# ứng dụng OTP.

import hashlib
import hmac
import struct
import time

PERIOD = 30


def code(secret: str, at: float | None = None) -> str:
    """Mã 6 số của khung 30 giây chứa thời điểm `at` (mặc định là bây giờ). Keycloak dùng khóa dạng chữ
    làm byte của HMAC, không giải base32, nên ở đây cũng vậy."""
    counter = int((time.time() if at is None else at) // PERIOD)
    digest = hmac.new(secret.encode(), struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"
