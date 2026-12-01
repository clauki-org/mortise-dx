# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Vòng lặp của dịch vụ nhận dạng chữ (profile `ocr`, ADR 0092): nhận từng tệp trong hàng chờ, xử lý, hết tệp
# thì nghỉ OCR_POLL_SECONDS giây. Không mở cổng nào và không nhận yêu cầu từ ngoài: tải lên không chờ dịch vụ
# này, nên dịch vụ chết hay chưa bật thì tệp vẫn được lưu, chỉ chưa có chữ. Mỗi vòng ghi thời điểm vào
# OCR_HEARTBEAT_FILE để healthcheck của compose biết vòng lặp còn chạy.

import logging
import time
from functools import partial
from pathlib import Path

from . import config, engine, worker
from .store import Store

logging.basicConfig(format="%(levelname)s %(name)s: %(message)s", level=logging.INFO)
log = logging.getLogger("ocr")


# CSDL từ chối chính câu lệnh (worker.Rejected): lỗi của mã hay quyền, không tự hết. Nghỉ lâu để log không đầy
# cùng một dòng mỗi vài giây; người vận hành sửa xong thì khởi động lại dịch vụ.
REJECTED_BACKOFF_SECONDS = 600.0


def cycle(store: Store, options: engine.Options, engine_name: str, limit: int, poll: float) -> float:
    """Xử lý một tệp; trả số giây nghỉ trước vòng sau (0 khi vừa xử lý xong một tệp)."""
    job = None
    try:
        job = store.claim()
        if job is None:
            return poll
        recognize = partial(engine.recognize, options=options)
        status = worker.process(job, store.read, recognize, store, engine_name, limit)
    except worker.Unavailable as problem:
        log.error("Chưa xử lý được, thử lại sau: %s", problem)
        if job is not None:
            _release(store, job)
        return poll
    except worker.Rejected as problem:
        log.error(
            "Lỗi của dịch vụ hay quyền CSDL, nghỉ %g giây; báo người vận hành: %s",
            REJECTED_BACKOFF_SECONDS,
            problem,
        )
        if job is not None:
            _give_up(store, job)
        return REJECTED_BACKOFF_SECONDS
    log.info("Tệp %s/%s: %s", job.tenant, job.file_id, status)
    return 0.0


def _give_up(store: Store, job: worker.Job) -> None:
    # Câu ghi kết quả có thể chính là câu bị từ chối; khi đó tệp ở lại "đang nhận dạng" tới khi hết số lần
    # thử.
    try:
        store.finish(
            job, "failed", "Dịch vụ nhận dạng bị CSDL từ chối; báo người vận hành xem log của dịch vụ ocr."
        )
    except (worker.Unavailable, worker.Rejected) as problem:
        log.error("Chưa ghi được lỗi của tệp %s: %s", job.file_id, problem)


def _release(store: Store, job: worker.Job) -> None:
    # CSDL cũng lỗi thì không trả được; tệp vẫn được nhận lại khi hết hạn của tệp làm dở.
    try:
        store.release(job)
    except (worker.Unavailable, worker.Rejected) as problem:
        log.error("Chưa trả được tệp %s về hàng chờ: %s", job.file_id, problem)


def main() -> None:
    settings = config.load()
    options = engine.Options(settings.lang, settings.timeout, settings.max_pages, settings.dpi)
    engine_name = f"{engine.version()} ({settings.lang})"
    store = Store(settings)
    heartbeat = Path(settings.heartbeat)
    log.info("Bắt đầu nhận dạng chữ bằng %s", engine_name)
    while True:
        heartbeat.write_text(str(time.time()))
        wait = cycle(store, options, engine_name, settings.max_chars, settings.poll_seconds)
        if wait:
            time.sleep(wait)


if __name__ == "__main__":
    main()
