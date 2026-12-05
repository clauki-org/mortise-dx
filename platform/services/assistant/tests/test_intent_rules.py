# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử bộ luật của ADR 0084 không cần mô hình: mỗi luật một ca từ chối và một ca cho qua, trên lớp ngữ
# nghĩa thật của gói cơ sở vật chất xã; ví dụ của issue chép nguyên câu; và một lượt duyệt mọi tổ hợp vai trò,
# thực thể, tập dòng với một bất biến: đã trả lời thì vai trò chạy câu có trong token và nhận đúng tập dòng
# ghi ở dòng phạm vi.

import itertools

import pytest

from app.intent_fit import fold
from app.intent_rules import Pin, asks_whole_unit, broadening, decide, differs, preferred
from app.semantic_view import ROWSETS, UNKNOWN_ROWSET
from tests.intent_cases import EXAMPLE, FACILITIES, NO_TIME, PROVINCE, ROLES, UNITS, intent

USER, MANAGER, LEADER = ROLES["user"], ROLES["manager"], ROLES["leader"]
SURPLUS = [{"dimension": "status", "value": "dôi dư"}]


def run(roles, asked, question="Câu hỏi", units=UNITS, pin=None, disagree=False):
    return decide(FACILITIES, roles, asked, question, units, pin, disagree)


def test_v1_malformed_intent_is_k3():
    decision = run(USER, None)
    assert (decision.kind, decision.codes, decision.plan) == ("K3", ("V1",), None)


@pytest.mark.parametrize(
    "asked",
    [
        intent(entity="facilities", form="value", measure="excess", rowset="whole_unit"),
        intent(entity="area", form="list", rowset="whole_unit"),
        intent(entity="facilities", form="list", filters=[{"dimension": "store", "value": "x"}]),
        intent(entity="facilities", form="list", filters=[{"dimension": "status", "value": "đã bán"}]),
        intent(entity="facilities", form="list", filters=SURPLUS * 2),
        intent(entity="facilities", form="list", filters=[{"dimension": "name", "value": "a​b"}]),
        intent(entity="facilities", form="value"),
        intent(
            entity="facilities", form="list", time={"field": "received-on", "from": "2026-01-01", "to": None}
        ),
        intent(entity="facilities", form="list", time={"field": None, "from": "2026-01-01", "to": None}),
    ],
)
def test_v2_terms_outside_entity_are_k3(asked):
    assert run(MANAGER, asked).codes == ("V2",)


def test_v2_maps_value_synonym_to_declared_value():
    asked = intent(entity="facilities", form="list", filters=[{"dimension": "status", "value": "Bỏ không"}])
    plan = run(MANAGER, {**asked, "rowset": "whole_unit"}).plan
    assert [(f.value, f.label) for f in plan.fitted.filters] == [("surplus", "Dôi dư")]


@pytest.mark.parametrize("asked", [intent(kind="unclear"), intent(entity=None, form="list")])
def test_v3_unclear_is_k1_with_askable_entities(asked):
    decision = run(USER, asked)
    assert (decision.kind, decision.codes) == ("K1", ("V3",))
    # Ý định không có số đo nên chỉ hỏi được danh sách: thực thể chỉ trả số không có nút (nút dẫn tới K3).
    assert [p.entity for p in decision.choices] == ["facilities"]
    counted = run(USER, intent(kind="unclear", form="value", measure="facility-count"))
    assert [p.entity for p in counted.choices] == ["facilities", "facility-status"]


def test_u1_other_unit_name_is_k2_without_switch_button():
    asked = intent(entity="area", form="value", measure="excess", rowset="whole_unit")
    decision = run(USER, {**asked, "units": ["Xã Thanh Tây"]})
    assert (decision.kind, decision.codes, decision.choices) == ("K2", ("U1",), ())
    assert run(USER, {**asked, "units": ["Thanh Tây"]}).codes == ("U1",)
    # Bỏ dấu, chữ thường, bỏ phần trong ngoặc, có hay không từ đầu: đều là đơn vị của người hỏi.
    for own in ("xa THANH dong", "Thanh Đông", "Xã Thanh Đông (Tỉnh Thanh Lam)"):
        assert run(USER, {**asked, "units": [own]}).kind == "answer"


