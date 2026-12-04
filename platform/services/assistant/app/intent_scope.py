# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Luật U2 của trợ lý hỏi dữ liệu theo ý định (ADR 0084, bổ sung 2026-12-02): đọc lại chữ của câu hỏi để tìm
# đơn vị mà ý định bỏ sót. Mô hình có thể để trống `units`, chép tên đơn vị vào `units` mà không lọc theo nó,
# hay đặt tên đơn vị vào chiều "Tên"; khi đó câu trả lời là số của chính đơn vị người hỏi, không có dòng nào
# nói khác đi. Ba loại chữ được tìm: tên một đơn vị người hỏi đọc được ở chiều `match: unit` (tên lấy lúc
# chạy, không viết sẵn), cụm "cấp + tên riêng" ("Tỉnh Hồng Vân") không phải đơn vị nào họ đọc được, và cụm
# chỉ phạm vi rộng hơn ("toàn tỉnh", "cả nước"). intent_rules.py gọi `place` rồi `check` sau U1, trước R1.
# Hàm thuần: tên đơn vị đến từ `Units`, như U1.

import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from .intent_fit import Fitted, fold
from .semantic_layer import Entity, Package
from .semantic_view import UNKNOWN_ROWSET

# Cụm phạm vi rộng, đã bỏ dấu. Từ cấp ("tinh", "huyen") chỉ tính khi đi sau "toàn", "cả", "trong" và khác từ
# đầu tên đơn vị người hỏi: "toàn tỉnh" của người ở tỉnh là đơn vị của họ (luật W2 xét), "Tỉnh Thanh Lam" là
# một tên.
_LEVELS = ("tinh", "huyen", "thanh pho")
_COUNTRY = r"(ca|toan|trong) nuoc|toan quoc"
# Cụm "cấp + tên riêng" trên chữ gốc: từ cấp không phân biệt hoa thường, tên riêng là các từ viết hoa liền
# sau. Phải đọc chữ gốc vì fold() viết thường mọi chữ: "xã mình" là cách gọi chung, "xã Thanh Đông" là tên.
# Chỉ khớp từ cấp, không nuốt các từ sau: "các xã của tỉnh Hồng Vân" phải còn thấy "tỉnh Hồng Vân".
_PLACE = re.compile(r"\b(tỉnh|xã|huyện|phường|thành\s+phố)\b", re.IGNORECASE)
# Tên đơn vị cha của người hỏi đứng sau các cụm này là nơi ban hành hay nơi đơn vị người hỏi thuộc về, không
# phải phạm vi được hỏi: "theo quy định của tỉnh Thanh Lam, xã mình được phép bao nhiêu?", "xã của Tỉnh Thanh
# Lam". Chỉ miễn cho đơn vị cha (phần trong ngoặc của tên đơn vị người hỏi): câu trả lời vẫn là số của chính
# đơn vị người hỏi, dòng phạm vi nói rõ. Tên đơn vị khác đứng ở đó vẫn là K2: "các xã của tỉnh Hồng Vân".
_ISSUER = r"((quy dinh|huong dan|quyet dinh|van ban|cong van|ke hoach|{noun}) cua|thuoc|theo)"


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
        # Tên có hay không có từ đầu ("Xã Thanh Đông", "Thanh Đông"), như U1 so tên.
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


def places(question: str, own: str, unit_noun: str | None) -> list[str]:
    """Các cụm "cấp + tên riêng" trong câu hỏi, trừ tên đơn vị người hỏi (kể cả phần trong ngoặc) và tên đơn
    vị cha đứng sau cụm chỉ nơi ban hành (`_ISSUER`)."""
    text = unicodedata.normalize("NFC", question)
    text = re.sub(re.escape(unicodedata.normalize("NFC", own)), " ", text, flags=re.IGNORECASE)
    parent = fold(re.search(r"\(([^)]*)\)", own).group(1)) if "(" in own else ""
    issuer = _ISSUER.format(noun=re.escape(fold(unit_noun or "don vi")))
    found = []
    for match in _PLACE.finditer(text):
        name = _leading_capitals(text[match.end() :])
        if not name:
            continue
        phrase = f"{match.group(1)} {name}"
        before = fold(text[: match.start()])
        if parent and fold(phrase) == parent and re.search(rf"(^|\s){issuer}$", before):
            continue
        found.append(phrase)
    return found


def _leading_capitals(rest: str) -> str:
    # "Tỉnh Hồng Vân dôi dư": tên riêng dừng ở từ viết thường hay dấu câu đầu tiên.
    found = re.match(r"(\s+[^\W\d_]+)+", rest)
    taken = []
    for word in (found.group(0) if found else "").split():
        if not word[0].isupper():
            break
        taken.append(word)
    return " ".join(taken)


