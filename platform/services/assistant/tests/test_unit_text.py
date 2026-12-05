# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đọc và tách tệp Word của đơn vị (ADR 0118): văn bản theo điều, khoản ra mã và nhãn như văn bản của gói, kể
# cả khi số khoản là số tự động của Word; văn bản không theo điều, khoản tách theo tiêu đề và giữ bảng; tệp
# không phải .docx thường (macro, ActiveX, .doc cũ, DOCTYPE, ZIP lạ) bị từ chối theo nội dung, không theo đuôi
# tệp.

import io
import zipfile

import pytest

from app import docx_text, unit_split
from tests.docx_files import MACRO, docx, legal, paragraph, plan


def test_legal_document_splits_by_article_and_clause():
    found = unit_split.passages(docx_text.read(legal()))
    assert [(p["id"], p["label"]) for p in found] == [
        ("art-1", "Điều 1"),
        ("art-2-cl-1", "Điều 2 khoản 1"),
        ("art-2-cl-2", "Điều 2 khoản 2"),
        ("art-3", "Điều 3"),
    ]
    assert found[1]["text"] == "Buổi sáng bắt đầu lúc 7 giờ 30."


def test_other_documents_split_by_heading_and_keep_tables():
    found = unit_split.passages(docx_text.read(plan()))
    assert [(p["id"], p["label"]) for p in found] == [("doan-1", "Mục tiêu"), ("doan-2", "Lịch triển khai")]
    assert found[1]["text"] == "Thôn | Tháng\nThôn Đông | Tháng 3"


def test_text_without_headings_is_cut_by_length():
    body = "".join(paragraph(f"Câu thứ {n} " + "chữ " * 60) for n in range(20))
    found = unit_split.passages(docx_text.read(docx(body)))
    assert len(found) > 1
    assert all(len(p["text"]) <= unit_split.MAX_PASSAGE_CHARS for p in found)
    assert found[0]["label"] == "Đoạn 1"


def test_decision_with_attached_rules_is_not_cut_at_the_signature():
    # Quyết định ba điều rồi quy chế dài ban hành kèm: bộ tách theo điều dừng ở "Nơi nhận", nên tách theo
    # đoạn.
    body = (
        paragraph("Điều 1. Ban hành kèm theo Quyết định này Quy chế.")
        + paragraph("Điều 2. Quyết định có hiệu lực từ ngày ký.")
        + paragraph("Nơi nhận:")
        + "".join(paragraph("Nội dung quy chế " + "chữ " * 80) for _ in range(5))
    )
    found = unit_split.passages(docx_text.read(docx(body)))
    assert found[0]["id"] == "doan-1"
    assert "Nội dung quy chế" in "".join(p["text"] for p in found)


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 100, "Word cũ"),
        (b"%PDF-1.7 not a word file", "không phải văn bản Word"),
        (docx(paragraph("x"), main_type=MACRO), "macro"),
        (docx(paragraph("x"), extra={"word/vbaProject.bin": b"\0"}), "macro"),
        (docx(paragraph("x"), extra={"word/activeX/activeX1.xml": b"<x/>"}), "ActiveX"),
        (docx(paragraph("x"), extra={"word/embeddings/oleObject1.bin": b"\0"}), "đối tượng nhúng"),
    ],
)
def test_rejected_by_content(content, reason):
    with pytest.raises(docx_text.Rejected, match=reason):
        docx_text.read(content)


def test_doctype_is_rejected_before_parsing():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as package:
        package.writestr(
            "[Content_Types].xml",
            '<!DOCTYPE x [<!ENTITY a "aaaa">]><Types xmlns="http://schemas.openxmlformats.org/package/2006/'
            'content-types"/>',
        )
        package.writestr("word/document.xml", "<x/>")
    with pytest.raises(docx_text.Rejected, match="XML lạ"):
        docx_text.read(buffer.getvalue())


def test_zip_bomb_is_rejected_by_declared_size(monkeypatch):
    monkeypatch.setattr(docx_text, "MAX_UNPACKED_BYTES", 1000)
    with pytest.raises(docx_text.Rejected, match="quá lớn"):
        docx_text.read(docx(paragraph("chữ " * 1000)))
