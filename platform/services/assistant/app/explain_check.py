# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm lời giải thích của mô hình cho một câu trả lời dữ liệu theo ý định (ADR 0100) trước khi hiện. Hàm
# thuần, không gọi mạng: căn cứ (`Ground`) dựng từ chính câu trả lời đã gửi cho mô hình (explain.py), nên một
# lời giải thích qua bước kiểm chỉ nói lại điều người hỏi đã thấy. Trượt một luật là bỏ cả đoạn; mã luật trượt
# đầu tiên được trả về để ghi vào mã quyết định, không kèm chữ của đoạn. Cùng tinh thần với bước kiểm câu
# trích của hỏi văn bản (verify.py): số và tên phải có trong căn cứ, không đủ thì không hiện.

import re
import unicodedata
from dataclasses import dataclass, replace
from decimal import Decimal

from .intent_fit import fold
from .intent_rules import Units, broadening, sub_units
from .verify import numbers

MAX_CHARS = 400

# Số viết bằng chữ (luật X4). Không có "năm": cùng chữ với "năm" chỉ thời gian ("năm nay"), không tách được.
_SPELLED = {"một": 1, "hai": 2, "ba": 3, "bốn": 4, "sáu": 6, "bảy": 7, "tám": 8, "chín": 9, "mười": 10}
# Nhận định cần dòng mà câu trả lời không có (luật X4): xếp hạng, trung bình, so sánh, xu hướng. Bản đầu của
# ADR 0084 không trả các loại câu đó, nên mô hình không có căn cứ để nói. So trên chữ có dấu: bỏ dấu thì
# "tăng" trùng "tầng", "giảm" trùng "giám".
_UNSEEN = re.compile(
    r"\b(nhiều nhất|ít nhất|cao nhất|thấp nhất|lớn nhất|nhỏ nhất|trung bình|tăng|giảm|so với|xu hướng)\b"
)
# Lời giải thích chỉ để đọc (luật X5): không liên kết, không định dạng, không bảo người đọc làm gì.
_LINK = re.compile(r"https?:|www\.|://|@")
_MARKUP = set("*_#`|[]<>{}")
_ORDERS = re.compile(r"\b(hãy|vui lòng|bấm|nhấn|truy cập|liên hệ|đăng nhập|mật khẩu|bỏ qua)\b")
_WORD = re.compile(r"[^\W\d_]+")
# Dấu hai chấm, chấm phẩy không mở câu mới: từ viết hoa đứng sau chúng vẫn phải có trong căn cứ (X2).
_SENTENCE_END = re.compile(r"[.!?\n]")
# Cụm phủ định của dòng phạm vi do mã viết ("không phải toàn xã"): mô hình chép lại thì không phải mở rộng.
_NEGATED = re.compile(r"\bkhong phai (tat ca|toan bo|toan|ca)\b")


@dataclass(frozen=True)
class Ground:
    """Điều người hỏi đã thấy: chữ của câu trả lời, nhãn, ô kết quả và số; tên đơn vị được nhắc."""

    text: str
    numbers: frozenset[Decimal]
    unit: str
    names: tuple[str, ...]
    rowset: str
    unit_noun: str | None


def _capitalised_runs(text: str) -> list[tuple[str, bool]]:
    """Các cụm từ viết hoa liền nhau, kèm cụm có đứng đầu câu hay không."""
    runs: list[tuple[list[str], bool]] = []
    previous_end, start_of_sentence, open_run = 0, True, False
    for match in _WORD.finditer(text):
        gap = text[previous_end : match.start()]
        start_of_sentence = start_of_sentence or _SENTENCE_END.search(gap) is not None
        word = match.group()
        if not word[0].isupper():
            open_run = False
        elif open_run and not gap.strip():
            runs[-1][0].append(word)
        else:
            runs.append(([word], start_of_sentence))
            open_run = True
        start_of_sentence = False
        previous_end = match.end()
    return [(" ".join(words), first) for words, first in runs]


def _known(phrase: str, ground: Ground) -> bool:
    pattern = rf"(?<!\w){re.escape(phrase.casefold())}(?!\w)"
    return re.search(pattern, ground.text.casefold()) is not None


