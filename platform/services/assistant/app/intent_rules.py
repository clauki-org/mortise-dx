# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bộ luật của trợ lý hỏi dữ liệu theo ý định (ADR 0084): quyết định trả lời, hỏi lại (K1), từ chối vì ngoài
# phạm vi (K2) hay chưa hỗ trợ (K3), theo thứ tự V1, V3, V2, U1, U2, R1, R2, W1, W2, T1 rồi A1, A2, A3; dừng ở
# luật đầu tiên khớp. Phần V2 đọc chữ câu hỏi (thời gian, xếp hạng) xét sau U2: câu ngoài phạm vi vẫn là K2.
# Hàm thuần: chỉ đọc lớp ngữ nghĩa, vai trò trong token, câu hỏi và tên đơn vị người hỏi đọc được, không đọc
# dòng dữ liệu, nên lời từ chối không phụ thuộc dòng bị che.
#
# Danh sách nghi ngờ, mỗi điều một mã, điều nào cũng dẫn tới từ chối hay hỏi lại, không bao giờ tới một câu
# trả lời "gần đúng": ý định sai schema (V1); số đo, chiều, giá trị, thời gian không thuộc thực thể, hay câu
# hỏi nêu thời gian, xếp hạng mà ý định không mang (V2); không rõ hỏi gì (V3); tên riêng của đơn vị khác (U1);
# đơn vị hay phạm vi rộng hơn nêu trong câu mà ý định bỏ sót (U2); tập dòng không phục vụ được (R1) hay không
# rõ (R2); từ mở rộng đi với tập dòng hẹp (W1); hỏi các đơn vị cấp dưới trên tập dòng khác (W2); hai bản dịch
# lệch nhau (T1). Mô hình chỉ thêm được lý do để từ chối: không trường nào của ý định cho trả lời khi mã không
# cho, vì vai trò, thực thể và tập dòng chạy đều do mã chọn.

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from . import intent_phrases, intent_scope
from .intent_fit import Fitted, Misfit, UnitDoubt, fit, fold
from .semantic_layer import Entity, Package
from .semantic_view import UNKNOWN_ROWSET


@dataclass(frozen=True)
class Pin:
    """Lựa chọn người hỏi bấm ở lời hỏi lại (A3); thay giá trị của mô hình, không thay luật."""

    entity: str | None = None
    rowset: str | None = None
    own_unit: bool = False
    # Tên đơn vị người hỏi đọc được, chọn ở lời hỏi lại của U2: thành điều kiện lọc của chiều tên đơn vị.
    unit: str | None = None


# Từ đi kèm cách gọi chung một đơn vị, đã bỏ dấu: "mình", "này", "ta", "nhà", "tôi", "của", "chúng", "bên",
# "ở", "đây", "các", "những", "mọi", "toàn", "cả", "tất", "bộ", "con", "cấp", "dưới", "trực", "thuộc".
_FILLERS = set(
    "minh nay ta nha toi cua chung ben o day cac nhung moi toan ca tat bo con cap duoi truc thuoc".split()
)


@dataclass(frozen=True)
class Units:
    """Tên đơn vị của người hỏi, và hàm trả tên đơn vị họ đọc được ở chiều `match: unit` (gọi khi cần)."""

    own: str
    readable: Callable[[], tuple[str, ...]] = lambda: ()

    def canonical(self, text: str) -> str | None:
        # Tên có hay không có từ đầu ("Xã Thanh Đông" hay "Thanh Đông") đều là một đơn vị.
        wanted = fold(text)

        def same(name: str) -> bool:
            words = fold(name).split()
            return bool(wanted) and wanted in (" ".join(words), " ".join(words[1:]))

        if same(self.own):
            return self.own
        return next((name for name in self.readable() if same(name)), None)

    def level(self) -> str:
        """Từ đầu của tên đơn vị người hỏi, đã bỏ dấu ("tinh" với "Tỉnh Thanh Lam"); chỉ để nhận câu hỏi."""
        words = fold(self.own).split()
        return words[0] if words else ""

    def generic(self, text: str, unit_noun: str | None) -> bool:
        """Cách gọi chung, không phải tên riêng: "xã mình", "của xã", "các xã", "đơn vị này", "tỉnh".

        Token chỉ có một đơn vị (auth.py), nên cách gọi chung không thể là đơn vị khác; mã tự hiểu, không
        chờ mô hình để trống `units`. Tập dòng nó nói tới do R1, R2, W1, W2 xét."""
        words = [w for w in fold(text).split() if w not in _FILLERS]
        return " ".join(words) in {"", fold(unit_noun or "don vi"), "don vi", self.level()}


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
    """Chữ có từ mở rộng: "tất cả", "toàn bộ", hay "toàn", "cả" đi liền từ gọi đơn vị. Luật X3 dùng cho lời
    giải thích của mô hình; luật W1 xét câu hỏi bằng `asks_whole_unit`, hẹp hơn."""
    text = fold(question)
    noun = re.escape(fold(unit_noun or "đơn vị"))
    return re.search(rf"\b(tat ca|toan bo|(toan|ca) {noun})\b", text) is not None


