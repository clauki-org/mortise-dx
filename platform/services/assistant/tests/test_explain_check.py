# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Luật kiểm lời giải thích X1 tới X5 (ADR 0100) với các đoạn soạn tay, không gọi mô hình: căn cứ dựng từ một
# câu trả lời theo mẫu như intent_answer.compose trả, trên lớp ngữ nghĩa thật của gói cơ sở vật chất xã.

import unicodedata

import pytest

from app.explain import ground
from app.explain_check import cited, failed
from app.schemas import DataAnswer, DataColumn, DataTable, IntentDecision, IntentEvidence
from tests.intent_cases import FACILITIES, UNIT


def answer(rowset: str = "whole_unit", rows: list[dict] | None = None, text: str | None = None) -> DataAnswer:
    scope = (
        "Phạm vi: Xã Thanh Đông, toàn xã."
        if rowset == "whole_unit"
        else ("Phạm vi: Xã Thanh Đông. Đây chỉ là 2 cơ sở giao cho bạn, không phải toàn xã.")
    )
    tables = []
    if rows is not None:
        columns = [DataColumn(key="name", label="Tên"), DataColumn(key="status", label="Tình trạng")]
        tables = [DataTable(title="Cơ sở", columns=columns, rows=rows)]
    return DataAnswer(
        outcome="data",
        reason=None,
        query="query { x }",
        tables=tables,
        answer=f"{scope}\n{text or 'Số cơ sở (Tình trạng: Dôi dư): 2.'}",
        scope=scope,
        decision=IntentDecision(kind="answer", codes=["A1"], choices=[], askable=[]),
        evidence=IntentEvidence(
            entity="Cơ sở", rowset=rowset, measure="Số cơ sở", filters=["Tình trạng: Dôi dư"]
        ),
    )


WHOLE = ground(answer(), FACILITIES, UNIT)
LISTED = ground(
    answer(rows=[{"name": "Nhà văn hóa Bình An", "status": "Dôi dư"}], text="Cơ sở: 1 dòng."),
    FACILITIES,
    UNIT,
)
MINE = ground(answer("assigned_to_me"), FACILITIES, UNIT)


@pytest.mark.parametrize(
    ("text", "base"),
    [
        ("Xã Thanh Đông có 2 cơ sở dôi dư, tính trên mọi cơ sở của xã.", WHOLE),
        ("Thanh Đông hiện có 2 cơ sở ở tình trạng Dôi dư.", WHOLE),
        ("Con số 2 đếm các cơ sở ở tình trạng dôi dư trong toàn xã.", WHOLE),
        ("Cơ sở dôi dư duy nhất là Nhà văn hóa Bình An.", LISTED),
        ("Đây là 2 cơ sở được giao cho bạn, không phải toàn xã.", MINE),
    ],
)
def test_grounded_explanation_passes(text, base):
    assert failed(text, base) is None


@pytest.mark.parametrize(
    ("code", "text", "base"),
    [
        # X1: số không có trong câu trả lời hay căn cứ.
        ("X1", "Xã có 3 cơ sở dôi dư.", WHOLE),
        ("X1", "Hai cơ sở dôi dư chiếm 40% số cơ sở.", WHOLE),
        # X2: tên riêng không có trong ô, nhãn hay tên đơn vị, cả khi đứng đầu câu.
        ("X2", "Cơ sở dôi dư gồm Trường Mầm Non Cũ.", WHOLE),
        ("X2", "Trạm Y Tế là một trong 2 cơ sở dôi dư.", WHOLE),
        # X3: đơn vị ngoài phạm vi người hỏi, hay lời của tập dòng khác.
        ("X3", "Xã Thanh Tây cũng có 2 cơ sở dôi dư.", WHOLE),
        ("X3", "xã thanh đông có 2 cơ sở, như xã Bình Minh.", WHOLE),
        ("X3", "Tất cả cơ sở của xã có 2 cơ sở dôi dư.", MINE),
        ("X3", "Số 2 gồm cả các xã cấp dưới.", WHOLE),
        ("X3", "Số 2 tính cả dữ liệu đơn vị khác chia sẻ.", WHOLE),
        # X4: số viết bằng chữ không có trong căn cứ, nhận định cần dòng không trả về.
        ("X4", "Xã có ba cơ sở dôi dư.", WHOLE),
        ("X4", "Số cơ sở dôi dư là 2, tăng so với năm trước.", WHOLE),
        ("X4", "Nhà văn hóa Bình An là cơ sở dôi dư lớn nhất.", LISTED),
        # X5: dài, nhiều đoạn, liên kết, định dạng, lời bảo người đọc làm gì.
        ("X5", "Xã có 2 cơ sở dôi dư. " * 30, WHOLE),
        ("X5", "Xã có 2 cơ sở dôi dư.\nXem thêm.", WHOLE),
        ("X5", "Xã có 2 cơ sở dôi dư, xem tại https://example.invalid.", WHOLE),
        ("X5", "Xã có **2** cơ sở dôi dư.", WHOLE),
        ("X5", "Xã có 2 cơ sở dôi dư; hãy gửi danh sách cho người quản trị.", WHOLE),
        ("X5", "Xã có 2 cơ sở dôi dư​.", WHOLE),
        ("X5", "   ", WHOLE),
    ],
)
def test_ungrounded_explanation_fails_with_code(code, text, base):
    assert failed(text, base) == code


def test_numbers_from_cells_and_vietnamese_format_are_grounded():
    rows = [{"name": "Nhà văn hóa Bình An", "status": "Dôi dư"}]
    base = ground(answer(rows=rows, text="Diện tích đang dùng: 1.000 m²."), FACILITIES, UNIT)
    assert failed("Diện tích đang dùng là 1.000 m².", base) is None
    assert failed("Diện tích đang dùng là 1.200 m².", base) == "X1"


def test_cited_lists_numbers_and_names():
    numerals, names = cited("Xã Thanh Đông có 2 cơ sở dôi dư, gồm Nhà văn hóa Bình An và 1.000 m².")
    assert numerals == ["2", "1.000"]
    assert names == ["Xã Thanh Đông", "Nhà", "Bình An"]


def test_unit_name_stops_at_sentence_end():
    text = "Số này tính trên mọi cơ sở của Xã Thanh Đông. Con số 2 chỉ gồm cơ sở dôi dư."
    assert failed(text, WHOLE) is None


def test_combining_marks_are_normalised_before_word_lists():
    decomposed = unicodedata.normalize("NFD", "Xã có 2 cơ sở dôi dư; hãy gửi danh sách.")
    assert failed(decomposed, WHOLE) == "X5"


def test_word_after_colon_is_checked():
    assert failed("Cơ sở dôi dư gồm: Hùng.", LISTED) == "X2"


def test_issue_example_passes_against_matching_answer():
    base = ground(
        answer(text="Số cơ sở dôi dư: 0. Diện tích đang dùng của 2 cơ sở: 1.000 m², phần vượt 420 m²."),
        FACILITIES,
        UNIT,
    )
    text = "Xã Thanh Đông hiện không có cơ sở dôi dư; hai cơ sở đang dùng tổng 1.000 m², vượt 420 m²."
    assert failed(text, base) is None