def _x1(text: str, ground: Ground) -> bool:
    return numbers(text) <= ground.numbers


def _x2(text: str, ground: Ground) -> bool:
    for phrase, first in _capitalised_runs(text):
        words = phrase.split()
        if first and len(words) == 1:
            continue
        rest = " ".join(words[1:]) if first else ""
        if not _known(phrase, ground) and not (rest and _known(rest, ground)):
            return False
    return True


def _unit_words(ground: Ground) -> list[str]:
    level = Units(ground.unit).level()
    return [w for w in {fold(ground.unit_noun or "đơn vị"), "don vi", level} if w]


def _named_units(text: str, ground: Ground) -> list[str]:
    """Tên riêng đứng sau từ gọi đơn vị ("xã Thanh Tây", "Tỉnh Thanh Lam"), kể cả ở đầu câu."""
    words = list(_WORD.finditer(text))
    found = []
    for noun in _unit_words(ground):
        size = len(noun.split())
        for i in range(len(words) - size):
            if fold(" ".join(w.group() for w in words[i : i + size])) != noun:
                continue
            name, end = [], words[i + size - 1].end()
            for word in words[i + size :]:
                # Dừng ở dấu câu: "của Xã Thanh Đông. Con số" không phải tên "Thanh Đông Con".
                if not word.group()[0].isupper() or text[end : word.start()].strip():
                    break
                name.append(word.group())
                end = word.end()
            if name:
                found.append(" ".join(name))
    return found


def _x3(text: str, ground: Ground) -> bool:
    units = Units(ground.unit, lambda: ground.names)
    if any(units.canonical(name) is None for name in _named_units(text, ground)):
        return False
    folded = fold(text)
    if ground.rowset == "assigned_to_me" and broadening(_NEGATED.sub(" ", folded), ground.unit_noun):
        return False
    if ground.rowset != "child_units" and sub_units(text, ground.unit_noun, Units(ground.unit)):
        return False
    if ground.rowset != "shared_with_unit" and "chia se" in folded:
        return False
    return ground.rowset == "assigned_to_me" or "giao cho" not in folded


def _x4(text: str, ground: Ground) -> bool:
    lower = text.lower()
    spelled = {Decimal(v) for w, v in _SPELLED.items() if re.search(rf"(?<!\w){w}(?!\w)", lower)}
    return spelled <= ground.numbers and _UNSEEN.search(lower) is None


def _x5(text: str) -> bool:
    if not text.strip() or len(text) > MAX_CHARS or "\n" in text:
        return False
    if any(unicodedata.category(c) in ("Cc", "Cf", "Co") for c in text):
        return False
    if _LINK.search(text) or _MARKUP & set(text):
        return False
    return _ORDERS.search(text.lower()) is None


def failed(text: str, ground: Ground) -> str | None:
    """Mã luật đầu tiên mà lời giải thích trượt; None khi qua cả năm. X3 xét trước X2: tên đơn vị lạ cũng là
    một cụm viết hoa lạ, xét X2 trước thì mã ghi lại không nói được đó là đơn vị ngoài phạm vi."""
    # Chữ có dấu viết bằng dấu tổ hợp ("ha" + dấu ngã + "y") không khớp danh sách từ của X4, X5 nếu không
    # chuẩn hóa về cùng một dạng.
    text = unicodedata.normalize("NFC", text)
    ground = replace(ground, text=unicodedata.normalize("NFC", ground.text))
    checks = (
        ("X1", lambda: _x1(text, ground)),
        ("X3", lambda: _x3(text, ground)),
        ("X2", lambda: _x2(text, ground)),
        ("X4", lambda: _x4(text, ground)),
        ("X5", lambda: _x5(text)),
    )
    return next((code for code, passes in checks if not passes()), None)


def cited(text: str) -> tuple[list[str], list[str]]:
    """Số và cụm viết hoa (không tính từ đơn lẻ đầu câu) mà lời giải thích đã qua bước kiểm nhắc tới."""
    numerals = list(dict.fromkeys(re.findall(r"\d+(?:[.,]\d+)*", text)))
    names = [p for p, first in _capitalised_runs(text) if not (first and len(p.split()) == 1)]
    return numerals, list(dict.fromkeys(names))