# Người hỏi tự thu hẹp về phần của mình ("tôi phụ trách", "của tôi", "giao cho tôi", "mình được giao"), đã
# bỏ dấu. "xã mình", "xã của mình", "xã mình quản lý" không thuộc đây: đứng sau từ gọi đơn vị là cả đơn vị.
_OWN_SHARE = (
    r"{noun_free}(toi|minh) (phu trach|quan ly|duoc giao)|{noun_free}cua (toi|minh)|giao cho (toi|minh)"
)


def asks_whole_unit(question: str, unit_noun: str | None) -> bool:
    """Câu hỏi đòi cả đơn vị (luật W1): từ mở rộng đi liền từ gọi đơn vị ("toàn xã", "cả xã", "tất cả
    các xã"), hay "tất cả", "toàn bộ" cùng một cụm chỉ cả đơn vị ("của xã", "trong xã", "xã mình") khi câu
    không tự thu hẹp về phần của người hỏi. "Liệt kê tất cả cơ sở tôi phụ trách" đã rõ là phần được
    giao: hỏi lại câu đó là từ chối nhầm, còn câu trả lời vẫn mở đầu bằng dòng "không phải toàn xã" do mã
    viết.

    Lời giải thích của mô hình (luật X3, explain_check.py) vẫn xét bằng `broadening`, rộng hơn: ở đó thừa
    một chữ "tất cả" là đủ để bỏ đoạn."""
    text = fold(question)
    noun = re.escape(fold(unit_noun or "đơn vị"))
    if re.search(rf"\b(tat ca|toan bo|toan|ca) (cac )?{noun}\b", text):
        return True
    if asks_own_share(question, unit_noun):
        return False
    broad = re.search(r"\b(tat ca|toan bo)\b", text)
    whole = re.search(rf"\b((cua|trong|thuoc) {noun}|{noun} (minh|nay|ta|nha))\b", text)
    return broad is not None and whole is not None


def asks_own_share(question: str, unit_noun: str | None) -> bool:
    """Câu hỏi tự thu hẹp về phần của người hỏi ("tôi phụ trách", "của tôi", "giao cho tôi")."""
    noun = re.escape(fold(unit_noun or "đơn vị"))
    # Đứng sau từ gọi đơn vị của gói hay "đơn vị" là chính đơn vị: "xã mình quản lý", "đơn vị của tôi".
    own = _OWN_SHARE.format(noun_free=f"(?<!{noun} )(?<!don vi )")
    return re.search(rf"\b({own})\b", fold(question)) is not None


def sub_units(question: str, unit_noun: str | None, units: Units) -> bool:
    """Câu hỏi nói tới các đơn vị cấp dưới (luật W2): "các xã", "xã con", "cấp dưới", "đơn vị con", "trực
    thuộc", hay "toàn", "cả" đi liền từ đầu tên đơn vị người hỏi khi từ đó khác từ gọi đơn vị của gói ("toàn
    tỉnh" của người ở tỉnh, khi gói gọi đơn vị là "xã")."""
    text, noun, level = fold(question), re.escape(fold(unit_noun or "đơn vị")), re.escape(units.level())
    patterns = [rf"cac {noun}", rf"{noun} con", r"cap duoi", r"don vi con", r"truc thuoc"]
    if level and level != noun:
        patterns.append(rf"(toan|ca) {level}")
    return re.search(rf"\b({'|'.join(patterns)})\b", text) is not None