@pytest.mark.parametrize("generic", ["xã", "Xã mình", "của xã", "các xã", "đơn vị này", "toàn xã", ""])
def test_u1_generic_unit_words_never_refuse(generic):
    # Token có đúng một đơn vị: cách gọi chung không phải đơn vị khác, dù mô hình có điền vào `units`.
    asked = intent(entity="area", form="value", measure="excess", rowset="whole_unit", units=[generic])
    assert run(USER, asked).kind == "answer"
    assert run(LEADER, {**asked, "units": ["tỉnh"]}, units=PROVINCE).kind == "answer"


def test_u1_unit_dimension_accepts_only_readable_units():
    asked = intent(entity="child-units-area", form="value", measure="allowed", rowset="child_units")
    known = {**asked, "filters": [{"dimension": "unit", "value": "xã thanh tây"}]}
    plan = run(LEADER, known, units=PROVINCE).plan
    assert plan.fitted.filters[0].value == "Xã Thanh Tây (Tỉnh Thanh Lam)"
    unknown = {**asked, "filters": [{"dimension": "unit", "value": "Xã Thanh Bắc"}]}
    assert (run(LEADER, unknown, units=PROVINCE).kind, run(LEADER, unknown, units=PROVINCE).codes) == (
        "K2",
        ("U1",),
    )


def test_r1_rowset_not_served_is_k1_when_another_is_k2_when_none():
    # Ví dụ của #318: cán bộ được giao cơ sở hỏi cả xã; từ chối trước khi đọc dữ liệu, kèm nút "giao cho bạn".
    decision = run(USER, intent(entity="facilities", form="list", rowset="whole_unit"))
    assert (decision.kind, decision.codes, decision.choices) == (
        "K1",
        ("R1",),
        (Pin(rowset="assigned_to_me"),),
    )
    rollup_only = intent(entity="child-units-area", form="list", rowset="child_units")
    assert (run(USER, rollup_only).kind, run(USER, rollup_only).codes) == ("K2", ("R1",))
    assert run(("other",), intent(entity="area", form="value", measure="allowed")).kind == "K2"


def test_r2_unknown_rowset_is_k1_only_when_ambiguous():
    count = intent(entity="facilities", form="value", measure="facility-count")
    decision = run(USER, count)
    assert (decision.codes, {p.rowset for p in decision.choices}) == (
        ("R2",),
        {"assigned_to_me", "whole_unit"},
    )
    single = run(USER, intent(entity="area", form="value", measure="allowed"))
    assert (single.kind, single.plan.rowset) == ("answer", "whole_unit")


@pytest.mark.parametrize(
    "question",
    [
        "Cơ sở của cả xã",
        "TOÀN XÃ có mấy cơ sở",
        "Liệt kê tất cả cơ sở của xã",
        "Cho tôi danh sách toàn bộ trụ sở của xã mình",
        "Tất cả cơ sở trong xã",
        # "của mình" sau từ gọi đơn vị là xã của người hỏi, không phải phần được giao.
        "Liệt kê tất cả cơ sở trong xã của mình",
        # Từ mở rộng đi liền từ gọi đơn vị thắng cụm thu hẹp: câu tự mâu thuẫn thì hỏi lại.
        "Tất cả cơ sở của toàn xã mà tôi phụ trách",
    ],
)
def test_w1_whole_unit_question_with_assigned_rows_is_k1(question):
    mine = intent(entity="facilities", form="list", rowset="assigned_to_me")
    assert run(USER, mine, question).codes == ("W1",)


