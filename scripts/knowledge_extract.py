# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Lấy chữ từ bản gốc đã tải cho scripts/knowledge-fetch.py (ADR 0082): PDF có lớp chữ qua pdftotext, PDF quét
# qua pdftoppm và tesseract tiếng Việt, trang HTML bằng html.parser của Python. Ba công cụ PDF là công cụ của
# hệ thống, không cài qua uv, nên kiểm có sẵn trước và chỉ cách cài.

import shutil
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path

# Bản quét có chữ ký số thường vẫn có vài chữ của dấu ký trên mỗi trang; trang ít chữ hơn ngưỡng này coi là
# ảnh.
MIN_CHARS_PER_PAGE = 200
TOOL_TIMEOUT_SECONDS = 600
INSTALL = (
    "Cài bằng: sudo apt install poppler-utils tesseract-ocr tesseract-ocr-vie "
    "(macOS: brew install poppler tesseract tesseract-lang)."
)


def _require(*tools: str) -> None:
    missing = [tool for tool in tools if shutil.which(tool) is None]
    if missing:
        raise SystemExit(f"Thiếu công cụ {', '.join(missing)}. {INSTALL}")


def _run(command: list[str]) -> str:
    try:
        result = subprocess.run(  # noqa: S603
            command, capture_output=True, text=True, check=True, timeout=TOOL_TIMEOUT_SECONDS
        )
    except subprocess.CalledProcessError as error:
        raise SystemExit(f"{command[0]} lỗi: {error.stderr.strip() or error}") from error
    except subprocess.TimeoutExpired as error:
        raise SystemExit(f"{command[0]} chạy quá {TOOL_TIMEOUT_SECONDS} giây.") from error
    return result.stdout


def has_text_layer(text: str) -> bool:
    """Quá nửa số trang có đủ chữ thì coi là có lớp chữ."""
    pages = text.split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    full = [page for page in pages if len("".join(page.split())) >= MIN_CHARS_PER_PAGE]
    return bool(pages) and len(full) * 2 > len(pages)


def _ocr(pdf: Path, work: Path) -> str:
    _require("pdftoppm", "tesseract")
    if "vie" not in _run(["tesseract", "--list-langs"]).split():
        raise SystemExit(f"tesseract chưa có dữ liệu tiếng Việt (vie). {INSTALL}")
    _run(["pdftoppm", "-r", "300", "-png", str(pdf), str(work / "page")])
    pages = sorted(work.glob("page-*.png"))
    return "\f".join(_run(["tesseract", str(page), "-", "-l", "vie"]) for page in pages)


def from_pdf(content: bytes) -> tuple[str, bool]:
    """(chữ, có phải OCR không)."""
    _require("pdftotext")
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        pdf = work / "source.pdf"
        pdf.write_bytes(content)
        text = _run(["pdftotext", "-layout", str(pdf), "-"])
        if has_text_layer(text):
            return text, False
        return _ocr(pdf, work), True


class _Text(HTMLParser):
    # Thẻ không phải nội dung văn bản; chữ trong đó (menu, mã script) nếu giữ sẽ lẫn vào đoạn đầu và đoạn
    # cuối.
    SKIP = {"script", "style", "noscript", "head", "nav", "header", "footer", "form", "button", "select"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "article"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skipping = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skipping += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skipping:
            self.skipping -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def from_html(content: bytes, charset: str | None) -> str:
    """Chữ của trang; dòng trống giữa các khối. Phần trước "Điều 1" và sau phần ký do bộ tách bỏ."""
    parser = _Text()
    parser.feed(content.decode(charset or "utf-8", errors="replace"))
    return "".join(parser.parts)
