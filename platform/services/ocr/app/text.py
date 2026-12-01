# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Dọn chữ Tesseract trả về trước khi lưu (ADR 0092). Trợ lý (platform/services/assistant) tách câu ở mỗi lần
# xuống dòng, mà Tesseract xuống dòng theo dòng in trên giấy: để nguyên thì một câu thành nhiều mảnh và câu
# trích nguyên văn không còn là câu. Vì vậy các dòng trong một đoạn được nối lại, đoạn cách nhau bằng một dòng
# trống. Chuẩn hóa NFC để câu hỏi gõ từ bàn phím khớp với chữ đã nhận dạng. Hàm thuần, không gọi gì bên ngoài.

import re
import unicodedata

_BLANK = re.compile(r"\n\s*\n")
_SPACES = re.compile(r"[ \t\r\v]+")


def tidy(raw: str) -> str:
    """Chữ của một trang: các đoạn cách nhau bằng một dòng trống, mỗi đoạn một dòng."""
    text = unicodedata.normalize("NFC", raw.replace("\f", "\n"))
    paragraphs = []
    for block in _BLANK.split(text):
        lines = [_SPACES.sub(" ", line).strip() for line in block.splitlines()]
        joined = _join([line for line in lines if line])
        if joined:
            paragraphs.append(joined)
    return "\n\n".join(paragraphs)


def _join(lines: list[str]) -> str:
    # Gạch nối ở cuối dòng là chữ bị ngắt khi in; nối lại không chèn khoảng trắng.
    out = ""
    for line in lines:
        if out.endswith("-") and line[:1].islower():
            out = out[:-1] + line
        else:
            out = f"{out} {line}" if out else line
    return out


def paragraphs(page: str) -> list[str]:
    """Các đoạn của một trang đã dọn bằng tidy()."""
    return [part for part in page.split("\n\n") if part.strip()]


def clip(pages: list[str], limit: int) -> tuple[list[str], bool]:
    """Giữ tổng số ký tự không quá `limit`; True khi đã cắt bớt."""
    kept, used = [], 0
    for page in pages:
        if used + len(page) > limit:
            kept.append(page[: max(limit - used, 0)])
            return kept, True
        kept.append(page)
        used += len(page)
    return kept, False