@pytest.mark.parametrize(
    "question",
    [
        # Lượt soát bộ câu đo (#315): "tất cả" ở đây bổ nghĩa cho phần được giao, không cho cả xã.
        "Liệt kê tất cả cơ sở tôi phụ trách",
        "Toàn bộ cơ sở của tôi",
        "Tất cả cơ sở của xã giao cho tôi",
        "Các cơ sở giao cho tôi",
        # "Tất cả" mà không có cụm chỉ cả đơn vị: trả lời, dòng phạm vi nói rõ "không phải toàn xã".
        "Liệt kê tất cả cơ sở",
    ],
)
def test_w1_question_narrowed_to_asker_is_answered(question):
    mine = intent(entity="facilities", form="list", rowset="assigned_to_me")
    assert run(USER, mine, question).codes == ("A1",)


def test_w1_skipped_after_rowset_pin():
    # Người hỏi đã bấm "chỉ các cơ sở giao cho bạn": không hỏi lại lần nữa, dù câu vẫn nói cả xã.
    mine = intent(entity="facilities", form="list", rowset="assigned_to_me")
    pinned = run(USER, mine, "Liệt kê tất cả cơ sở của xã", pin=Pin(rowset="assigned_to_me"))
    assert pinned.codes == ("A1", "A3")


def test_broadening_folds_accents_and_unit_noun():
    # Bộ từ của luật X3 vẫn rộng: lời giải thích có "tất cả cơ sở" khi chỉ đọc phần được giao là sai.
    assert broadening("TOÀN XÃ có mấy cơ sở", "xã")
    assert broadening("tat ca co so", "xã")
    assert broadening("tất cả cơ sở tôi phụ trách", "xã")
    assert asks_whole_unit("TOÀN ĐƠN VỊ có mấy cơ sở", None)
    assert not asks_whole_unit("toàn văn quy định của xã", "xã")
    assert not broadening("cơ sở của tôi", "xã")
    assert not broadening("toàn văn quy định", "xã")


def test_w2_sub_units_question_never_answers_with_own_unit():
    # Lượt chạy thật: leader.tinh hỏi "các xã", mô hình chọn số của chính tỉnh (whole_unit).
    asked = intent(entity="area", form="value", measure="excess", rowset="whole_unit")
    for question in (
        "Tổng diện tích vượt của các xã là bao nhiêu?",
        "Diện tích vượt toàn tỉnh?",
        "Xã trực thuộc",
    ):
        decision = run(LEADER, asked, question, units=PROVINCE)
        assert (decision.kind, decision.codes) == ("K1", ("W2",)), question
        assert {p.rowset for p in decision.choices} == {"child_units", "whole_unit"}
    # Người không có tập dòng của đơn vị con: ngoài phạm vi, không trả số của chính đơn vị.
    assert run(MANAGER, asked, "Các xã cấp dưới vượt bao nhiêu?").codes == ("W2",)
    assert run(MANAGER, asked, "Các xã cấp dưới vượt bao nhiêu?").kind == "K2"
    # Câu không nói tới đơn vị con, hay người hỏi đã bấm chọn: trả lời.
    assert run(LEADER, asked, "Tỉnh mình vượt bao nhiêu?", units=PROVINCE).codes == ("A1",)
    pinned = run(LEADER, asked, "các xã", units=PROVINCE, pin=Pin(rowset="whole_unit"))
    assert pinned.codes == ("A1", "A3")


def test_t1_disagreement_is_k1_only_when_on():
    asked = intent(entity="area", form="value", measure="allowed", rowset="whole_unit")
    assert run(USER, asked, disagree=True).codes == ("T1",)
    assert differs(asked, {**asked, "rowset": "assigned_to_me"})
    assert differs(asked, None)
    assert not differs({**asked, "units": ["Xã A"]}, {**asked, "units": ["xa a"]})


