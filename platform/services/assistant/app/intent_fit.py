# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đặt một ý định (đã qua schema) lên một thực thể của lớp ngữ nghĩa (ADR 0084, luật V2): số đo, chiều, giá trị
# và trường thời gian phải thuộc đúng thực thể đó. Giá trị của chiều có liệt kê được đổi sang mã đã khai;
# chiều tên đơn vị (`match: unit`) chỉ nhận tên mà người hỏi đọc được (luật U1). Mọi chỗ không khớp là nghi
# ngờ, và nghi ngờ thì từ chối: không đoán giá trị gần nhất. intent_rules.py gọi hàm ở đây cho thực thể mô
# hình chọn, và cho thực thể khác cùng số đo khi xét luật A2.

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from .semantic_layer import Dimension, Entity, Measure


class Misfit(Exception):
    """Ý định không đặt được lên thực thể (luật V2)."""


class UnitDoubt(Exception):
    """Ý định lọc theo một tên đơn vị người hỏi không đọc được (luật U1)."""


@dataclass(frozen=True)
class Filter:
    dimension: Dimension
    value: str
    label: str


@dataclass(frozen=True)
class Span:
    field: str
    column: str
    label: str
    start: str | None
    end: str | None


@dataclass(frozen=True)
class Fitted:
    entity: Entity
    form: str
    measure: Measure | None
    filters: tuple[Filter, ...]
    time: Span | None


def fold(text: str) -> str:
    """So tên theo ADR 0084: bỏ phần trong ngoặc, bỏ dấu (cả "đ"), chữ thường, gộp khoảng trắng."""
    text = re.sub(r"\([^)]*\)", " ", text).replace("đ", "d").replace("Đ", "D")
    bare = "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
    return " ".join(bare.lower().split())


def _clean(value: str) -> str:
    # Giá trị đi vào câu GraphQL dưới dạng chuỗi; ký tự điều khiển hay vô hình làm guard từ chối câu đã dựng,
    # nên chặn từ đây như một nghi ngờ.
    text = value.strip()
    if not text or any(unicodedata.category(c) in {"Cc", "Cf", "Zl", "Zp"} for c in text):
        raise Misfit("giá trị lọc trống hay có ký tự điều khiển")
    return text


def _value(dimension: Dimension, raw: str, canonical: Callable[[str], str | None]) -> Filter:
    text = _clean(raw)
    if dimension.values:
        wanted = fold(text)
        for value in dimension.values:
            if wanted in {fold(value.value), fold(value.label), *(fold(s) for s in value.synonyms)}:
                return Filter(dimension, value.value, value.label)
        raise Misfit(f"giá trị không có trong chiều {dimension.id}")
    if dimension.match == "unit":
        name = canonical(text)
        if name is None:
            raise UnitDoubt(text)
        return Filter(dimension, name, name)
    return Filter(dimension, text, text)


def _day(text: str | None) -> str | None:
    if text is None:
        return None
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError as error:
        raise Misfit("ngày không đúng dạng YYYY-MM-DD") from error


def _time(entity: Entity, raw: dict) -> Span | None:
    field, start, end = raw.get("field"), _day(raw.get("from")), _day(raw.get("to"))
    if field is None:
        if start or end:
            raise Misfit("có khoảng thời gian mà không có trường thời gian")
        return None
    found = next((t for t in entity.time_fields if t.id == field), None)
    if found is None or (start is None and end is None) or (start and end and start > end):
        raise Misfit("trường thời gian hay khoảng thời gian không hợp lệ")
    return Span(found.id, found.column, found.label, start, end)


def fit(
    entity: Entity,
    form: str,
    measure: str | None,
    filters: list,
    time: dict,
    canonical: Callable[[str], str | None],
) -> Fitted:
    if form == "list" and entity.aggregate_only:
        raise Misfit("thực thể chỉ trả số")
    chosen = next((m for m in entity.measures if m.id == measure), None)
    if (measure is not None and chosen is None) or (form == "value" and chosen is None):
        raise Misfit("số đo không thuộc thực thể")
    dimensions = {d.id: d for d in entity.dimensions}
    ids = [f["dimension"] for f in filters]
    if len(set(ids)) != len(ids) or not set(ids) <= dimensions.keys():
        raise Misfit("chiều lọc trùng hay không thuộc thực thể")
    fitted = tuple(_value(dimensions[f["dimension"]], f["value"], canonical) for f in filters)
    return Fitted(entity, form, chosen, fitted, _time(entity, time))
