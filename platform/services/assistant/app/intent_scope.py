# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Luật U2 của trợ lý hỏi dữ liệu theo ý định (ADR 0084, bổ sung 2026-12-02): đọc lại chữ của câu hỏi để tìm
# đơn vị mà ý định bỏ sót. Mô hình có thể để trống `units` hay chọn thực thể không có chiều tên đơn vị; khi đó
# U1 không thấy gì để từ chối và câu trả lời là số của chính đơn vị người hỏi, không có dòng nào nói khác đi.
# Hai loại chữ được tìm: tên một đơn vị người hỏi đọc được ở chiều `match: unit` (tên lấy lúc chạy, không viết
# sẵn), và cụm chỉ phạm vi rộng hơn ("toàn tỉnh", "cả nước"). intent_rules.py gọi `check` sau U1, trước R1.
# Hàm thuần: tên đơn vị đến từ `Units`, như U1.

import re
from collections.abc import Callable
from dataclasses import dataclass

from .intent_fit import Fitted, fold
from .semantic_layer import Entity, Package

# Cụm phạm vi rộng, đã bỏ dấu. Từ cấp ("tinh", "huyen") chỉ tính khi đi sau "toàn", "cả", "trong" và khác từ
# đầu tên đơn vị người hỏi: "toàn tỉnh" của người ở tỉnh là đơn vị của họ (luật W2 xét), "Tỉnh Thanh Lam" là
# một tên.
_LEVELS = ("tinh", "huyen", "thanh pho")
_COUNTRY = r"(ca|toan|trong) nuoc|toan quoc"


# Nút của lời hỏi lại U2: thực thể cần đổi sang (None là giữ thực thể đã chọn) và tên đơn vị.
Offer = tuple[str | None, str]


@dataclass(frozen=True)
class Mention:
    kind: str  # "wider": phạm vi rộng hơn đơn vị người hỏi; "unit": tên đơn vị người hỏi đọc được
    names: tuple[str, ...] = ()


def _without_own(text: str, own: str) -> str:
    # Tên đơn vị của chính người hỏi, cả khi gõ đủ phần trong ngoặc, không phải cụm phạm vi rộng hay tên lạ.
    words = fold(own).split()
    for name in {" ".join(words), " ".join(words[1:])} - {""}:
        text = re.sub(rf"\b{re.escape(name)}\b", " ", text)
    return text


def _wider(text: str, level: str, unit_noun: str | None) -> bool:
    levels = [w for w in _LEVELS if w not in {level, fold(unit_noun or "")}]
    pattern = rf"\b((toan|ca|trong) ({'|'.join(levels)})|{_COUNTRY})\b"
    return re.search(pattern, text) is not None


def _named(text: str, readable: tuple[str, ...], own: str) -> tuple[str, ...]:
    found = []
    for name in readable:
        words = fold(name).split()
        if name == own or not words:
            continue
        # Tên có hay không có từ đầu ("Xã Thanh Nam", "Thanh Nam"), như U1 so tên.
        forms = {" ".join(words), " ".join(words[1:])} - {""}
        if any(re.search(rf"\b{re.escape(form)}\b", text) for form in forms):
            found.append(name)
    return tuple(found)


def mention(
    question: str, own: str, level: str, unit_noun: str | None, readable: tuple[str, ...]
) -> Mention | None:
    text = _without_own(fold(question), own)
    if _wider(text, level, unit_noun):
        return Mention("wider")
    names = _named(text, readable, own)
    return Mention("unit", names) if names else None


def reflected(fitted: Fitted, intent_units: list[str], canonical: Callable[[str], str | None]) -> set[str]:
    """Tên đơn vị mà ý định đã mang: ở `units` hay ở điều kiện lọc của chiều tên đơn vị."""
    found = {name for raw in intent_units if (name := canonical(raw)) is not None}
    return found | {f.value for f in fitted.filters if f.dimension.match == "unit"}


def unit_dimension(entity: Entity):
    return next((d for d in entity.dimensions if d.match == "unit" and not d.via), None)


def serving(
    package: Package, fitted: Fitted, roles: tuple[str, ...], fits: Callable[[Entity], bool]
) -> Entity | None:
    """Thực thể trả được điều đã hỏi theo từng đơn vị cho vai trò của người hỏi: thực thể đã chọn nếu có
    chiều tên đơn vị, không thì thực thể khác cùng mã số đo (như ứng viên của A2) nhận đủ điều kiện lọc
    (`fits`). Danh sách không đổi sang thực thể khác: đó là một danh sách khác. None là không phục vụ được."""
    others = [e for e in package.entities.values() if e.id != fitted.entity.id] if fitted.measure else []
    for entity in [fitted.entity, *others]:
        same = fitted.measure is None or fitted.measure.id in {m.id for m in entity.measures}
        if unit_dimension(entity) and same and entity.rowsets_for(roles) and fits(entity):
            return entity
    return None


def with_unit(entity: Entity | None, filters: list, name: str) -> list:
    """Điều kiện lọc của ý định, chiều tên đơn vị của thực thể thay bằng `name`; thực thể không có chiều
    đó thì giữ nguyên, fit() sẽ từ chối."""
    dimension = unit_dimension(entity) if entity else None
    if dimension is None:
        return filters
    return [
        *(f for f in filters if f["dimension"] != dimension.id),
        {"dimension": dimension.id, "value": name},
    ]


def check(
    package: Package,
    roles: tuple[str, ...],
    intent: dict,
    question: str,
    units,
    fitted: Fitted,
    fits: Callable[[Entity, str], bool],
) -> tuple[str, tuple[Offer, ...]] | None:
    """Luật U2: câu hỏi nêu phạm vi rộng hơn đơn vị người hỏi (K2), hay tên một đơn vị họ đọc được mà ý
    định bỏ sót. Tên đó trả được ở thực thể có chiều tên đơn vị thì K1, kèm một nút (thực thể nếu phải đổi,
    tên đơn vị); không thì K3. Câu nêu nhiều tên mà ý định thiếu một là so sánh, K3. None là không có gì bị
    bỏ sót."""
    found = mention(question, units.own, units.level(), package.unit_noun, units.readable())
    if found is None:
        return None
    if found.kind == "wider":
        return "K2", ()
    have = reflected(fitted, intent["units"], units.canonical)
    missing = [name for name in found.names if name not in have]
    if not missing:
        return None
    if len(found.names) > 1:
        return "K3", ()
    name = missing[0]
    entity = serving(package, fitted, roles, lambda e: fits(e, name))
    if entity is None:
        return "K3", ()
    return "K1", ((None if entity is fitted.entity else entity.id, name),)
