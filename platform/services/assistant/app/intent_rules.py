# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bộ luật của trợ lý hỏi dữ liệu theo ý định (ADR 0084): quyết định trả lời, hỏi lại (K1), từ chối vì ngoài
# phạm vi (K2) hay chưa hỗ trợ (K3), theo thứ tự V1, V2, V3, U1, R1, R2, W1, T1 rồi A1, A2, A3; dừng ở luật
# đầu tiên khớp. Hàm thuần: chỉ đọc lớp ngữ nghĩa, vai trò trong token, câu hỏi và tên đơn vị người hỏi đọc
# được, không đọc dòng dữ liệu, nên lời từ chối không phụ thuộc dòng bị che.
#
# Danh sách nghi ngờ, mỗi điều một mã, điều nào cũng dẫn tới từ chối hay hỏi lại, không bao giờ tới một câu
# trả lời "gần đúng": ý định sai schema (V1); số đo, chiều, giá trị, thời gian không thuộc thực thể (V2);
# không rõ hỏi gì (V3); tên đơn vị không khớp (U1); tập dòng không phục vụ được (R1) hay không rõ (R2); từ mở
# rộng đi với tập dòng hẹp (W1); hai bản dịch lệch nhau (T1). Mô hình chỉ thêm được lý do để từ chối: không
# trường nào của ý định cho trả lời khi mã không cho, vì vai trò, thực thể và tập dòng chạy đều do mã chọn.

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from .intent_fit import Fitted, Misfit, UnitDoubt, fit, fold
from .semantic_layer import Entity, Package
from .semantic_view import UNKNOWN_ROWSET


@dataclass(frozen=True)
class Pin:
    """Lựa chọn người hỏi bấm ở lời hỏi lại (A3); thay giá trị của mô hình, không thay luật."""

    entity: str | None = None
    rowset: str | None = None
    own_unit: bool = False


@dataclass(frozen=True)
class Units:
    """Tên đơn vị của người hỏi, và hàm trả tên đơn vị họ đọc được ở chiều `match: unit` (gọi khi cần)."""

    own: str
    readable: Callable[[], tuple[str, ...]] = lambda: ()

    def canonical(self, text: str) -> str | None:
        wanted = fold(text)
        if wanted == fold(self.own):
            return self.own
        return next((name for name in self.readable() if fold(name) == wanted), None)


@dataclass(frozen=True)
class Plan:
    fitted: Fitted
    role: str
    rowset: str


@dataclass(frozen=True)
class Decision:
    kind: str
    codes: tuple[str, ...]
    plan: Plan | None = None
    choices: tuple[Pin, ...] = field(default=())


def _stop(kind: str, code: str, choices: tuple[Pin, ...] = ()) -> Decision:
    return Decision(kind, (code,), None, choices)


def broadening(question: str, unit_noun: str | None) -> bool:
    """Câu hỏi có từ mở rộng (luật W1): "tất cả", "toàn bộ", hay "toàn", "cả" đi liền từ gọi đơn vị."""
    text = fold(question)
    noun = re.escape(fold(unit_noun or "đơn vị"))
    return re.search(rf"\b(tat ca|toan bo|(toan|ca) {noun})\b", text) is not None


def differs(first: dict, second: dict | None) -> bool:
    """Hai bản dịch lệch nhau ở trường quyết định phạm vi (luật T1); bản thứ hai sai dạng cũng là lệch."""
    if second is None:
        return True
    keys = ("kind", "entity", "measure", "rowset")
    units = [sorted(fold(u) for u in i.get("units") or ()) for i in (first, second)]
    return any(first.get(k) != second.get(k) for k in keys) or units[0] != units[1]


def _pinned(intent: dict, pin: Pin | None) -> dict:
    if pin is None:
        return intent
    changed = dict(intent)
    if pin.entity:
        changed.update(kind="data", entity=pin.entity)
    if pin.rowset:
        changed["rowset"] = pin.rowset
    if pin.own_unit:
        changed["units"] = []
    return changed


def _alternatives(package: Package, fitted: Fitted, intent: dict, units: Units) -> list[Fitted]:
    # A2: cùng mã số đo là cùng một con số trên tập dòng khác (ADR 0084), nên chỉ đổi thực thể khi ý định hỏi
    # số đo, và thực thể kia nhận đủ mọi điều kiện lọc của ý định.
    if fitted.measure is None:
        return []
    found = []
    for other in package.entities.values():
        if other.id == fitted.entity.id or fitted.measure.id not in {m.id for m in other.measures}:
            continue
        try:
            found.append(
                fit(other, fitted.form, fitted.measure.id, intent["filters"], intent["time"], units.canonical)
            )
        except (Misfit, UnitDoubt):
            continue
    return found


def _fits(entity: Entity, intent: dict, units: Units) -> bool:
    # Nút chọn thực thể chỉ cho thực thể mà phần còn lại của ý định đặt lên được: nút dẫn tới K3 là ngõ cụt.
    form = intent["form"] or ("value" if intent["measure"] else "list")
    try:
        fit(entity, form, intent["measure"], intent["filters"], intent["time"], units.canonical)
    except (Misfit, UnitDoubt):
        return False
    return True


def _serve(candidates: list[Fitted], roles: tuple[str, ...], rowset: str) -> Plan | None:
    for fitted in candidates:
        for role in sorted(roles):
            if fitted.entity.rowsets.get(role) == rowset:
                return Plan(fitted, role, rowset)
    return None


def decide(
    package: Package,
    roles: tuple[str, ...],
    intent: dict | None,
    question: str,
    units: Units,
    pin: Pin | None = None,
    disagree: bool = False,
) -> Decision:
    if intent is None:
        return _stop("K3", "V1")
    intent = _pinned(intent, pin)
    entity: Entity | None = package.entities.get(intent.get("entity") or "")
    if intent["kind"] != "data" or entity is None:
        return _stop(
            "K1", "V3", tuple(Pin(entity=e.id) for e in package.askable(roles) if _fits(e, intent, units))
        )
    form = intent["form"] or ("value" if intent["measure"] else "list")
    try:
        fitted = fit(entity, form, intent["measure"], intent["filters"], intent["time"], units.canonical)
    except Misfit:
        return _stop("K3", "V2")
    except UnitDoubt:
        return _stop("K1", "U1", (Pin(own_unit=True),))
    if any(units.canonical(name) is None for name in intent["units"]):
        return _stop("K1", "U1", (Pin(own_unit=True),))
    candidates = [fitted, *_alternatives(package, fitted, intent, units)]
    offered = sorted({r for c in candidates for r in c.entity.rowsets_for(roles)})
    rowset = intent["rowset"]
    if rowset == UNKNOWN_ROWSET:
        if not offered:
            return _stop("K2", "R1")
        if len(offered) > 1:
            return _stop("K1", "R2", tuple(Pin(rowset=r) for r in offered))
        rowset = offered[0]
    plan = _serve(candidates, roles, rowset)
    if plan is None:
        return _stop("K1", "R1", tuple(Pin(rowset=r) for r in offered)) if offered else _stop("K2", "R1")
    pinned_rowset = pin is not None and pin.rowset is not None
    if rowset == "assigned_to_me" and not pinned_rowset and broadening(question, package.unit_noun):
        return _stop("K1", "W1", tuple(Pin(rowset=r) for r in offered))
    if disagree:
        return _stop("K1", "T1")
    codes = ("A1",) if plan.fitted is fitted else ("A2",)
    return Decision("answer", codes + (("A3",) if pin else ()), plan)
