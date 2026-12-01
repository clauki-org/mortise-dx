# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần dùng chung của hai lệnh đo trợ lý (docs/assistant-eval.md): scripts/assistant-eval.py (hỏi văn bản) và
# scripts/assistant-eval-intents.py (hỏi dữ liệu theo ý định, theo vai trò). Đọc biến từ môi trường hay .env
# mà không in giá trị, gọi cổng, lấy token của tài khoản demo, ghi loại máy và commit của mã nguồn vào kết
# quả.

import json
import os
import platform
import re
import subprocess
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Trợ lý chờ mô hình tối đa ASSISTANT_TIMEOUT_SECONDS (150 s trong compose.yaml); chờ lâu hơn thế để lỗi
# quá giờ là của trợ lý, có lý do trong phản hồi, chứ không phải của lệnh đo.
REQUEST_TIMEOUT = 200


def env_value(name: str) -> str:
    """Biến môi trường trước, rồi tới .env; không in giá trị, vì có thể là mật khẩu."""
    if os.environ.get(name):
        return os.environ[name]
    try:
        with open(os.path.join(ROOT, ".env"), encoding="utf-8") as file:
            for line in file:
                if line.startswith(f"{name}="):
                    return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


def post(url: str, body: bytes, headers: dict) -> tuple[int, dict]:
    # S310: địa chỉ chỉ là MORTISE_PUBLIC_URL, run() đã kiểm nó bắt đầu bằng http(s)://.
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:  # noqa: S310
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read())
        except ValueError:
            return error.code, {}


class TokenError(Exception):
    """Không lấy được token; câu đó ghi là lỗi của lượt đo, các câu sau vẫn chạy."""


def token(base: str, user: str, password: str, totp: str | None = None) -> str:
    return grant(base, user, {"grant_type": "password", "username": user, "password": password}, totp)[
        "access_token"
    ]


def grant(base: str, user: str, fields: dict, totp: str | None = None) -> dict:
    """Thân phản hồi token của Keycloak (client mortise-test): access_token, refresh_token, expires_in.
    `totp` cho tài khoản phải nhập OTP (người duyệt, ADR 0011)."""
    form = urllib.parse.urlencode(
        {"client_id": "mortise-test", **fields, **({"totp": totp} if totp else {})}
    ).encode()
    try:
        status, body = post(
            f"{base}/auth/realms/mortise/protocol/openid-connect/token",
            form,
            {"Content-Type": "application/x-www-form-urlencoded"},
        )
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        raise TokenError(f"Không gọi được {base}/auth ({error}); kiểm lõi đang chạy (make ps).") from error
    if status != 200 or "access_token" not in body:
        raise TokenError(
            f"Không lấy được token cho {user} (HTTP {status}); kiểm lõi đang chạy, đã `make seed`, "
            "và DEMO_USER_PASSWORD đúng với .env của bản đang chạy."
        )
    return body


def read_text(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as file:
            return file.read()
    except OSError:
        return ""


def machine() -> dict:
    # Chỉ loại máy, không tên máy hay địa chỉ: tệp kết quả được commit công khai.
    cpu = re.search(r"^model name\s*:\s*(.+)$", read_text("/proc/cpuinfo"), re.M)
    ram = re.search(r"^MemTotal:\s*(\d+) kB", read_text("/proc/meminfo"), re.M)
    return {
        "cpu": cpu.group(1).strip() if cpu else platform.processor() or platform.machine(),
        "cpus": os.cpu_count(),
        "ram_gib": round(int(ram.group(1)) / 1024**2, 1) if ram else None,
        "os": f"{platform.system()} {platform.release()}",
    }


def _git(*args: str) -> str:
    # git lấy theo PATH như mọi lệnh khác của Makefile; không có git thì commit ghi là không đọc được.
    command = ["git", *args]
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()  # noqa: S603


def commit() -> str:
    try:
        head, dirty = _git("rev-parse", "--short", "HEAD"), _git("status", "--porcelain")
    except (OSError, subprocess.CalledProcessError):
        return "không đọc được"
    return f"{head}{' (có thay đổi chưa commit)' if dirty else ''}"
