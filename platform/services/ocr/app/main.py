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


def cycle(store: Store, options: engine.Options, engine_name: str, limit: int) -> bool:
    """Xử lý một tệp; False khi hàng chờ trống hay hạ tầng chưa sẵn sàng."""
    try:
        job = store.claim()
        if job is None:
            return False
        recognize = partial(engine.recognize, options=options)
        status = worker.process(job, store.read, recognize, store, engine_name, limit)
    except worker.Unavailable as problem:
        log.error("Chưa xử lý được, thử lại sau: %s", problem)
        return False
    log.info("Tệp %s/%s: %s", job.tenant, job.file_id, status)
    return True


def main() -> None:
    settings = config.load()
    options = engine.Options(settings.lang, settings.timeout, settings.max_pages, settings.dpi)
    engine_name = f"{engine.version()} ({settings.lang})"
    store = Store(settings)
    heartbeat = Path(settings.heartbeat)
    log.info("Bắt đầu nhận dạng chữ bằng %s", engine_name)
    while True:
        heartbeat.write_text(str(time.time()))
        if not cycle(store, options, engine_name, settings.max_chars):
            time.sleep(settings.poll_seconds)


if __name__ == "__main__":
    main()
