# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Cấu hình đọc từ biến môi trường do compose.yaml truyền vào; thiếu biến thì dừng ngay
# lúc khởi động thay vì lỗi giữa chừng.

import os
import re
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
    flowable_url: str
    flowable_user: str
    flowable_password: str
    # Client Keycloak của dịch vụ được mở quy trình thay cho một tenant (ADR 0017). Để trống thì không có
    # dịch vụ nào.
    service_clients: frozenset[str]
    # Vai trò CSDL workflow_api: đọc bảng phân cấp thẩm quyền và bảng tenant (ADR 0028), thêm dòng niêm phong
    # và hạn của bước chờ (ADR 0053).
    db_host: str
    db_name: str
    db_user: str
    db_password: str
    # Thông báo trong ứng dụng (ADR 0073). Client Keycloak chỉ đọc người dùng và group, để biết ai trong
    # tenant giữ vai trò của bước. Để trống secret thì không báo cho vai trò, chỉ báo cho người được giao và
    # người lập.
    keycloak_url: str
    keycloak_client: str
    keycloak_secret: str
    # Đổi chính sách đăng nhập của đơn vị (ADR 0079): client Keycloak riêng có quyền gán vai trò cho group,
    # tách khỏi client chỉ đọc ở trên để lần quét thông báo không cầm quyền ghi. Để trống secret thì trang
    # "Đăng nhập" báo chưa cấu hình thay vì đoán.
    login_client: str
    login_secret: str
    # Quản lý tài khoản của đơn vị (ADR 0097): client riêng tạo người dùng, gán vai trò, khóa, đặt mật khẩu
    # tạm. Để trống secret thì trang "Người dùng" báo chưa cấu hình, phần còn lại của workflow-api vẫn
    # chạy.
    user_admin_client: str
    user_admin_secret: str
    # Tenant gốc của org chạy bản cài: chỉ quản trị của tenant này chỉnh thương hiệu, và thương hiệu của nó là
    # thương hiệu công khai của bản cài. Để trống thì trang báo chưa cấu hình và /v1/branding trả 404 (giao
    # diện dùng branding.json).
    org_tenant: str
    # branding.json của thư mục thương hiệu, gắn chỉ đọc vào container (compose.yaml): bỏ bản ghi thì tên
    # realm về lại tên trong tệp này.
    branding_file: str
    # Giây giữa hai lần quét việc mới, hồ sơ kết thúc và việc sắp quá hạn; 0 là tắt hẳn thông báo.
    notify_interval: float
    # Việc còn hạn ít hơn chừng này giây thì báo sắp quá hạn.
    notify_due_within: float
    # Lúc khởi động chỉ báo sự việc trong chừng này giây trước đó: lần đầu bật không gửi thông báo cho mọi
    # việc cũ.
    notify_lookback: float
    # Kênh email và Web Push (ADR 0085). Địa chỉ công khai của giao diện, để liên kết trong thư và thông báo
    # đẩy mở đúng bản cài.
    public_url: str
    # Máy chủ SMTP; để trống là tắt kênh email. tls: starttls, tls (SMTPS) hay off (chỉ cho Mailpit trong
    # máy).
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    smtp_from: str
    smtp_tls: str
    # Khóa riêng VAPID (P-256, PKCS#8 DER, base64url) do `make env` sinh; để trống là tắt Web Push.
    vapid_private_key: str
    # Liên hệ của bản cài gửi kèm mỗi lần đẩy (mailto: hay https:), dịch vụ đẩy dùng khi cần báo lỗi.
    vapid_subject: str
    # Tên máy của dịch vụ đẩy được nhận, theo hậu tố. Địa chỉ đẩy do trình duyệt gửi lên; không giới hạn thì
    # một người dùng khiến workflow-api gọi tới máy bất kỳ trong mạng nội bộ.
    push_hosts: tuple[str, ...]
    # Giây giữa hai lần đọc hàng đợi gửi; 0 là tắt luồng gửi.
    deliver_interval: float
    # Danh sách tài khoản demo trên trang đăng nhập (ADR 0113): mã PIN 4 số mở danh sách, mật khẩu chung của
    # tài khoản demo. Để trống mã là tắt, trừ bản cài chỉ chạy trên máy này (demo_local).
    demo_pin: str
    demo_password: str
    # Khóa OTP chung của tài khoản demo (DEMO_OTP_SECRET, `make seed` gắn): chỉ dùng để điền sẵn mã OTP ở bản
    # cài chỉ chạy trên máy này, hay khi trang nhập OTP gửi kèm đúng mã PIN.
    demo_otp_secret: str
    # Bản cài chỉ mở trên máy này: URL công khai là localhost (hay *.localhost, 127.0.0.1) và cổng bind
    # địa chỉ loopback (MORTISE_BIND). Khi đó trang đăng nhập hiện sẵn danh sách tài khoản demo, không hỏi
    # mã PIN.
    demo_local: bool
    # MORTISE_DEMO_OPEN=on: bản cài công khai cũng mở danh sách không cần mã, như bản cài cục bộ.
    # Ai mở được địa chỉ là đăng nhập được mọi tài khoản demo, kể cả quản trị; chỉ bật cho buổi
    # trình bày có dữ liệu hư cấu rồi tắt.
    demo_open: bool


def _seconds(name: str, default: str) -> float:
    value = os.environ.get(name) or default
    try:
        seconds = float(value)
    except ValueError as error:
        raise RuntimeError(f"{name} phải là số giây, đang là '{value}'; xem compose.yaml.") from error
    if seconds < 0:
        raise RuntimeError(f"{name} không được âm; xem compose.yaml.")
    return seconds


