# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm phần thuần của logo công khai (ADR 0108): tên đường dẫn và chữ ký ảnh.

import pytest

from app.brand_logo import parse, sniff

FILE_ID = "0b5c3a52-8f43-4f5e-9d0c-3c2a1f7e9b10"


def test_ten_logo_tai_len_cho_id_va_kieu():
    assert parse(f"org-logo-{FILE_ID}.png") == (FILE_ID, "image/png")
    assert parse(f"org-logo-{FILE_ID}.webp") == (FILE_ID, "image/webp")


@pytest.mark.parametrize(
    "name",
    [
        f"org-logo-{FILE_ID}.svg",
        f"org-logo-{FILE_ID}.png.html",
        "logo.png",
        f"org-logo-{FILE_ID.upper()}.png",
        "",
    ],
)
def test_ten_khac_khong_phai_logo(name):
    assert parse(name) is None


def test_chi_nhan_chu_ky_png_va_webp():
    assert sniff(b"\x89PNG\r\n\x1a\n....") == "image/png"
    assert sniff(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "image/webp"
    assert sniff(b"<svg xmlns='http://www.w3.org/2000/svg'>") is None
    assert sniff(b"<html><script>") is None
    assert sniff(b"RIFF") is None
