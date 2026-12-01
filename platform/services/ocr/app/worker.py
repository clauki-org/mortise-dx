# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Xử lý một tệp đã nhận từ hàng chờ (ADR 0092): đọc nội dung, xác định loại tệp từ các byte đầu, nhận dạng,
# dọn chữ, ghi kết quả. Kho tệp, CSDL và động cơ được truyền vào, nên kiểm thử chạy được bằng bản giả, không
# cần lõi. Lỗi của tệp (hỏng, quá giờ, không có chữ) được ghi thành trạng thái kèm lý do để giao diện báo; lỗi
# của hạ tầng (kho tệp, CSDL) để tệp ở trạng thái đang xử lý, lượt sau nhận lại cho tới khi hết số lần thử.

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from . import engine, text

log = logging.getLogger("ocr.worker")


@dataclass(frozen=True)
class Job:
    file_id: str
    tenant: str


class Unavailable(Exception):
    """Kho tệp hay CSDL chưa dùng được; thử lại ở lượt sau."""


class Rejected(Exception):
    """CSDL từ chối chính câu lệnh (SQLSTATE lớp 42: cú pháp, quyền): thử lại ngay chỉ lặp lại cùng lỗi."""


class Results(Protocol):
    def done(self, job: Job, pages: list[str], engine_name: str, note: str | None) -> None: ...

    def finish(self, job: Job, status: str, reason: str) -> None: ...


Recognize = Callable[[bytes, str], engine.Result]


def notes(result: engine.Result, clipped: bool, limit: int) -> str | None:
    """Ghi chú cho người đọc khi chữ đã lưu không phải toàn bộ tệp."""
    parts = []
    if result.total_pages is not None:
        parts.append(f"Chỉ nhận dạng {len(result.pages)} trang đầu trên tổng {result.total_pages} trang.")
    if clipped:
        parts.append(f"Chữ dài quá {limit} ký tự nên chỉ lưu phần đầu.")
    return " ".join(parts) or None


def process(
    job: Job,
    read: Callable[[Job], bytes],
    recognize: Recognize,
    results: Results,
    engine_name: str,
    limit: int,
) -> str:
    """Trạng thái đã ghi: `done`, `skipped` hay `failed`. Unavailable thì không ghi gì."""
    data = read(job)
    found = engine.kind(data[:16])
    if found is None:
        results.finish(job, "skipped", "Nội dung tệp không phải ảnh hay PDF nhận dạng được.")
        return "skipped"
    try:
        result = recognize(data, found)
    except engine.EngineError as error:
        log.warning("Không nhận dạng được tệp %s/%s: %s", job.tenant, job.file_id, error)
        results.finish(job, "failed", str(error))
        return "failed"
    pages = [text.tidy(page) for page in result.pages]
    if not any(pages):
        results.finish(job, "skipped", "Không thấy chữ nào trong tệp.")
        return "skipped"
    kept, clipped = text.clip(pages, limit)
    results.done(job, kept, engine_name, notes(result, clipped, limit))
    return "done"
