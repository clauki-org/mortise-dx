# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kênh email của thông báo (ADR 0085): dựng thư và gửi qua SMTP cấu hình trong .env (SMTP_*). deliver.py gọi
# từ luồng gửi, không từ lần quét. Thư chỉ có câu của thông báo (tên bước do gói khai trong BPMN) và liên kết
# về ứng dụng; không có dữ liệu của hồ sơ, ý kiến hay tên người khác, vì thư rời máy chủ và nằm lại ở hộp thư.

import smtplib
import ssl
from email.message import EmailMessage
from email.utils import make_msgid

from .config import settings

# Một lần gửi không chờ quá chừng này giây: máy chủ thư treo thì lần sau thử lại, luồng gửi không đứng.
TIMEOUT = 15


class SendError(Exception):
    """Gửi không được; `final` là thử lại cũng vô ích (địa chỉ bị từ chối)."""

    def __init__(self, reason: str, final: bool = False):
        super().__init__(reason)
        self.final = final


def configured() -> bool:
    return bool(settings.smtp_host)


def notice_link(notification_id: str) -> str:
    # Giao diện tự tìm nơi mở (việc, hay hồ sơ trên mục của gói) từ mã thông báo; địa chỉ không mang mã việc
    # hay hồ sơ.
    return f"{settings.public_url}/notices/{notification_id}"


def message(notification_id: str, title: str, to: str) -> EmailMessage:
    mail = EmailMessage()
    mail["From"] = settings.smtp_from
    mail["To"] = to
    mail["Subject"] = title
    mail["Message-ID"] = make_msgid(domain=settings.smtp_from.rpartition("@")[2] or None)
    mail["Auto-Submitted"] = "auto-generated"
    mail.set_content(
        f"{title}\n\n"
        f"Mở trong ứng dụng: {notice_link(notification_id)}\n\n"
        "Thư gửi tự động khi có thông báo mới cho bạn. Tắt thư ở Cài đặt thông báo: "
        f"{settings.public_url}/notification-settings\n"
    )
    return mail


def send(mail: EmailMessage) -> None:
    try:
        with _connect() as smtp:
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(mail)
    except smtplib.SMTPRecipientsRefused as error:
        # Chỉ ghi mã lỗi: câu này vào log và cột last_error, mà log gửi thư không chứa địa chỉ (deliver.py).
        codes = ", ".join(sorted({str(code) for code, _ in error.recipients.values()}))
        raise SendError(f"máy chủ thư từ chối địa chỉ nhận (mã {codes})", final=True) from error
    except smtplib.SMTPAuthenticationError as error:
        raise SendError(f"đăng nhập SMTP sai ({error.smtp_code}); kiểm SMTP_USER, SMTP_PASSWORD") from error
    except (smtplib.SMTPException, OSError) as error:
        raise SendError(f"không gửi được qua {settings.smtp_host}:{settings.smtp_port}: {error}") from error


def _connect() -> smtplib.SMTP:
    if settings.smtp_tls == "tls":
        return smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, timeout=TIMEOUT, context=ssl.create_default_context()
        )
    smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=TIMEOUT)
    if settings.smtp_tls == "starttls":
        # Máy chủ không nhận STARTTLS thì đóng kết nối ngay, không gửi bản rõ.
        try:
            smtp.starttls(context=ssl.create_default_context())
        except BaseException:
            smtp.close()
            raise
    return smtp