def differs(first: dict, second: dict | None) -> bool:
    """Hai bản dịch lệch nhau ở trường quyết định phạm vi (luật T1); bản thứ hai sai dạng cũng là lệch."""
    if second is None:
        return True
    keys = ("kind", "entity", "measure", "rowset")
    units = [sorted(fold(u) for u in i.get("units") or ()) for i in (first, second)]
    return any(first.get(k) != second.get(k) for k in keys) or units[0] != units[1]


def _pinned(package: Package, intent: dict, pin: Pin | None) -> dict:
    if pin is None:
        return intent
    changed = dict(intent)
    if pin.entity:
        changed.update(kind="data", entity=pin.entity)
    if pin.rowset:
        changed["rowset"] = pin.rowset
    if pin.own_unit:
        changed["units"] = []
    if pin.unit:
        changed["units"] = [pin.unit]
        changed["filters"] = intent_scope.with_unit(
            package.entities.get(changed.get("entity") or ""), changed["filters"], pin.unit
        )
        # Tập dòng mô hình dịch là của câu thiếu tên đơn vị; để mã chọn lại từ thực thể (R2).
        changed["rowset"] = pin.rowset or UNKNOWN_ROWSET
    return changed


def _scope(
    package: Package, roles: tuple[str, ...], intent: dict, question: str, units: Units, fitted: Fitted, pin
) -> Decision | None:
    # U2 (intent_scope.py); người hỏi đã bấm nút chọn đơn vị thì không xét lại.
    if pin is not None and (pin.unit or pin.own_unit):
        return None

    def fits(entity: Entity, name: str) -> bool:
        asked = {**intent, "filters": intent_scope.with_unit(entity, intent["filters"], name)}
        return _fits(entity, asked, units)

    found = intent_scope.check(package, roles, intent, question, units, fitted, fits)
    if found is None:
        return None
    kind, offer = found
    return _stop(kind, "U2", tuple(Pin(entity=e, unit=n) for e, n in offer))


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


# Vai trò chạy câu khi nhiều vai trò trong token cùng nhận một tập dòng: như bản đồ và danh mục của giao diện
# (lãnh đạo, quản trị đơn vị, rồi cán bộ). Thứ tự không nới quyền: vai trò nào cũng phải có trong token và
# nhận đúng tập dòng đó; Hasura vẫn lọc theo vai trò gửi đi.
ROLE_ORDER = ("manager", "tenant_admin", "user")


def preferred(roles: tuple[str, ...]) -> list[str]:
    """Vai trò theo ROLE_ORDER, vai trò khác xếp sau theo tên."""
    return sorted(roles, key=lambda r: (ROLE_ORDER.index(r) if r in ROLE_ORDER else len(ROLE_ORDER), r))


def by_wording(
    entity: Entity, roles: tuple[str, ...], offered: list[str], rowset: str, question: str, noun: str | None
) -> str:
    """Tập dòng theo chữ câu hỏi, giữa phần được giao và cả đơn vị của cùng thực thể.

    Câu tự thu hẹp ("tôi phụ trách", "giao cho tôi") mà mô hình để trống tập dòng là phần được giao. Câu không
    nói phần của ai ("xã mình có những cơ sở nào", "liệt kê cơ sở của xã") là cả đơn vị khi một vai trò trong
    token nhận cả đơn vị ở chính thực thể đó: một bản dịch `assigned_to_me` cho câu đó làm lãnh đạo xã chưa
    được giao cơ sở nào nhận danh sách rỗng. Chỉ đổi giữa hai tập dòng đó; khi thực thể hay ứng viên A2 có tập
    dòng của đơn vị cấp dưới hay được chia sẻ thì R2, W2 xét như cũ."""
    own = entity.rowsets_for(roles)
    if {"child_units", "shared_with_unit"} & {*own, *offered}:
        return rowset
    if asks_own_share(question, noun):
        # Chỉ điền tập dòng mô hình để trống: `whole_unit` mô hình đã chọn thì giữ.
        narrow = rowset == UNKNOWN_ROWSET and not asks_whole_unit(question, noun)
        return "assigned_to_me" if narrow and "assigned_to_me" in own else rowset
    if rowset in (UNKNOWN_ROWSET, "assigned_to_me") and "whole_unit" in own:
        return "whole_unit"
    return rowset