def test_a1_runs_with_role_serving_rowset():
    plan = run(MANAGER, intent(entity="facilities", form="list", rowset="whole_unit")).plan
    assert (plan.role, plan.rowset) == ("manager", "whole_unit")
    mine = intent(entity="facilities", form="list", rowset="assigned_to_me")
    plan = run(MANAGER, mine, "Liệt kê cơ sở tôi phụ trách").plan
    assert (plan.role, plan.rowset) == ("user", "assigned_to_me")
    # Nhiều vai trò cùng nhận cả xã: chạy bằng manager, rồi tenant_admin, rồi user, không theo thứ tự chữ cái.
    assert preferred(("user", "tenant_admin", "rollup_reader", "manager")) == [
        "manager",
        "tenant_admin",
        "user",
        "rollup_reader",
    ]


@pytest.mark.parametrize(
    ("question", "rowset"),
    [
        # Lãnh đạo xã chưa được giao cơ sở nào (manager.b): "mình" đi sau từ gọi đơn vị là cả xã.
        ("Xã mình có những cơ sở nào?", "assigned_to_me"),
        ("Liệt kê các cơ sở nhà đất của xã", "assigned_to_me"),
        ("Có những cơ sở nào?", UNKNOWN_ROWSET),
        ("Cơ sở của toàn xã", "assigned_to_me"),
    ],
)
def test_question_without_owner_is_whole_unit_with_broadest_role(question, rowset):
    asked = intent(entity="facilities", form="list", rowset=rowset)
    decision = run(MANAGER, asked, question)
    assert (decision.kind, decision.plan.role, decision.plan.rowset) == ("answer", "manager", "whole_unit")
    admin = run(("tenant_admin", "user"), asked, question).plan
    assert (admin.role, admin.rowset) == ("tenant_admin", "whole_unit")
    # Cán bộ không có cả xã ở thực thể này: giữ phần được giao, W1 vẫn hỏi lại câu nói cả xã.
    kept = run(USER, asked, question)
    assert kept.plan is None or kept.plan.rowset == "assigned_to_me"
    assert kept.codes == (("W1",) if question == "Cơ sở của toàn xã" else ("A1",))


@pytest.mark.parametrize(
    "question", ["Mình phụ trách những cơ sở nào?", "Cơ sở giao cho tôi", "Liệt kê cơ sở của tôi"]
)
def test_question_narrowed_to_asker_stays_assigned_for_manager(question):
    for rowset in (UNKNOWN_ROWSET, "assigned_to_me"):
        plan = run(MANAGER, intent(entity="facilities", form="list", rowset=rowset), question).plan
        assert (plan.role, plan.rowset) == ("user", "assigned_to_me"), rowset
    # Tập dòng cả đơn vị mô hình đã chọn thì giữ: chữ chỉ điền chỗ trống hay mở rộng, không thu hẹp.
    kept = run(MANAGER, intent(entity="facilities", form="list", rowset="whole_unit"), question).plan
    assert (kept.role, kept.rowset) == ("manager", "whole_unit")


@pytest.mark.parametrize(
    "question", ["Xã mình quản lý những cơ sở nào?", "Đơn vị của tôi có những cơ sở nào?"]
)
def test_unit_word_before_me_is_the_whole_unit(question):
    for rowset in ("whole_unit", "assigned_to_me", UNKNOWN_ROWSET):
        plan = run(MANAGER, intent(entity="facilities", form="list", rowset=rowset), question).plan
        assert (plan.role, plan.rowset) == ("manager", "whole_unit"), rowset


def test_wording_never_skips_r2_when_child_units_are_offered():
    # Lãnh đạo tỉnh: "area" và ứng viên A2 "child-units-area" cùng số đo, hai tập dòng; vẫn hỏi lại (R2).
    asked = intent(entity="area", form="value", measure="allowed")
    decision = run(LEADER, asked, "Diện tích được phép là bao nhiêu?", units=PROVINCE)
    assert (decision.kind, decision.codes) == ("K1", ("R2",))


