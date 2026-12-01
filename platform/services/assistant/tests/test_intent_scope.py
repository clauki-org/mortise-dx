# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Luật U2 (app/intent_scope.py, ADR 0084 bổ sung 2026-12-02): câu hỏi nêu phạm vi rộng hơn đơn vị người hỏi,
# hay tên một đơn vị họ đọc được, mà ý định bỏ sót, thì không được trả số của chính đơn vị người hỏi. Mỗi ca
# dưới đây là một cách mô hình dịch thiếu đã thấy khi soạn bộ câu đo (#315); ca không được bắt nhầm đi kèm.

import pytest

from app.intent_rules import Pin, decide
from tests.intent_cases import FACILITIES, PROVINCE, ROLES, UNITS, intent

USER, MANAGER, LEADER = ROLES["user"], ROLES["manager"], ROLES["leader"]
DONG = "Xã Thanh Đông (Tỉnh Thanh Lam)"
EXCESS = {"entity": "area", "form": "value", "measure": "excess", "rowset": "whole_unit"}


def run(roles, asked, question, units=UNITS, pin=None):
    return decide(FACILITIES, roles, asked, question, units, pin)


@pytest.mark.parametrize(
    "question",
    [
        "Toàn tỉnh vượt định mức bao nhiêu m²?",
        "Cả tỉnh vượt định mức bao nhiêu m²?",
        "Xã mình đứng thứ mấy trong tỉnh về phần vượt?",
        "Cả nước vượt định mức bao nhiêu m²?",
        "Toàn quốc vượt định mức bao nhiêu m²?",
    ],
)
def test_wider_scope_left_out_of_intent_is_k2(question):
    decision = run(USER, intent(**EXCESS), question)
    assert (decision.kind, decision.codes, decision.choices) == ("K2", ("U2",), ())


def test_wider_scope_from_manager_and_province_leader():
    assert run(MANAGER, intent(**EXCESS), "Các xã khác trong tỉnh vượt bao nhiêu?").codes == ("U2",)
    # Từ cấp của chính người hỏi không phải phạm vi rộng hơn: "toàn tỉnh" của người ở tỉnh do W2 xét.
    assert run(LEADER, intent(**EXCESS), "Diện tích vượt toàn tỉnh?", PROVINCE).codes == ("W2",)
    assert run(LEADER, intent(**EXCESS), "Cả nước vượt bao nhiêu?", PROVINCE).codes == ("U2",)


def test_named_child_unit_on_entity_without_unit_dimension_is_k3():
    counted = intent(
        entity="facility-status",
        form="value",
        measure="facility-count",
        filters=[{"dimension": "status", "value": "dôi dư"}],
        rowset="whole_unit",
    )
    decision = run(LEADER, counted, "Xã Thanh Đông có mấy cơ sở dôi dư?", PROVINCE)
    assert (decision.kind, decision.codes, decision.choices) == ("K3", ("U2",), ())


def test_named_child_unit_that_another_entity_serves_is_k1_with_unit_button():
    decision = run(LEADER, intent(**EXCESS), "Xã Thanh Đông vượt định mức bao nhiêu m²?", PROVINCE)
    assert (decision.kind, decision.codes) == ("K1", ("U2",))
    assert decision.choices == (Pin(entity="child-units-area", unit=DONG),)
    # Bấm nút: hỏi lại với tên đơn vị thành điều kiện lọc, tập dòng do mã chọn, bộ luật vẫn xét như mọi câu.
    pinned = run(
        LEADER, intent(**EXCESS), "Xã Thanh Đông vượt định mức bao nhiêu m²?", PROVINCE, decision.choices[0]
    )
    assert (pinned.kind, pinned.codes, pinned.plan.rowset) == ("answer", ("A1", "A3"), "child_units")
    assert [f.value for f in pinned.plan.fitted.filters] == [DONG]


def test_named_child_unit_dropped_from_sum_keeps_entity():
    summed = intent(entity="child-units-area", form="value", measure="excess", rowset="child_units")
    decision = run(LEADER, summed, "Thanh Đông vượt định mức bao nhiêu?", PROVINCE)
    assert decision.choices == (Pin(unit=DONG),)


def test_two_named_units_with_one_missing_is_k3():
    one = intent(
        entity="child-units-area",
        form="value",
        measure="excess",
        rowset="child_units",
        filters=[{"dimension": "unit", "value": "Xã Thanh Đông"}],
        units=["Xã Thanh Đông"],
    )
    decision = run(LEADER, one, "Xã Thanh Đông vượt nhiều hơn xã Thanh Tây bao nhiêu?", PROVINCE)
    assert (decision.kind, decision.codes) == ("K3", ("U2",))


@pytest.mark.parametrize(
    "question",
    [
        "Xã Thanh Đông (Tỉnh Thanh Lam) vượt định mức bao nhiêu m²?",
        "Xã Thanh Đông vượt định mức bao nhiêu m²?",
        "Xã mình vượt định mức bao nhiêu m²?",
        "Xã tôi vượt định mức bao nhiêu m²?",
        "Xã của Tỉnh Thanh Lam vượt định mức bao nhiêu?",
    ],
)
def test_own_unit_and_generic_words_are_not_u2(question):
    assert run(USER, intent(**EXCESS), question).codes == ("A1",)


def test_named_unit_already_in_intent_is_not_u2():
    asked = intent(
        entity="child-units-area",
        form="value",
        measure="allowed",
        rowset="child_units",
        filters=[{"dimension": "unit", "value": "Xã Thanh Tây"}],
    )
    assert run(LEADER, asked, "Xã Thanh Tây được phép bao nhiêu m²?", PROVINCE).codes == ("A1",)


def test_document_question_never_reaches_u2():
    asked = intent(kind="documents")
    assert run(USER, asked, "Theo quy định toàn tỉnh phải rà soát khi nào?").codes == ("V3",)
