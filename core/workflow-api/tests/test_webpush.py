# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử kênh Web Push và email (ADR 0085) không cần mạng: trình duyệt giải được bản mã bằng khóa của nó,
# chữ ký VAPID kiểm được bằng khóa công khai giao cho trình duyệt, chỉ địa chỉ HTTPS của dịch vụ đẩy đã khai
# được nhận, nội dung thư và gói đẩy chỉ có câu và liên kết.

import base64
import dataclasses
import json

import http_ece
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from app import mailer, webpush
from app.policy import Denied

FCM = "https://fcm.googleapis.com/fcm/send/abc"


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@pytest.fixture
def vapid(monkeypatch):
    key = ec.generate_private_key(ec.SECP256R1())
    der = key.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())
    changed = dataclasses.replace(
        webpush.settings, vapid_private_key=b64(der), public_url="https://dx.example"
    )
    monkeypatch.setattr(webpush, "settings", changed)
    monkeypatch.setattr(mailer, "settings", changed)
    webpush._private_key.cache_clear()
    yield key
    webpush._private_key.cache_clear()


def browser():
    key = ec.generate_private_key(ec.SECP256R1())
    point = key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return key, b64(point), b"0123456789abcdef"


def test_browser_decrypts_the_payload(vapid):
    key, p256dh, auth = browser()
    body = webpush.payload("Việc mới: Duyệt yêu cầu", "n-1")
    sealed = webpush.encrypt(body, p256dh, b64(auth))
    assert body not in sealed
    opened = http_ece.decrypt(sealed, private_key=key, auth_secret=auth, version="aes128gcm")
    assert json.loads(opened) == {"title": "Việc mới: Duyệt yêu cầu", "url": "/notices/n-1"}


def test_vapid_signature_checks_with_the_public_key(vapid):
    header = webpush.vapid_header(FCM)
    token = header.split("t=", 1)[1].split(",", 1)[0]
    public = webpush.public_key()
    assert header.endswith(f"k={public}")
    claims = jwt.decode(
        token, vapid.public_key(), algorithms=["ES256"], audience="https://fcm.googleapis.com"
    )
    assert claims["sub"].startswith("mailto:")


def test_push_is_off_without_a_key(monkeypatch):
    monkeypatch.setattr(webpush, "settings", dataclasses.replace(webpush.settings, vapid_private_key=""))
    webpush._private_key.cache_clear()
    assert webpush.public_key() is None and not webpush.configured()
    webpush._private_key.cache_clear()


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/abc",
        "https://fcm.googleapis.com.evil.example/x",
        "https://postgres/x",
        "https://fcm.googleapis.com:8443/x",
        "https://localhost/x",
    ],
)
def test_only_https_push_services_are_accepted(endpoint):
    with pytest.raises(Denied):
        webpush.check_endpoint(endpoint)


def test_known_push_services_are_accepted():
    for endpoint in (
        FCM,
        "https://updates.push.services.mozilla.com/wpush/v2/x",
        "https://web.push.apple.com/x",
    ):
        webpush.check_endpoint(endpoint)


def test_bad_browser_keys_are_refused():
    _, p256dh, auth = browser()
    webpush.check_keys(p256dh, b64(auth))
    with pytest.raises(Denied):
        webpush.check_keys(p256dh[:-4] + "AAAA", b64(auth))
    with pytest.raises(Denied):
        webpush.check_keys(p256dh, b64(b"short"))


def test_mail_has_only_the_title_and_a_link(vapid):
    mail = mailer.message("n-1", "Việc mới: Duyệt yêu cầu", "manager.a@demo.invalid")
    assert mail["Subject"] == "Việc mới: Duyệt yêu cầu"
    assert mail["To"] == "manager.a@demo.invalid"
    text = mail.get_content()
    assert "https://dx.example/notices/n-1" in text
    assert "https://dx.example/notification-settings" in text
