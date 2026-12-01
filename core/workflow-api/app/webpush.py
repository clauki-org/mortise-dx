# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kênh Web Push của thông báo (ADR 0085). Trình duyệt đăng ký với dịch vụ đẩy của hãng (FCM, Mozilla, Apple,
# WNS) bằng khóa công khai VAPID của bản cài, rồi gửi địa chỉ đẩy và khóa của nó lên channels.py. Mỗi lần gửi:
# mã hóa nội dung cho riêng trình duyệt đó (RFC 8291, thư viện http-ece), ký VAPID (RFC 8292, ES256 bằng
# PyJWT), POST tới địa chỉ đẩy. Dịch vụ đẩy chỉ thấy bản mã; nội dung là câu của thông báo và đường dẫn trong
# ứng dụng.

import base64
import json
import time
from functools import cache
from urllib.parse import urlsplit

import http_ece
import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_der_private_key

from .config import settings
from .mailer import SendError
from .policy import Denied

# Dịch vụ đẩy giữ thông báo chừng này giây khi trình duyệt đang tắt; quá hạn thì bỏ, vì việc cũ đã có trên
# chuông.
TTL = 86400
TIMEOUT = 15


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64url(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


@cache
def _private_key() -> ec.EllipticCurvePrivateKey | None:
    if not settings.vapid_private_key:
        return None
    try:
        key = load_der_private_key(_unb64url(settings.vapid_private_key), password=None)
    except ValueError as error:
        raise RuntimeError(
            "VAPID_PRIVATE_KEY không đọc được; xóa dòng đó trong .env rồi chạy `make env`."
        ) from error
    if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
        raise RuntimeError(
            "VAPID_PRIVATE_KEY phải là khóa P-256; xóa dòng đó trong .env rồi chạy `make env`."
        )
    return key


def configured() -> bool:
    return _private_key() is not None


def public_key() -> str | None:
    """Khóa công khai VAPID (điểm P-256 không nén, base64url) cho pushManager.subscribe; None nếu tắt."""
    key = _private_key()
    if key is None:
        return None
    return b64url(key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))


def check_endpoint(endpoint: str) -> None:
    """Từ chối địa chỉ đẩy không phải HTTPS tới dịch vụ đẩy đã khai: workflow-api sẽ POST tới địa chỉ này."""
    parts = urlsplit(endpoint)
    host = (parts.hostname or "").lower()
    allowed = any(host == h or host.endswith("." + h) for h in settings.push_hosts)
    if parts.scheme != "https" or parts.port not in (None, 443) or not allowed:
        raise Denied(
            400,
            "Trình duyệt này dùng dịch vụ đẩy chưa được bản cài cho phép; người vận hành thêm tên máy vào "
            "PUSH_HOSTS.",
        )


def check_keys(p256dh: str, auth: str) -> None:
    try:
        point, secret = _unb64url(p256dh), _unb64url(auth)
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), point)
    except ValueError as error:
        raise Denied(400, "Khóa của đăng ký đẩy không hợp lệ; tắt rồi bật lại thông báo đẩy.") from error
    if len(secret) != 16:
        raise Denied(400, "Khóa của đăng ký đẩy không hợp lệ; tắt rồi bật lại thông báo đẩy.")


def payload(title: str, notification_id: str) -> bytes:
    return json.dumps({"title": title, "url": f"/notices/{notification_id}"}, ensure_ascii=False).encode()


def encrypt(body: bytes, p256dh: str, auth: str) -> bytes:
    # Mỗi lần một khóa tạm mới (RFC 8291): lộ một bản mã không giải được bản khác.
    return http_ece.encrypt(
        body,
        private_key=ec.generate_private_key(ec.SECP256R1()),
        dh=_unb64url(p256dh),
        auth_secret=_unb64url(auth),
        version="aes128gcm",
    )


def vapid_header(endpoint: str) -> str:
    parts = urlsplit(endpoint)
    claims = {
        "aud": f"{parts.scheme}://{parts.netloc}",
        "exp": int(time.time()) + 12 * 3600,
        "sub": settings.vapid_subject,
    }
    token = jwt.encode(claims, _private_key(), algorithm="ES256")
    return f"vapid t={token}, k={public_key()}"


def send(endpoint: str, p256dh: str, auth: str, body: bytes) -> None:
    check_endpoint(endpoint)
    headers = {
        "Authorization": vapid_header(endpoint),
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(TTL),
        "Urgency": "normal",
    }
    try:
        response = httpx.post(endpoint, content=encrypt(body, p256dh, auth), headers=headers, timeout=TIMEOUT)
    except httpx.HTTPError as error:
        raise SendError(f"không gọi được dịch vụ đẩy {urlsplit(endpoint).hostname}: {error}") from error
    # 404, 410: trình duyệt đã hủy đăng ký; giữ lại thì lần nào cũng lỗi.
    if response.status_code in (404, 410):
        raise SendError(f"đăng ký đẩy đã hết hiệu lực ({response.status_code})", final=True)
    if not response.is_success:
        raise SendError(f"dịch vụ đẩy trả {response.status_code}: {response.text[:200]}")
