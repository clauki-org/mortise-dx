# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Lời của trợ lý hỏi dữ liệu theo ý định (ADR 0084), đều là chữ của dịch vụ: lời hỏi lại K1 và hai lời từ
# chối K2, K3 cố định, nút hỏi lại, và câu trả lời theo mẫu mở đầu bằng dòng phạm vi. Dòng phạm vi lấy từ tập
# dòng của vai trò mà luật đã chọn để chạy câu và từ số dòng thật, không từ ý định của mô hình: mô hình dịch
# sai tập dòng thì câu trả lời vẫn nói đúng nó là phần nào. Số đo dưới ngưỡng `min_group_size` (E4) thành K2,
# chạm trần số dòng (E3) thì không nói số. Không gọi mô hình: lời giải thích của mô hình thêm sau ở explain.py
# (ADR 0100).

import re

from .intent_query import Result
from .intent_rules import Decision, Pin, Plan
from .schemas import (
    DataAnswer,
    DataColumn,
    DataTable,
    IntentChoice,
    IntentDecision,
    IntentEvidence,
    IntentPin,
    ModelInfo,
)
from .semantic_layer import Package, labelled

K1 = "Trợ lý chưa chắc bạn hỏi trong phạm vi nào."
K2 = "Câu hỏi cần dữ liệu ngoài phạm vi tài khoản của bạn được xem. Không có dữ liệu nào được trả."
K3 = "Trợ lý chưa trả lời được loại câu hỏi này."
REASONS = {"K1": K1, "K2": K2, "K3": K3}
CAPPED = "Danh sách dưới đây chưa đủ, còn dòng khác; trợ lý không nói số đếm."
EMPTY = "không có dữ liệu trong phạm vi này, nên trợ lý không nói số."


def display(unit: str) -> str:
    """Tên đơn vị bỏ phần trong ngoặc: "Xã Thanh Đông (Tỉnh Thanh Lam)" thành "Xã Thanh Đông"."""
    return re.sub(r"\s*\([^)]*\)", "", unit).strip() or unit


def number(value: float | int) -> str:
    """Số theo cách viết tiếng Việt: dấu chấm ngăn nghìn, dấu phẩy thập phân."""
    text = f"{value:,.2f}".rstrip("0").rstrip(".") if isinstance(value, float) else f"{value:,}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def _noun(package: Package) -> str:
    return package.unit_noun or "đơn vị"


def own_noun(package: Package, unit: str) -> str:
    """Từ gọi đơn vị của chính người hỏi: từ của gói chỉ khi tên đơn vị bắt đầu bằng từ đó ("Xã Thanh Đông"
    với gói gọi đơn vị là "xã"); không thì "đơn vị". Người hỏi ở tỉnh mà đọc "toàn xã" là sai."""
    noun = _noun(package)
    return noun if display(unit).lower().startswith(f"{noun.lower()} ") else "đơn vị"


def choice_label(pin: Pin, package: Package, unit: str, entity_label: str) -> str:
    if pin.unit:
        return f"Hỏi về {display(pin.unit)}"
    if pin.entity:
        return package.entities[pin.entity].label
    if pin.own_unit:
        return f"Hỏi về {display(unit)}"
    return {
        "assigned_to_me": f"Chỉ các {entity_label.lower()} giao cho bạn",
        "whole_unit": f"Toàn {own_noun(package, unit)}",
        "child_units": f"Các {_noun(package)} cấp dưới",
        "shared_with_unit": "Dữ liệu đơn vị khác chia sẻ",
    }[pin.rowset]


