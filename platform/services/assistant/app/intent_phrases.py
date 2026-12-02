# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Cách hỏi mà bộ luật của trợ lý hỏi dữ liệu theo ý định (ADR 0084, bổ sung 2026-12-02) chưa trả được, đọc từ
# chữ của câu hỏi: một khoảng thời gian ý định không mang, và xếp hạng. Mô hình hay bỏ "Quý trước", "lớn nhất"
# khỏi ý định, rồi câu trả lời là số của mọi thời điểm hay tổng của mọi dòng, không dòng nào nói khác đi.
# intent_rules.py gọi `unsupported` sau U1, U2 (câu ngoài phạm vi vẫn là K2) và trả K3 với mã V2.

import re
import unicodedata

# Đọc trên chữ thường còn dấu, không qua fold(): bỏ dấu thì "năm" trùng "Nam" (Xã Thanh Nam), "sáu" trùng
# "sau", và "Xã Thanh Nam trước đây" thành một khoảng thời gian. "trước" đứng một mình không tính.
_TIME = re.compile(r"\b(quý|tháng|năm|tuần)\s+(\d+|trước|này|ngoái|sau)\b|\b(đầu|cuối)\s+năm\b")
# Xếp hạng, so nhất. "so với" không thuộc đây: "vượt bao nhiêu so với định mức" là câu hỏi một con số.
_RANKING = re.compile(r"\b(lớn|nhỏ|nhiều|ít|cao|thấp)\s+nhất\b|\bxếp\s+hạng\b|\btop\b")


def _text(question: str) -> str:
    return unicodedata.normalize("NFC", question).lower()


def asks_time(question: str) -> bool:
    return _TIME.search(_text(question)) is not None


def ranks(question: str) -> bool:
    return _RANKING.search(_text(question)) is not None


def unsupported(question: str, has_time: bool) -> bool:
    """Câu hỏi nêu thời gian mà ý định không có trường thời gian, hay hỏi xếp hạng."""
    return (asks_time(question) and not has_time) or ranks(question)
