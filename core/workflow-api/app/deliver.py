# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Luồng gửi email và Web Push (ADR 0085), chạy nền trong workflow-api cạnh lần quét (sweep.py) nhưng là luồng
# riêng: lần quét chỉ xếp hàng (db.insert_notifications), luồng này đọc hàng đợi, gửi, thử lại khi lỗi với
# thời gian chờ tăng dần. Máy chủ thư hay dịch vụ đẩy chậm, lỗi chỉ làm chậm luồng này, không làm chậm thông
# báo trong ứng dụng. Mỗi lần gửi ghi một dòng log: kênh, mã hàng đợi, kết quả; không ghi địa chỉ hay câu của
# thông báo.

import logging
import threading

from . import channel_store, mailer, webpush
from .config import settings
from .mailer import SendError
from .policy import Denied

log = logging.getLogger("workflow-api.deliver")

BATCH = 10
# Dòng đã nhận mà chưa xong sau chừng này giây (workflow-api chết giữa lúc gửi) thì đến hạn lại. Phải dài hơn
# cả lượt khi máy chủ thư treo (mỗi thao tác SMTP chờ tới mailer.TIMEOUT), không thì bản workflow-api khác
# nhận lại dòng cuối lượt và gửi hai lần.
LEASE = 1200.0
# Chờ trước lần thử thứ 2, 3, ...; hết danh sách thì bỏ. Tổng khoảng chín giờ: máy chủ thư dừng qua đêm vẫn
# kịp.
BACKOFF = (30.0, 120.0, 600.0, 1800.0, 3600.0, 3 * 3600.0, 3 * 3600.0)


def retry_after(attempts: int) -> float | None:
    """Giây chờ sau lần thử thứ `attempts` lỗi; None là đã hết lượt."""
    return BACKOFF[attempts - 1] if attempts <= len(BACKOFF) else None


def deliver_one(row: tuple) -> str:
    """Gửi một dòng đã nhận; trả kết quả đã ghi (sent, retry, dropped)."""
    outbox_id, channel, attempts, notification_id, title, address, email_on, push = row
    try:
        if channel == "email":
            if not mailer.configured() or not address or not email_on:
                return _finish(outbox_id, channel, "dropped", "không còn địa chỉ hay người dùng đã tắt email")
            mailer.send(mailer.message(notification_id, title, address))
        else:
            if not webpush.configured() or push is None:
                return _finish(
                    outbox_id, channel, "dropped", "kênh đẩy đã tắt hay trình duyệt đã hủy đăng ký"
                )
            endpoint, p256dh, auth = push
            try:
                webpush.send(endpoint, p256dh, auth, webpush.payload(title, notification_id))
            except SendError as error:
                if error.final:
                    channel_store.drop_subscription(endpoint)
                raise
    except (SendError, Denied) as error:
        reason = str(error)
        wait = None if getattr(error, "final", False) or isinstance(error, Denied) else retry_after(attempts)
        if wait is None:
            return _finish(outbox_id, channel, "dropped", reason)
        return _finish(outbox_id, channel, "retry", reason, wait)
    # Lỗi lạ (dữ liệu khác dạng, lỗi của thư viện) tính là một lần thử hỏng; không thì dòng bị nhận lại mãi
    # sau mỗi LEASE và chặn cả lượt.
    except Exception as error:
        log.exception("Gửi thông báo %s #%s lỗi bất ngờ", channel, outbox_id)
        wait = retry_after(attempts)
        outcome = "retry" if wait is not None else "dropped"
        return _finish(outbox_id, channel, outcome, f"lỗi bất ngờ: {type(error).__name__}", wait or 0)
    return _finish(outbox_id, channel, "sent")


def _finish(outbox_id: int, channel: str, outcome: str, error: str | None = None, wait: float = 0) -> str:
    channel_store.mark(outbox_id, outcome, error, wait)
    if outcome == "sent":
        log.info("Gửi thông báo %s #%s: đã gửi", channel, outbox_id)
    else:
        log.warning("Gửi thông báo %s #%s: %s (%s)", channel, outbox_id, outcome, error)
    return outcome


def run_once() -> int:
    rows = channel_store.claim(BATCH, LEASE)
    for row in rows:
        try:
            deliver_one(row)
        except Denied as error:
            # Không ghi được kết quả (CSDL lỗi): dòng đến hạn lại sau LEASE và được gửi lại.
            log.error("Không ghi được kết quả gửi #%s: %s", row[0], error.reason)
    return len(rows)


_stop = threading.Event()


def start() -> threading.Thread | None:
    if settings.deliver_interval <= 0:
        return None
    if not mailer.configured():
        log.warning("SMTP_HOST trống: không gửi thông báo qua email")
    if not webpush.configured():
        log.warning("VAPID_PRIVATE_KEY trống: không gửi thông báo đẩy; chạy `make env` rồi `make up`")
    _stop.clear()
    thread = threading.Thread(target=_loop, name="notify-deliver", daemon=True)
    thread.start()
    return thread


def stop() -> None:
    _stop.set()


def _loop() -> None:
    while not _stop.is_set():
        try:
            # Lượt đầy thì đọc tiếp ngay: hàng đợi dài không phải chờ từng chu kỳ.
            if run_once() == BATCH:
                continue
        except Denied as error:
            log.error("Đọc hàng đợi gửi lỗi: %s", error.reason)
        # Lỗi lạ không được làm chết luồng: thư ngừng hẳn tới khi khởi động lại.
        except Exception:
            log.exception("Luồng gửi thông báo lỗi bất ngờ")
        _stop.wait(settings.deliver_interval)