def scope_line(plan: Plan, package: Package, unit: str, count: int | None, wider: bool = False) -> str:
    """Dòng phạm vi. `wider`: vai trò trong token nhận cả đơn vị ở thực thể này, nên lời gợi hỏi "toàn ..."
    dẫn tới câu trả lời thật, không tới lời hỏi lại."""
    name, noun, own = display(unit), _noun(package), own_noun(package, unit)
    label = plan.fitted.entity.label.lower()
    if plan.rowset == "assigned_to_me":
        # Không dòng nào được giao: "Đây chỉ là 0 cơ sở giao cho bạn" đọc như lỗi quyền, mà câu đã chạy đúng.
        if count == 0:
            hint = f'; hỏi "toàn {own}" để xem mọi {label} của {own}' if wider else ""
            return f"Phạm vi: {name}. Bạn chưa được giao {label} nào{hint}."
        some = f"{count} {label}" if count is not None else f"các {label}"
        return f"Phạm vi: {name}. Đây chỉ là {some} giao cho bạn, không phải toàn {own}."
    return {
        "whole_unit": f"Phạm vi: {name}, toàn {own}.",
        "child_units": f"Phạm vi: các {noun} cấp dưới của {name}.",
        "shared_with_unit": f"Phạm vi: dữ liệu đơn vị khác chia sẻ cho {name}.",
    }[plan.rowset]


def _conditions(plan: Plan) -> list[str]:
    parts = [f"{f.dimension.label}: {f.label}" for f in plan.fitted.filters]
    span = plan.fitted.time
    if span is not None:
        parts.append(f"{span.label}: từ {span.start or '...'} đến {span.end or '...'}")
    return parts


def refusal(
    decision: Decision,
    package: Package,
    unit: str,
    entity_label: str,
    info: ModelInfo | None,
    roles: tuple[str, ...] = (),
    query: str = "",
) -> DataAnswer:
    choices = [
        IntentChoice(label=choice_label(p, package, unit, entity_label), pin=IntentPin(**vars(p)))
        for p in decision.choices
    ]
    # Chỉ điều vai trò trong token hỏi được, như POST /v1/assistant/semantics.
    askable = [e.label for e in package.askable(roles)] if decision.kind == "K3" else []
    reason = REASONS[decision.kind]
    if decision.kind == "K1":
        reason = " ".join(filter(None, (reason, rephrase(decision, package, unit, entity_label, roles))))
    return DataAnswer(
        outcome="refused",
        reason=reason,
        query=query,
        tables=[],
        model=info,
        attempts=1,
        refused_by="rules",
        decision=IntentDecision(
            kind=decision.kind, codes=list(decision.codes), choices=choices, askable=askable
        ),
    )


def _scope_words(package: Package, unit: str) -> dict[str, str]:
    return {
        "whole_unit": f"của {display(unit)}",
        "child_units": f"của các {_noun(package)} cấp dưới",
        "assigned_to_me": "giao cho tôi",
        "shared_with_unit": "đơn vị khác chia sẻ",
    }


def _quoted(questions: list[str]) -> str:
    return " hay ".join(f'"{q}"' for q in questions[:3])


def rephrase(
    decision: Decision, package: Package, unit: str, entity_label: str, roles: tuple[str, ...]
) -> str:
    """Cách hỏi lại cho K1, để lời hỏi lại không thành ngõ cụt khi không có nút (T1, hay V3 không thực thể
    nào khớp) và để người hỏi biết gõ gì lần sau. Câu ví dụ dựng từ nhãn của lớp ngữ nghĩa và tập dòng vai trò
    trong token nhận được, nên hỏi theo đó ra câu trả lời, không ra lời hỏi lại khác."""
    askable = package.askable(roles)
    asked = next((e for e in askable if e.label == entity_label), None)
    if asked is None:
        # Chưa rõ hỏi dữ liệu nào: gợi tên các loại dữ liệu hỏi được.
        named = [f"Có những {e.label.lower()} nào?" for e in askable if not e.aggregate_only]
        return f"Hãy hỏi lại và nêu rõ dữ liệu cần xem, ví dụ: {_quoted(named)}." if named else ""
    pinned = [p.rowset for p in decision.choices if p.rowset]
    rowsets = pinned or list(asked.rowsets_for(roles))
    words = _scope_words(package, unit)
    noun = entity_label.lower()
    asking = "{label} {scope} là bao nhiêu?" if asked.aggregate_only else "Có những {noun} nào {scope}?"
    questions = [asking.format(label=entity_label, noun=noun, scope=words[r]) for r in rowsets if r in words]
    return f"Hãy hỏi lại và nêu rõ phạm vi, ví dụ: {_quoted(questions)}." if questions else ""


