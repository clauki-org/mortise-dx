# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Gọi động cơ nhận dạng chữ (ADR 0092): Tesseract với dữ liệu tiếng Việt cho ảnh, và pdftoppm (Poppler) để
# chuyển từng trang PDF thành ảnh trước khi nhận dạng. Cả hai là chương trình riêng chạy bằng subprocess,
# không qua shell, có thời gian chờ; nội dung tệp chỉ nằm trong thư mục tạm của tiến trình, không gửi đi đâu.
# Chỉ module này biết lệnh của hai chương trình đó.

import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


class EngineError(Exception):
    """Không nhận dạng được tệp; lý do viết cho người dùng đọc."""


# Kiểu nội dung lúc tải lên do trình duyệt khai, nên chỉ dùng để chọn tệp đưa vào hàng chờ; loại tệp thật đọc
# từ các byte đầu (kind). Kiểu khai là ảnh mà nội dung là thứ khác thì bỏ qua, không đưa cho Tesseract.
CONTENT_TYPES = (
    "application/pdf",
    "image/png",
    "image/jpeg",
    "image/tiff",
    "image/bmp",
    "image/gif",
    "image/webp",
)
_SIGNATURES = (
    (b"%PDF-", "pdf"),
    (b"\x89PNG\r\n\x1a\n", "image"),
    (b"\xff\xd8\xff", "image"),
    (b"II*\x00", "image"),
    (b"MM\x00*", "image"),
    (b"BM", "image"),
    (b"GIF87a", "image"),
    (b"GIF89a", "image"),
)
_PAGES = re.compile(r"^Pages:\s+(\d+)\s*$", re.MULTILINE)


def kind(head: bytes) -> str | None:
    """`pdf`, `image`, hay None khi các byte đầu không phải loại tệp nhận dạng được."""
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image"
    return next((found for signature, found in _SIGNATURES if head.startswith(signature)), None)


@dataclass(frozen=True)
class Options:
    lang: str
    timeout: float
    max_pages: int
    dpi: int


@dataclass(frozen=True)
class Result:
    pages: list[str]
    # Số trang của PDF khi nhiều hơn max_pages: chỉ max_pages trang đầu được nhận dạng.
    total_pages: int | None = None


def _run(command: list[str], timeout: float) -> str:
    try:
        done = subprocess.run(  # noqa: S603
            command, capture_output=True, text=True, timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as error:
        raise EngineError(
            f"Nhận dạng quá {timeout:g} giây nên dừng; tệp có thể quá lớn hay quá nhiều trang."
        ) from error
    except OSError as error:
        raise EngineError(
            f"Không chạy được {command[0]}; báo người vận hành kiểm tra dịch vụ ocr."
        ) from error
    if done.returncode != 0:
        detail = done.stderr.strip().splitlines()[-1:] or ["không rõ lý do"]
        raise EngineError(f"{command[0]} không đọc được tệp ({detail[0][:200]}).")
    return done.stdout


def _tesseract(image: Path, options: Options) -> list[str]:
    # stdout: chữ in ra luồng ra; ảnh TIFF nhiều trang thì mỗi trang kết thúc bằng ký tự sang trang (\f).
    out = _run(["tesseract", str(image), "stdout", "-l", options.lang], options.timeout)
    pages = out.split("\f")
    return pages[:-1] if len(pages) > 1 and not pages[-1].strip() else pages


def _pdf_pages(pdf: Path, options: Options) -> int:
    found = _PAGES.search(_run(["pdfinfo", str(pdf)], options.timeout))
    if not found:
        raise EngineError("Không đọc được số trang của PDF.")
    return int(found.group(1))


def recognize(data: bytes, found: str, options: Options) -> Result:
    """Chữ của từng trang theo thứ tự; `found` là kết quả của kind()."""
    with tempfile.TemporaryDirectory(prefix="ocr-") as work:
        folder = Path(work)
        if found == "image":
            source = folder / "input"
            source.write_bytes(data)
            return Result(_tesseract(source, options))
        source = folder / "input.pdf"
        source.write_bytes(data)
        total = _pdf_pages(source, options)
        last = min(total, options.max_pages)
        # Ảnh xám đủ cho chữ in và nhỏ hơn ảnh màu ba lần; mỗi trang một tệp page-<số>.pgm.
        _run(
            [
                "pdftoppm",
                "-r",
                str(options.dpi),
                "-gray",
                "-f",
                "1",
                "-l",
                str(last),
                str(source),
                str(folder / "page"),
            ],
            options.timeout,
        )
        images = sorted(folder.glob("page-*.pgm"), key=lambda path: int(path.stem.rsplit("-", 1)[1]))
        pages = [text for image in images for text in _tesseract(image, options)]
        return Result(pages, total if total > last else None)


def version() -> str:
    """Tên và bản của động cơ, ghi kèm chữ đã nhận dạng để biết chữ đến từ đâu."""
    try:
        first = _run(["tesseract", "--version"], 10).splitlines()
    except EngineError:
        return "tesseract"
    return first[0].strip() if first else "tesseract"