def _port(name: str, default: str) -> int:
    value = os.environ.get(name) or default
    if not value.isdigit() or not 0 < int(value) < 65536:
        raise RuntimeError(f"{name} phải là số cổng từ 1 tới 65535, đang là '{value}'; sửa trong .env.")
    return int(value)


def _choice(name: str, default: str, allowed: tuple[str, ...]) -> str:
    value = os.environ.get(name) or default
    if value not in allowed:
        raise RuntimeError(f"{name} phải là một trong {', '.join(allowed)}, đang là '{value}'; xem .env.")
    return value


LOOPBACK_URL = re.compile(r"^http://(([a-z0-9-]+\.)*localhost|127\.0\.0\.1|\[::1\])(:[0-9]+)?(/|$)")
LOOPBACK_BIND = {"127.0.0.1", "::1", "[::1]", "localhost"}


def _local_only(public_url: str, bind: str) -> bool:
    """Người ngoài máy này không mở được bản cài: URL công khai trỏ về loopback và cổng chỉ nghe trên
    loopback. Thiếu một trong hai thì không coi là cục bộ (bind mọi địa chỉ thì máy khác trong mạng vẫn gọi
    được cổng)."""
    return bool(LOOPBACK_URL.match(public_url.lower())) and bind.strip().lower() in LOOPBACK_BIND


def _pin(name: str) -> str:
    value = os.environ.get(name, "")
    if value and not (len(value) == 4 and value.isascii() and value.isdigit()):
        raise RuntimeError(f"{name} phải là 4 chữ số hay để trống; xem .env.")
    return value


# Dịch vụ đẩy của Chrome, Edge (FCM), Firefox (Mozilla), Safari (Apple) và Windows (WNS).
PUSH_HOSTS = "fcm.googleapis.com,push.services.mozilla.com,push.apple.com,notify.windows.com"

settings = Settings(
    jwks_url=_required("KEYCLOAK_JWKS_URL"),
    issuer=_required("KEYCLOAK_ISSUER"),
    flowable_url=_required("FLOWABLE_URL"),
    flowable_user=_required("FLOWABLE_USER"),
    flowable_password=_required("FLOWABLE_PASSWORD"),
    service_clients=frozenset(c for c in os.environ.get("WORKFLOW_SERVICE_CLIENTS", "").split(",") if c),
    db_host=_required("WORKFLOW_DB_HOST"),
    db_name=_required("WORKFLOW_DB_NAME"),
    db_user=_required("WORKFLOW_DB_USER"),
    db_password=_required("WORKFLOW_DB_PASSWORD"),
    keycloak_url=_required("KEYCLOAK_ADMIN_URL"),
    keycloak_client=os.environ.get("WORKFLOW_CLIENT_ID", "mortise-workflow-api"),
    keycloak_secret=os.environ.get("WORKFLOW_CLIENT_SECRET", ""),
    login_client=os.environ.get("LOGIN_POLICY_CLIENT_ID", "mortise-login-policy"),
    login_secret=os.environ.get("LOGIN_POLICY_CLIENT_SECRET", ""),
    user_admin_client=os.environ.get("USER_ADMIN_CLIENT_ID", "mortise-user-admin"),
    user_admin_secret=os.environ.get("USER_ADMIN_CLIENT_SECRET", ""),
    org_tenant=os.environ.get("MORTISE_ORG_TENANT", ""),
    branding_file=os.environ.get("BRANDING_FILE", "/srv/brand/branding.json"),
    notify_interval=_seconds("NOTIFY_INTERVAL_SECONDS", "10"),
    notify_due_within=_seconds("NOTIFY_DUE_WITHIN_SECONDS", "86400"),
    notify_lookback=_seconds("NOTIFY_LOOKBACK_SECONDS", "3600"),
    public_url=os.environ.get("MORTISE_PUBLIC_URL", "http://localhost:9080").rstrip("/"),
    smtp_host=os.environ.get("SMTP_HOST", ""),
    smtp_port=_port("SMTP_PORT", "587"),
    smtp_user=os.environ.get("SMTP_USER", ""),
    smtp_password=os.environ.get("SMTP_PASSWORD", ""),
    smtp_from=os.environ.get("SMTP_FROM") or "no-reply@mortise.invalid",
    smtp_tls=_choice("SMTP_TLS", "starttls", ("starttls", "tls", "off")),
    vapid_private_key=os.environ.get("VAPID_PRIVATE_KEY", ""),
    vapid_subject=os.environ.get("VAPID_SUBJECT") or "mailto:no-reply@mortise.invalid",
    push_hosts=tuple(
        h.strip().lower() for h in os.environ.get("PUSH_HOSTS", PUSH_HOSTS).split(",") if h.strip()
    ),
    deliver_interval=_seconds("DELIVER_INTERVAL_SECONDS", "5"),
    demo_pin=_pin("MORTISE_DEMO_PIN"),
    demo_password=os.environ.get("DEMO_USER_PASSWORD", ""),
    demo_otp_secret=os.environ.get("DEMO_OTP_SECRET", ""),
    demo_local=_local_only(
        os.environ.get("MORTISE_PUBLIC_URL", "http://localhost:9080"), os.environ.get("MORTISE_BIND", "")
    ),
    demo_open=os.environ.get("MORTISE_DEMO_OPEN", "").strip().lower() == "on",
)
