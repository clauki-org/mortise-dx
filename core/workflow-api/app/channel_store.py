# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# CSDL của kênh email và Web Push (ADR 0085): lựa chọn của từng người, đăng ký đẩy của từng trình duyệt, hàng
# đợi gửi. Mọi câu của người dùng lọc theo tenant và sub lấy từ token (channels.py); người dùng sửa được hai
# bảng đầu nên ghi kèm người làm cho nhật ký thay đổi. deliver.py dùng phần hàng đợi.

from .db import _read, _write

SETTINGS = """
SELECT email_address, email_enabled FROM core.notification_settings
WHERE tenant_id = :tenant AND recipient = :sub
"""

# Chỉ ghi khi địa chỉ đổi: không thì mỗi lần mở trang thêm một dòng nhật ký.
CAPTURE = """
INSERT INTO core.notification_settings AS s (tenant_id, recipient, email_address)
VALUES (:tenant, :sub, :address)
ON CONFLICT (tenant_id, recipient) DO UPDATE SET email_address = EXCLUDED.email_address, updated_at = now()
WHERE s.email_address IS DISTINCT FROM EXCLUDED.email_address
"""

CHOOSE = """
UPDATE core.notification_settings SET email_enabled = :enabled, updated_at = now()
WHERE tenant_id = :tenant AND recipient = :sub
"""

# endpoint là của trình duyệt: người khác đăng nhập trên cùng trình duyệt và bật đẩy thì dòng chuyển sang họ.
SUBSCRIBE = """
INSERT INTO core.push_subscriptions (tenant_id, recipient, endpoint, p256dh, auth)
VALUES (:tenant, :sub, :endpoint, :p256dh, :auth)
ON CONFLICT (endpoint) DO UPDATE SET tenant_id = EXCLUDED.tenant_id, recipient = EXCLUDED.recipient,
    p256dh = EXCLUDED.p256dh, auth = EXCLUDED.auth
"""

UNSUBSCRIBE = """
DELETE FROM core.push_subscriptions WHERE tenant_id = :tenant AND recipient = :sub AND endpoint = :endpoint
"""

SUBSCRIBED = """
SELECT 1 FROM core.push_subscriptions WHERE tenant_id = :tenant AND recipient = :sub AND endpoint = :endpoint
"""


def settings_of(tenant: str, sub: str, address: str | None) -> tuple[str | None, bool]:
    """Ghi địa chỉ từ token, trả (địa chỉ, có gửi email). Chưa chọn thì có địa chỉ là gửi."""
    who = {"tenant": tenant, "sub": sub}
    _write([(CAPTURE, {**who, "address": address})], sub, "cài đặt thông báo")
    rows = _read(lambda c: c.run(SETTINGS, **who), "cài đặt thông báo")
    stored, enabled = rows[0] if rows else (address, None)
    return stored, stored is not None and (enabled is None or enabled)


def choose_email(tenant: str, sub: str, address: str | None, enabled: bool) -> None:
    who = {"tenant": tenant, "sub": sub}
    _write(
        [(CAPTURE, {**who, "address": address}), (CHOOSE, {**who, "enabled": enabled})],
        sub,
        "cài đặt thông báo",
    )


def subscribe(tenant: str, sub: str, endpoint: str, p256dh: str, auth: str) -> None:
    params = {"tenant": tenant, "sub": sub, "endpoint": endpoint, "p256dh": p256dh, "auth": auth}
    _write([(SUBSCRIBE, params)], sub, "đăng ký thông báo đẩy")


def unsubscribe(tenant: str, sub: str, endpoint: str) -> None:
    _write(
        [(UNSUBSCRIBE, {"tenant": tenant, "sub": sub, "endpoint": endpoint})], sub, "đăng ký thông báo đẩy"
    )


def subscribed(tenant: str, sub: str, endpoint: str) -> bool:
    params = {"tenant": tenant, "sub": sub, "endpoint": endpoint}
    return bool(_read(lambda c: c.run(SUBSCRIBED, **params), "đăng ký thông báo đẩy"))


# Nhận một lượt dòng đến hạn và hẹn sẵn lần thử sau (lease): workflow-api chết giữa lúc gửi thì dòng tự đến
# hạn lại. SKIP LOCKED: nhiều bản workflow-api không nhận cùng một dòng.
CLAIM = """
UPDATE core.notification_outbox o
SET attempts = o.attempts + 1, next_at = now() + make_interval(secs => :lease)
FROM (
    SELECT id FROM core.notification_outbox
    WHERE sent_at IS NULL AND dropped_at IS NULL AND next_at <= now()
    ORDER BY next_at LIMIT :limit FOR UPDATE SKIP LOCKED
) due, core.notifications n
LEFT JOIN core.notification_settings s ON s.tenant_id = n.tenant_id AND s.recipient = n.recipient
WHERE o.id = due.id AND n.id = o.notification_id
RETURNING o.id, o.channel, o.attempts, n.id::text, n.title, s.email_address,
    coalesce(s.email_enabled, true),
    (SELECT json_build_array(p.endpoint, p.p256dh, p.auth) FROM core.push_subscriptions p
     WHERE p.id = o.subscription_id)
"""


def claim(limit: int, lease: float) -> list[tuple]:
    def run(connection):
        connection.run("BEGIN")
        rows = connection.run(CLAIM, limit=limit, lease=lease)
        connection.run("COMMIT")
        return rows

    return _read(run, "hàng đợi gửi thông báo")


def mark(outbox_id: int, outcome: str, error: str | None = None, retry_in: float = 0) -> None:
    """outcome: sent (đã gửi), retry (thử lại sau retry_in giây), dropped (bỏ, không thử nữa)."""
    sql = {
        "sent": "UPDATE core.notification_outbox SET sent_at = now(), last_error = NULL WHERE id = :id",
        "retry": "UPDATE core.notification_outbox SET next_at = now() + make_interval(secs => :wait), "
        "last_error = :error WHERE id = :id",
        "dropped": "UPDATE core.notification_outbox SET dropped_at = now(), last_error = :error "
        "WHERE id = :id",
    }[outcome]
    params: dict = {"id": outbox_id}
    if outcome != "sent":
        params["error"] = (error or "")[:500]
    if outcome == "retry":
        params["wait"] = retry_in
    _write([(sql, params)], None, "hàng đợi gửi thông báo")


def drop_subscription(endpoint: str) -> None:
    _write(
        [("DELETE FROM core.push_subscriptions WHERE endpoint = :endpoint", {"endpoint": endpoint})],
        None,
        "đăng ký đẩy",
    )
