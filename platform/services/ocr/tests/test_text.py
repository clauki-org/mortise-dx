# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm cách dọn chữ trước khi lưu: dòng in trong một đoạn được nối lại (trợ lý tách câu ở mỗi lần xuống dòng),
# chữ chuẩn hóa NFC, và giới hạn số ký tự.

import unicodedata

from app import text


def test_lines_of_a_paragraph_are_joined_and_paragraphs_kept():
    raw = "Điều 1. Giao Ủy ban\nnhân dân xã thực hiện.\n\n  Điều 2.   Hiệu lực\n\n\n\f"
    assert text.tidy(raw) == "Điều 1. Giao Ủy ban nhân dân xã thực hiện.\n\nĐiều 2. Hiệu lực"
    assert text.paragraphs(text.tidy(raw)) == [
        "Điều 1. Giao Ủy ban nhân dân xã thực hiện.",
        "Điều 2. Hiệu lực",
    ]


def test_hyphenated_line_break_is_rejoined():
    assert text.tidy("quản lý hành chính-\nchính\nsự") == "quản lý hành chínhchính sự"
    assert text.tidy("Mục A-\nB") == "Mục A- B"


def test_text_is_nfc():
    decomposed = unicodedata.normalize("NFD", "Quyết định")
    assert text.tidy(decomposed) == "Quyết định"
    assert unicodedata.is_normalized("NFC", text.tidy(decomposed))


def test_clip_keeps_whole_pages_until_the_limit():
    assert text.clip(["abc", "de"], 10) == (["abc", "de"], False)
    assert text.clip(["abc", "defg"], 5) == (["abc", "de"], True)
    assert text.clip(["abcdef"], 3) == (["abc"], True)