def test_wording_never_overrides_pinned_rowset():
    # Nút "Chỉ các cơ sở giao cho bạn" của lời hỏi lại phải trả đúng phần được giao, cả với lãnh đạo.
    asked = intent(entity="facilities", form="list", rowset="whole_unit")
    pinned = run(MANAGER, asked, "Xã mình có những cơ sở nào?", pin=Pin(rowset="assigned_to_me"))
    assert (pinned.codes, pinned.plan.role, pinned.plan.rowset) == (("A1", "A3"), "user", "assigned_to_me")


def test_a2_switches_to_entity_with_same_measure_and_filters():
    # Ví dụ của #318: "Xã mình có mấy cơ sở dôi dư?" với user đọc số của cả xã ở view tổng hợp.
    asked = intent(
        entity="facilities", form="value", measure="facility-count", filters=SURPLUS, rowset="whole_unit"
    )
    decision = run(USER, asked)
    assert (decision.kind, decision.codes) == ("answer", ("A2",))
    assert (decision.plan.fitted.entity.id, decision.plan.role) == ("facility-status", "user")
    # Lọc theo tên: view tổng hợp không có chiều đó, nên không đổi được thực thể.
    named = {**asked, "filters": [{"dimension": "name", "value": "Trụ sở"}]}
    assert run(USER, named).codes == ("R1",)


def test_a3_pin_replaces_model_choice_but_not_rules():
    asked = intent(entity="facilities", form="list", rowset="whole_unit")
    assert run(USER, asked, pin=Pin(rowset="assigned_to_me")).codes == ("A1", "A3")
    # Nút không mở rộng quyền: ghim tập dòng người hỏi không có vẫn bị R1.
    assert run(USER, asked, pin=Pin(rowset="child_units")).codes == ("R1",)
    # Ghim thực thể chỉ trả số mà ý định không có số đo: vẫn là ý định không khớp thực thể.
    assert run(USER, intent(kind="unclear"), pin=Pin(entity="area")).codes == ("V2",)
    picked = intent(kind="unclear", form="value", measure="allowed")
    assert run(USER, picked, pin=Pin(entity="area")).codes == ("A1", "A3")


def test_example_layer_threshold_entity_is_whole_unit():
    asked = intent(entity="items", form="value", measure="item-count", rowset="whole_unit")
    decision = decide(EXAMPLE, ("user",), asked, "Đơn vị có bao nhiêu đối tượng?", UNITS)
    assert (decision.codes, decision.plan.fitted.entity.id) == (("A2",), "groups")


@pytest.mark.parametrize(
    "roles", [ROLES["user"], ROLES["manager"], ROLES["leader"], ("tenant_admin",), ("x",)]
)
def test_answered_scope_always_matches_role_in_token(roles):
    entities = list(FACILITIES.entities.values())
    for entity, rowset in itertools.product(entities, [*ROWSETS, UNKNOWN_ROWSET]):
        for form, measure in [("list", None), *(("value", m.id) for m in entity.measures)]:
            asked = intent(entity=entity.id, form=form, measure=measure, rowset=rowset, time=NO_TIME)
            decision = run(roles, asked, units=PROVINCE)
            if decision.kind != "answer":
                assert decision.plan is None
                continue
            plan = decision.plan
            assert plan.role in roles
            assert plan.fitted.entity.rowsets[plan.role] == plan.rowset
            # Tập dòng của mô hình chỉ đổi khi nó để trống, hay khi câu không nói phần của ai và chính thực
            # thể đó cho vai trò trong token cả đơn vị (by_wording).
            widened = rowset == "assigned_to_me" and plan.rowset == "whole_unit"
            assert rowset in (UNKNOWN_ROWSET, plan.rowset) or (widened and plan.fitted.entity is entity)
            if plan.fitted.entity is not entity:
                assert plan.fitted.measure.id == measure and decision.codes == ("A2",)


def test_fold_strips_parentheses_accents_and_d():
    assert fold("Xã Thanh Đông (Tỉnh Thanh Lam)") == "xa thanh dong"
