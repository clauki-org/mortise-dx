# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Chạy Tesseract thật trên ảnh chữ tiếng Việt vẽ ngay trong bài kiểm bằng `text2image` (đi kèm Tesseract), và
# trên một PDF chỉ có ảnh dựng từ ảnh đó, để không phải commit tệp nhị phân. Máy thiếu Tesseract, dữ liệu
# `vie`, Poppler hay phông Liberation thì bỏ qua; image của dịch vụ có đủ (Dockerfile), CI cài các gói đó
# trước `make test`.

import shutil
import subprocess
from pathlib import Path

import pytest

from app import engine

SENTENCE = "Quyết định phân cấp quản lý chợ cho xã."
FONTS = Path("/usr/share/fonts")


def _ready() -> bool:
    if not all(shutil.which(tool) for tool in ("tesseract", "text2image", "pdftoppm", "pdfinfo")):
        return False
    langs = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True, check=False).stdout
    return "vie" in langs.split() and any(FONTS.rglob("LiberationSans-Regular.ttf"))


pytestmark = pytest.mark.skipif(
    not _ready(), reason="thiếu tesseract, dữ liệu vie, poppler hay phông Liberation"
)
OPTIONS = engine.Options(lang="vie", timeout=60, max_pages=2, dpi=200)


@pytest.fixture
def scan(tmp_path: Path) -> Path:
    (tmp_path / "text.txt").write_text(SENTENCE + "\n", encoding="utf-8")
    subprocess.run(
        [
            "text2image",
            "--text=text.txt",
            "--outputbase=scan",
            "--font=Liberation Sans",
            f"--fonts_dir={FONTS}",
            "--ptsize=14",
        ],
        cwd=tmp_path,
        capture_output=True,
        check=True,
    )
    return tmp_path / "scan.tif"


def test_image_text_is_recognized(scan: Path):
    data = scan.read_bytes()
    assert engine.kind(data[:16]) == "image"
    result = engine.recognize(data, "image", OPTIONS)
    assert SENTENCE in " ".join(result.pages)
    assert result.total_pages is None


def test_scanned_pdf_pages_are_limited(scan: Path, tmp_path: Path):
    from PIL import Image

    pdf = tmp_path / "scan.pdf"
    with Image.open(scan) as page:
        page.convert("L").save(pdf, save_all=True, append_images=[page.convert("L")] * 2, resolution=200)
    data = pdf.read_bytes()
    assert engine.kind(data[:16]) == "pdf"
    result = engine.recognize(data, "pdf", OPTIONS)
    assert len(result.pages) == 2
    assert all(SENTENCE in page for page in result.pages)
    assert result.total_pages == 3


def test_broken_pdf_reports_reason():
    with pytest.raises(engine.EngineError):
        engine.recognize(b"%PDF-1.4 broken", "pdf", OPTIONS)