def _below_threshold(plan: Plan, rows: list[dict]) -> bool:
    k, measure = plan.fitted.entity.min_group_size, plan.fitted.measure
    if k is None or measure is None or not measure.count_column:
        return False
    counts = [row.get(measure.count_column) or 0 for row in rows]
    return (sum(counts) < k) if measure.combine == "sum" else any(c < k for c in counts)


def _table(plan: Plan, rows: list[dict]) -> DataTable:
    entity, measure = plan.fitted.entity, plan.fitted.measure
    shown = list(entity.columns)
    if measure is not None and measure.column and measure.column not in dict(shown):
        shown.append((measure.column, measure.label))
    labels = entity.value_labels()
    return DataTable(
        title=entity.label,
        columns=[DataColumn(key=name, label=label) for name, label in shown],
        rows=[{name: labelled(row.get(name), labels.get(name)) for name, _ in shown} for row in rows],
    )


def _sentence(plan: Plan, result: Result) -> tuple[str, bool]:
    """Câu theo mẫu và có kèm bảng dòng hay không."""
    measure, rows = plan.fitted.measure, result.rows
    where = _conditions(plan)
    head = (measure.label if plan.fitted.form == "value" and measure else plan.fitted.entity.label) + (
        f" ({'; '.join(where)})" if where else ""
    )
    if plan.fitted.form == "list" or measure is None:
        return (f"{head}: {CAPPED}" if result.capped else f"{head}: {len(rows)} dòng."), True
    if result.capped and (measure.kind == "rows" or measure.combine == "sum"):
        return f"{head}: {CAPPED}", bool(plan.fitted.entity.columns)
    unit = f" {measure.unit}" if measure.unit else ""
    if measure.kind == "rows":
        return f"{head}: {number(len(rows))}{unit}.", False
    values = [row.get(measure.column) for row in rows if isinstance(row.get(measure.column), int | float)]
    if not values:
        # E5: không dòng nào có giá trị thì "0" là một con số bịa ra (tổng của tập rỗng).
        return f"{head}: {EMPTY}", False
    if measure.combine == "sum":
        return f"{head}: {number(sum(values))}{unit}.", False
    if len(rows) == 1 and values:
        return f"{head}: {number(values[0])}{unit}.", False
    return f"{head}: {len(rows)} dòng.", True


def compose(
    plan: Plan,
    result: Result,
    package: Package,
    unit: str,
    info: ModelInfo | None,
    codes: list,
    roles: tuple[str, ...] = (),
) -> DataAnswer:
    if _below_threshold(plan, result.rows):
        codes.append("E4")
        stop = Decision("K2", tuple(codes))
        return refusal(stop, package, unit, plan.fitted.entity.label, info, query=result.query)
    if result.capped:
        codes.append("E3")
    sentence, with_rows = _sentence(plan, result)
    if sentence.endswith(EMPTY):
        codes.append("E5")
    wider = "whole_unit" in plan.fitted.entity.rowsets_for(roles)
    scope = scope_line(plan, package, unit, None if result.capped else len(result.rows), wider)
    measure = plan.fitted.measure
    return DataAnswer(
        outcome="data",
        reason=None,
        query=result.query,
        tables=[_table(plan, result.rows)] if with_rows else [],
        model=info,
        attempts=1,
        answer=f"{scope}\n{sentence}",
        scope=scope,
        decision=IntentDecision(kind="answer", codes=list(codes), choices=[], askable=[]),
        evidence=IntentEvidence(
            entity=plan.fitted.entity.label,
            rowset=plan.rowset,
            measure=measure.label if measure and plan.fitted.form == "value" else None,
            filters=_conditions(plan),
        ),
    )
