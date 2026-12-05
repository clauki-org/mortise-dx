# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Tách khối chữ của tệp Word (docx_text.py) thành đoạn cho trợ lý (ADR 0119). Văn bản có "Điều N." đi qua đúng
# bộ tách mà `make knowledge-fetch` dùng cho văn bản của gói (scripts/knowledge_split.py, ADR 0082), nên đoạn
# có mã và nhãn như văn bản đã soát: art-5-cl-1, "Điều 5 khoản 1". Văn bản không theo điều, khoản (quy chế
# dạng mục, kế hoạch, hướng dẫn) tách theo tiêu đề của Word rồi theo độ dài, nhãn là tiêu đề hay "Đoạn N", để
# không văn bản nào bị nạp mà không có đoạn nào.
#
# Bộ tách nằm ở scripts/ và được gắn chỉ đọc vào container (compose.yaml), không chép thêm một bản vào dịch
# vụ: hai bản sẽ lệch nhau. Nhập lúc gọi chứ không lúc nạp mô-đun, để `make contracts` xuất OpenAPI được mà
# không cần tệp đó.

import importlib
import unicodedata

from .docx_text import Block
from .errors import Denied

# Đoạn dài hơn thì cắt ở ranh khối chữ: đoạn quá dài làm câu trích khó đọc và véc-tơ của nó nhòe nghĩa.
MAX_PASSAGE_CHARS = 1500
MAX_LABEL_CHARS = 80
MAX_PASSAGES = 3000


def passages(blocks: list[Block]) -> list[dict]:
    """Đoạn dạng {id, label, text}, theo thứ tự trong văn bản; mã không trùng."""
    text = "\n\n".join(block.text for block in blocks)
    found = _legal(text) or _sections(blocks)
    if len(found) > MAX_PASSAGES:
        raise Denied(413, f"Văn bản tách ra hơn {MAX_PASSAGES} đoạn; chia thành nhiều tệp rồi tải lên.")
    return found


def _legal(text: str) -> list[dict]:
    try:
        splitter = importlib.import_module("knowledge_split")
    except ImportError as error:
        raise Denied(
            503,
            "Dịch vụ trợ lý thiếu bộ tách đoạn (scripts/knowledge_split.py); báo người vận hành chạy "
            "make up.",
        ) from error
    found = splitter.split(text)
    # Bộ tách cho mã theo số điều, khoản; văn bản đánh số sai (hai "Điều 5") vẫn không được ra mã trùng.
    ids = [passage["id"] for passage in found]
    if len(ids) != len(set(ids)):
        return []
    # Bộ tách dừng ở "Nơi nhận" và bỏ phụ lục, nên quyết định ban hành kèm quy chế chỉ còn vài điều của quyết
    # định. Khi phần tách được chưa tới nửa chữ của tệp thì tách theo tiêu đề, để không mất phần lớn văn bản.
    covered = sum(len(passage["text"]) for passage in found)
    return found if covered * 2 >= len("".join(text.split("\n\n"))) else []


def _sections(blocks: list[Block]) -> list[dict]:
    found: list[dict] = []
    heading, body = "", []

    def close() -> None:
        chunks = _chunks(body)
        for part, chunk in enumerate(chunks, start=1):
            number = len(found) + 1
            label = _label(heading) if heading else f"Đoạn {number}"
            if heading and len(chunks) > 1:
                label = f"{label}, phần {part}"
            found.append({"id": f"doan-{number}", "label": label, "text": chunk})

    for block in blocks:
        text = unicodedata.normalize("NFC", block.text).strip()
        if block.heading is not None:
            close()
            heading, body = text, []
        else:
            body.append(text)
    close()
    return found


def _chunks(lines: list[str]) -> list[str]:
    chunks, current = [], ""
    for line in lines:
        if current and len(current) + len(line) + 1 > MAX_PASSAGE_CHARS:
            chunks.append(current)
            current = ""
        current = f"{current}\n{line}" if current else line
    if current:
        chunks.append(current)
    return chunks


def _label(heading: str) -> str:
    flat = " ".join(heading.split())
    return flat if len(flat) <= MAX_LABEL_CHARS else flat[: MAX_LABEL_CHARS - 3].rstrip() + "..."