def _serve(candidates: list[Fitted], roles: tuple[str, ...], rowset: str) -> Plan | None:
    for fitted in candidates:
        for role in preferred(roles):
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
    intent = _pinned(package, intent, pin)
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
        return _stop("K2", "U1")
    # Tên riêng của đơn vị khác mà người hỏi không đọc được: ngoài phạm vi, không có nút đổi sang đơn vị của
    # mình (nút đó lặng lẽ trả lời một câu khác). Cùng một lời dù đơn vị đó có hay không.
    named = [n for n in intent["units"] if not units.generic(n, package.unit_noun)]
    if any(units.canonical(name) is None for name in named):
        return _stop("K2", "U1")
    # Tên một xã con chỉ nằm ở `units` thành điều kiện lọc (intent_scope.place); sau đó mọi thực thể không có
    # chiều tên đơn vị rơi khỏi ứng viên vì không nhận điều kiện đó, nên R2 không còn hỏi giữa child_units và
    # whole_unit, và whole_unit không bao giờ trả số cho một xã con được nêu tên.
    placed = intent_scope.place(intent, fitted, question, units, package.unit_noun)
    if placed is not None:
        intent = {**placed, "rowset": pin.rowset} if pin is not None and pin.rowset else placed
        fitted = fit(entity, form, intent["measure"], intent["filters"], intent["time"], units.canonical)
    unsupported = intent_phrases.unsupported(question, fitted.time is not None)
    scoped = _scope(package, roles, intent, question, units, fitted, pin)
    # Nút "Hỏi về <xã>" của U2 trên câu có thời gian hay xếp hạng dẫn tới K3 sau khi bấm: trả K3 ngay. K2 và
    # K3 của U2 giữ nguyên, câu ngoài phạm vi vẫn là K2.
    if scoped is not None and not (scoped.kind == "K1" and unsupported):
        return scoped
    if unsupported:
        return _stop("K3", "V2")
    candidates = [fitted, *_alternatives(package, fitted, intent, units)]
    offered = sorted({r for c in candidates for r in c.entity.rowsets_for(roles)})
    pinned_rowset = pin is not None and pin.rowset is not None
    rowset = intent["rowset"]
    if not pinned_rowset:
        rowset = by_wording(fitted.entity, roles, offered, rowset, question, package.unit_noun)
    if rowset == UNKNOWN_ROWSET:
        if not offered:
            return _stop("K2", "R1")
        if len(offered) > 1:
            return _stop("K1", "R2", tuple(Pin(rowset=r) for r in offered))
        rowset = offered[0]
    plan = _serve(candidates, roles, rowset)
    if plan is None:
        return _stop("K1", "R1", tuple(Pin(rowset=r) for r in offered)) if offered else _stop("K2", "R1")
    if rowset == "assigned_to_me" and not pinned_rowset and asks_whole_unit(question, package.unit_noun):
        return _stop("K1", "W1", tuple(Pin(rowset=r) for r in offered))
    # W2: hỏi các đơn vị cấp dưới mà tập dòng không phải của chúng; không bao giờ trả số của chính đơn vị
    # người hỏi thay cho số của các đơn vị con.
    if rowset != "child_units" and not pinned_rowset and sub_units(question, package.unit_noun, units):
        return (
            _stop("K1", "W2", tuple(Pin(rowset=r) for r in offered))
            if "child_units" in offered
            else _stop("K2", "W2")
        )
    if disagree:
        return _stop("K1", "T1")
    codes = ("A1",) if plan.fitted is fitted else ("A2",)
    return Decision("answer", codes + (("A3",) if pin else ()), plan)