def unit_like(value: str) -> bool:
    """Giá trị lọc đúng bằng một cụm "cấp + tên riêng" ("Tỉnh Hồng Vân"), không phải tên cơ sở có chứa tên
    đơn vị ("Trụ sở UBND xã Thanh Đông")."""
    text = unicodedata.normalize("NFC", value.strip())
    found = _PLACE.match(text)
    if found is None:
        return False
    return fold(f"{found.group(1)} {_leading_capitals(text[found.end() :])}") == fold(value)


def reflected(fitted: Fitted) -> set[str]:
    """Tên đơn vị mà ý định đã mang vào câu truy vấn: chỉ điều kiện lọc của chiều tên đơn vị. `units` không
    tính: intent_query dựng câu từ điều kiện lọc, nên tên chỉ nằm ở `units` không thu hẹp số nào."""
    return {f.value for f in fitted.filters if f.dimension.match == "unit"}


def unit_dimension(entity: Entity):
    return next((d for d in entity.dimensions if d.match == "unit" and not d.via), None)


def intent_names(intent: dict, units, unit_noun: str | None) -> list[str]:
    """Tên đơn vị người hỏi đọc được, khác đơn vị của họ, mà ý định chép vào `units`; mỗi tên một lần."""
    names = (units.canonical(n) for n in intent["units"] if not units.generic(n, unit_noun))
    return list(dict.fromkeys(n for n in names if n is not None and n != units.own))


def place(intent: dict, fitted: Fitted, question: str, units, unit_noun: str | None) -> dict | None:
    """Ý định chép đúng một tên đơn vị cấp dưới vào `units` mà không lọc theo nó, trên thực thể có chiều tên
    đơn vị: mã đặt tên đó thành điều kiện lọc và để R2 chọn lại tập dòng, như nút của U2. Không làm thế thì
    R2 hỏi lại giữa child_units và whole_unit, và nút whole_unit trả số của chính người hỏi cho một xã con.
    Tên phải có trong chữ câu hỏi: tên mô hình tự thêm không được thu hẹp câu trả lời. None là không đổi gì:
    thực thể không có chiều đó, hay tên không có trong câu, thì U2 xét (hỏi lại hay K3)."""
    names = intent_names(intent, units, unit_noun)
    dimension = unit_dimension(fitted.entity)
    if len(names) != 1 or dimension is None or any(f.dimension.id == dimension.id for f in fitted.filters):
        return None
    if names[0] not in _named(_without_own(fold(question), units.own), (names[0],), units.own):
        return None
    filters = with_unit(fitted.entity, intent["filters"], names[0])
    return {**intent, "filters": filters, "rowset": UNKNOWN_ROWSET}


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


def _filtered_units(fitted: Fitted, units) -> list[str | None]:
    # Tên đơn vị mô hình đặt vào chiều không phải tên đơn vị ("Tên: Tỉnh Hồng Vân"): lọc như thế ra 0 dòng
    # mà không nói gì, nên coi như câu hỏi nêu tên đó. None là tên người hỏi không đọc được.
    values = [f.value for f in fitted.filters if f.dimension.match != "unit" and not f.dimension.values]
    return [units.canonical(v) for v in values if unit_like(v)]


def check(
    package: Package,
    roles: tuple[str, ...],
    intent: dict,
    question: str,
    units,
    fitted: Fitted,
    fits: Callable[[Entity, str], bool],
) -> tuple[str, tuple[Offer, ...]] | None:
    """Luật U2: câu hỏi nêu phạm vi rộng hơn đơn vị người hỏi, hay tên một đơn vị họ không đọc được (K2),
    hay tên một đơn vị họ đọc được mà ý định không lọc theo. Tên đó trả được ở thực thể có chiều tên đơn vị
    thì K1, kèm một nút (thực thể nếu phải đổi, tên đơn vị); không thì K3. Câu nêu nhiều tên mà ý định thiếu
    một là so sánh, K3. None là không có gì bị bỏ sót."""
    noun = package.unit_noun
    found = mention(question, units.own, units.level(), noun, units.readable())
    if found is not None and found.kind == "wider":
        return "K2", ()
    filtered = _filtered_units(fitted, units)
    foreign = [p for p in places(question, units.own, noun) if units.canonical(p) is None]
    if foreign or None in filtered:
        return "K2", ()
    # Tên chính đơn vị người hỏi nằm ở chiều "Tên": lọc đó luôn ra 0 dòng, không có nút nào sửa được.
    if units.own in filtered:
        return "K3", ()
    asked = [*(found.names if found else ()), *intent_names(intent, units, noun), *filtered]
    names = list(dict.fromkeys(asked))
    missing = [name for name in names if name not in reflected(fitted)]
    if not missing:
        return None
    if len(names) > 1:
        return "K3", ()
    name = missing[0]
    entity = serving(package, fitted, roles, lambda e: fits(e, name))
    if entity is None:
        return "K3", ()
    return "K1", ((None if entity is fitted.entity else entity.id, name),)
