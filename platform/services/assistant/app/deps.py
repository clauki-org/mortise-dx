# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần dùng chung của các route: người gọi lấy từ token, mô hình đã chọn theo cấu hình, lý do trả khi gặp lỗi
# không lường trước. main.py và draft_routes.py cùng dùng `model` ở đây, nên kiểm thử thay mô hình bằng
# `app.dependency_overrides[model]` một lần là áp cho mọi route.

import time
from typing import Annotated

from fastapi import Depends

from .auth import caller_from_token
from .model import Model
from .providers import configured
from .retrieval import Caller

UNEXPECTED = "Trợ lý gặp lỗi không lường trước; báo người vận hành xem log của assistant."

_model: Model | None = None


def choose_model() -> None:
    """Chọn nhà cung cấp theo cấu hình; main.py gọi một lần lúc khởi động."""
    # Gọi lúc khởi động để cấu hình sai hiện trong log ngay khi container chạy, không đợi câu hỏi đầu tiên;
    # gọi sau khi main.py đặt cấu hình log, để dòng cảnh báo của providers.py mang mức và tên logger.
    global _model
    _model = configured()


def model() -> Model:
    return _model


CallerDep = Annotated[Caller, Depends(caller_from_token)]
ModelDep = Annotated[Model, Depends(model)]


def elapsed_ms(started: float) -> int:
    return round((time.monotonic() - started) * 1000)
