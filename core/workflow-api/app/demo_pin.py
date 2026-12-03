# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Mã PIN 4 số mở danh sách tài khoản demo trên trang đăng nhập (ADR 0113). demo_routes.py gọi `check` cho mỗi
# lần nhập. Khóa tạm tính chung cho cả bản cài, không theo địa chỉ: 4 số chỉ có 10.000 mã, khóa theo địa chỉ
# thì người dò đổi địa chỉ là thử tiếp. Đếm trong bộ nhớ của tiến trình (uvicorn một tiến trình, Dockerfile):
# khởi động lại workflow-api thì đếm lại từ đầu, người ngoài không gây được việc đó qua cổng.

import hmac
import math
import threading
import time
from collections.abc import Callable
from typing import Literal

Outcome = Literal["ok", "wrong", "locked", "off"]

# Cứ chừng này lần sai thì khóa tạm 1, 2, 4... phút, trần 30 phút. Ở trần, mỗi 30 phút chỉ thử được 5 mã: dò
# hết 10.000 mã mất khoảng 1.000 giờ.
ATTEMPTS_PER_LOCK = 5
MAX_LOCK_MINUTES = 30


class PinGate:
    def __init__(self, pin: str, clock: Callable[[], float] = time.monotonic):
        self._pin = pin
        self._clock = clock
        self._failed = 0
        self._locked_until = 0.0
        # Route đồng bộ chạy trong threadpool của FastAPI: kiểm khóa, so mã và đếm lần sai phải là một bước,
        # không thì nhiều yêu cầu cùng lúc cùng qua lần kiểm khóa trước khi lần sai nào được ghi.
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return bool(self._pin)

    def check(self, given: str) -> tuple[Outcome, int, int]:
        """(kết quả, số lần sai còn lại trước lần khóa sau, số giây còn khóa). Đúng thì bỏ các lần sai chưa đủ
        một vòng, để vài lần gõ nhầm rải rác không dồn thành khóa; vòng khóa đã đủ thì giữ tới khi khởi động
        lại."""
        if not self.enabled:
            return "off", 0, 0
        with self._lock:
            now = self._clock()
            if self._locked_until > now:
                return "locked", 0, math.ceil(self._locked_until - now)
            if hmac.compare_digest(given.encode(), self._pin.encode()):
                # Chỉ bỏ các lần sai lẻ, giữ số vòng khóa đã đủ: người dò không về lại khóa 1 phút mỗi khi
                # ai đó (người xem demo, `make smoke`) nhập đúng.
                self._failed -= self._failed % ATTEMPTS_PER_LOCK
                return "ok", ATTEMPTS_PER_LOCK, 0
            self._failed += 1
            if self._failed % ATTEMPTS_PER_LOCK:
                return "wrong", ATTEMPTS_PER_LOCK - self._failed % ATTEMPTS_PER_LOCK, 0
            rounds = self._failed // ATTEMPTS_PER_LOCK
            self._locked_until = now + 60 * min(MAX_LOCK_MINUTES, 2 ** min(rounds - 1, 5))
            return "locked", 0, int(self._locked_until - now)
