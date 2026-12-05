# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Tính véc-tơ còn thiếu cho đoạn văn bản của một đơn vị (ADR 0118), chạy nền sau khi tải lên hay khi quản trị
# bấm "Tính lại chỉ mục tìm kiếm". Cùng nhà cung cấp embedding với câu hỏi (embedding.py) và cùng phép thử lỗi
# thời với bộ cài gói, nên véc-tơ tính ở đây và véc-tơ của `make assistant-embed` thay được cho nhau. Trạng
# thái (đang tính, lỗi lần trước) chỉ sống trong tiến trình: dịch vụ khởi động lại giữa chừng thì đoạn còn
# thiếu vẫn hiện "Chưa tính véc-tơ" và bấm lại là tính tiếp, không mất gì.

import logging
import threading

from . import unit_store
from .embedding import EmbeddingUnavailable, embedder, vector_literal
from .errors import Denied

log = logging.getLogger("assistant.unit_index")

# Lô nhỏ như app/embed_cli.py, để một lời gọi không vượt thời gian chờ của Ollama trên CPU.
BATCH = 16
# Trần số đoạn của một lượt; lượt sau tính tiếp phần còn lại.
MAX_PER_RUN = 20_000
# Lý do chi tiết (tên máy, mã lỗi mạng) chỉ vào log; trang quản trị hiện câu chung kèm việc cần làm.
UNAVAILABLE = (
    "Chưa tính được véc-tơ vì mô hình nhúng chưa sẵn sàng; người vận hành bật bằng make ai-up rồi bấm "
    "tính lại. Trợ lý vẫn tìm các đoạn này theo từ khóa."
)

# Một lượt tính mỗi lúc trong cả tiến trình: Ollama trên CPU chạy hai lượt song song chỉ chậm cả hai.
_lock = threading.Lock()
# Khóa riêng cho tập đơn vị đang tính: `claim` không được chờ cả một lượt tính mới trả lời.
_lock_state = threading.Lock()
_running: set[str] = set()
# Đơn vị có đoạn mới trong lúc lượt của nó đang chạy: lượt đó đã đọc danh sách đoạn thiếu, nên phải đọc lại.
_again: set[str] = set()
_errors: dict[str, str] = {}


def running(tenant: str) -> bool:
    return tenant in _running


def last_error(tenant: str) -> str | None:
    return _errors.get(tenant)


def claim(tenant: str) -> bool:
    """Đánh dấu đơn vị đang tính; False khi đã có lượt cho đơn vị đó, và lượt đó sẽ tính thêm một vòng."""
    with _lock_state:
        if tenant in _running:
            _again.add(tenant)
            return False
        _running.add(tenant)
        return True


def run(tenant: str) -> None:
    """Tính véc-tơ còn thiếu của đơn vị; gọi sau `claim`.

    Lỗi không ném ra mà ghi lại cho trang quản trị đọc."""
    try:
        while True:
            count = _embed(tenant)
            log.info("Đã tính véc-tơ cho %d đoạn của đơn vị %s", count, tenant)
            with _lock_state:
                if tenant not in _again:
                    break
                _again.discard(tenant)
        _errors.pop(tenant, None)
    except EmbeddingUnavailable as problem:
        log.warning("Chưa tính được véc-tơ cho đơn vị %s: %s", tenant, problem)
        _errors[tenant] = UNAVAILABLE
    except Denied as error:
        _errors[tenant] = error.reason
    except Exception:
        log.exception("Lỗi không lường trước khi tính véc-tơ cho đơn vị %s", tenant)
        _errors[tenant] = "Lỗi không lường trước khi tính véc-tơ; báo người vận hành xem log của assistant."
    finally:
        with _lock_state:
            _running.discard(tenant)
            _again.discard(tenant)


def _embed(tenant: str) -> int:
    model = embedder()
    with _lock:
        rows = unit_store.pending(tenant, model.info.model, model.info.digest, MAX_PER_RUN)
        for start in range(0, len(rows), BATCH):
            batch = rows[start : start + BATCH]
            vectors = model.embed([f"{row['label']}\n{row['text']}" for row in batch], "passage")
            stored = [
                {key: row[key] for key in ("app", "document_id", "passage_id", "sha256")}
                | {"embedding": vector_literal(vector)}
                for row, vector in zip(batch, vectors, strict=True)
            ]
            unit_store.store_vectors(tenant, model.info.model, model.info.digest, stored)
    return len(rows)
