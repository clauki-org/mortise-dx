# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Quy tắc của trang thiết lập lần đầu (ADR 0109), hàm thuần để kiểm thử đủ: băm mã như scripts/setup-code.sh,
# lời từ chối cho từng kết quả kiểm mã của CSDL (core.setup_check, core.setup_begin), kiểm tên org, và thứ tự
# bật tắt gói mà trigger app_states_guard nhận. setup_routes.py và setup_store.py gọi các hàm ở đây.

import hashlib
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass

from .policy import Denied

ADMIN_ROLE = "tenant_admin"
# Người làm ghi vào nhật ký thay đổi và nhật ký quản lý tài khoản: chưa có ai đăng nhập lúc thiết lập.
ACTOR = "setup"
ACTOR_NAME = "Trang thiết lập"
# Mã dài 20 ký tự; giới hạn thân để không băm chuỗi tùy ý dài.
CODE_MAX = 64
_NOT_CODE = re.compile(r"[^A-Z0-9]")

NEW_CODE = "Nhờ người vận hành chạy `make setup-code` trên máy chủ để lấy mã mới."
REFUSALS = {
    "none": (404, "Bản cài này không có bước thiết lập; đăng nhập như thường."),
    "done": (410, "Bản cài đã thiết lập xong, trang này đã khóa. Đăng nhập bằng tài khoản quản trị."),
    "expired": (403, f"Mã thiết lập đã hết hạn. {NEW_CODE}"),
}
BUSY = "Đang có một lần thiết lập khác chạy; chờ vài giây rồi tải lại trang."


def code_hash(code: str) -> str:
    """SHA-256 của mã đã chuẩn hóa: chữ hoa, bỏ gạch và khoảng trắng, như lúc scripts/setup-code.sh băm."""
    return hashlib.sha256(_NOT_CODE.sub("", code.upper()).encode()).hexdigest()


def refuse(outcome: str, attempts_left: int = 0, retry_after: int = 0) -> None:
    """Ném lời từ chối cho kết quả kiểm mã khác ok. Khóa tạm (locked) là 429 kèm số phút chờ: hết khóa thì
    chính mã đó lại dùng được, không cần cấp mã mới."""
    if outcome == "ok":
        return
    if outcome == "wrong":
        raise Denied(403, f"Mã thiết lập không đúng; còn {attempts_left} lần thử trước khi trang tạm khóa.")
    if outcome == "locked":
        wait = f"{math.ceil(retry_after / 60)} phút" if retry_after > 0 else "ít phút"
        raise Denied(429, f"Nhập sai mã nhiều lần nên trang tạm khóa; thử lại sau {wait}.")
    raise Denied(*REFUSALS.get(outcome, (503, f"CSDL trả kết quả lạ ({outcome}); báo người vận hành.")))


def check_org_name(name: str) -> str:
    name = " ".join(name.split())
    if not 1 <= len(name) <= 100:
        raise Denied(400, "Tên org dài 1 đến 100 ký tự.")
    return name


@dataclass(frozen=True)
class App:
    """Một gói đã cài như platform.setup_apps() trả về."""

    app: str
    name: str
    description: str | None
    requires: tuple[str, ...]
    enabled: bool


def plan_apps(installed: Iterable[App], chosen: Iterable[str]) -> list[tuple[str, bool]]:
    """(gói, bật) theo thứ tự trigger app_states_guard nhận: tắt gói dùng trước gói nó cần, bật gói cần
    trước gói dùng. Chỉ gói đổi trạng thái, để không thêm dòng nhật ký cho gói không đổi. Gói chọn mà thiếu
    gói nó cần thì từ chối cả yêu cầu, trước mọi lời gọi ra Keycloak."""
    apps = {a.app: a for a in installed}
    wanted = set(chosen)
    unknown = sorted(wanted - apps.keys())
    if unknown:
        raise Denied(400, f"Bản cài không có gói {', '.join(unknown)}; tải lại trang để thấy danh sách gói.")
    for app in sorted(wanted):
        missing = [apps[r].name if r in apps else r for r in apps[app].requires if r not in wanted]
        if missing:
            raise Denied(400, f"Gói {apps[app].name} cần gói {', '.join(missing)}; chọn thêm gói đó.")
    order = _dependency_order(apps)
    off = [(a, False) for a in reversed(order) if apps[a].enabled and a not in wanted]
    on = [(a, True) for a in order if not apps[a].enabled and a in wanted]
    return off + on


def _dependency_order(apps: dict[str, App]) -> list[str]:
    ordered: list[str] = []

    def visit(app: str, path: tuple[str, ...]) -> None:
        if app in ordered or app in path:
            return
        for needed in apps[app].requires:
            if needed in apps:
                visit(needed, (*path, app))
        ordered.append(app)

    for app in sorted(apps):
        visit(app, ())
    return ordered
