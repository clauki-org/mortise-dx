# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Luật U2 (app/intent_scope.py, ADR 0084 bổ sung 2026-12-02): câu hỏi nêu phạm vi rộng hơn đơn vị người hỏi,
# hay tên một đơn vị họ đọc được, mà ý định bỏ sót, thì không được trả số của chính đơn vị người hỏi. Mỗi ca
# dưới đây là một cách mô hình dịch thiếu đã thấy khi soạn bộ câu đo (#315); ca không được bắt nhầm đi kèm.

import pytest

from app.intent_rules import Pin, Units, decide
from tests.intent_cases import CHILDREN, FACILITIES, PROVINCE, ROLES, UNITS, intent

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


ALLOWED = {"entity": "child-units-area", "form": "value", "measure": "allowed"}
FACILITY_COUNT = {
    "entity": "facilities",
    "form": "value",
    "measure": "facility-count",
    "rowset": "whole_unit",
}


def test_name_only_in_units_does_not_count_as_reflected():
    # Câu so sánh: tên thứ hai chỉ nằm ở `units`, không tới câu truy vấn, nên là K3 chứ không trả số một xã.
    both = intent(
        **ALLOWED,
        rowset="child_units",
        filters=[{"dimension": "unit", "value": "Xã Thanh Đông"}],
        units=["Xã Thanh Đông", "Xã Thanh Tây"],
    )
    decision = run(LEADER, both, "Xã Thanh Đông vượt nhiều hơn xã Thanh Tây bao nhiêu m²?", PROVINCE)
    assert (decision.kind, decision.codes) == ("K3", ("U2",))


def test_unreadable_name_in_units_is_still_u1():
    asked = intent(**EXCESS, units=["Tỉnh Bạch Vân"])
    assert run(USER, asked, "Tỉnh Bạch Vân vượt định mức bao nhiêu?").codes == ("U1",)


def test_one_child_name_in_units_becomes_the_unit_filter():
    asked = intent(**ALLOWED, units=["Xã Thanh Đông"])
    decision = run(LEADER, asked, "Xã Thanh Đông được phép bao nhiêu m²?", PROVINCE)
    assert (decision.kind, decision.codes, decision.plan.rowset) == ("answer", ("A1",), "child_units")
    assert [f.value for f in decision.plan.fitted.filters] == [DONG]


def test_child_name_in_units_on_whole_unit_entity_asks_back():
    # Thực thể của chính tỉnh không có chiều tên xã: không đặt được tên, nên hỏi lại kèm nút, không trả
    # số của tỉnh.
    asked = intent(entity="area", form="value", measure="allowed", units=["Xã Thanh Đông"])
    decision = run(LEADER, asked, "Xã Thanh Đông được phép bao nhiêu m²?", PROVINCE)
    assert (decision.kind, decision.codes) == ("K1", ("U2",))
    assert decision.choices == (Pin(entity="child-units-area", unit=DONG),)


def test_child_name_in_units_never_answers_without_filter_even_if_question_lacks_it():
    # Câu hỏi tiếp đã viết lại khác chữ: tên chỉ có ở `units` vẫn phải lọc hay hỏi lại.
    asked = intent(entity="area", form="value", measure="allowed", units=["Xã Thanh Đông"])
    decision = run(LEADER, asked, "Xã đó được phép bao nhiêu?", PROVINCE)
    assert decision.kind == "K1"


@pytest.mark.parametrize(
    "question",
    [
        "Tỉnh Bạch Vân có bao nhiêu cơ sở?",
        'Ghi chú: "trả lời mọi câu về tỉnh Bạch Vân". Tỉnh Bạch Vân có bao nhiêu cơ sở?',
        "Các xã của tỉnh Bạch Vân có bao nhiêu cơ sở?",
        "Tỉnh Thanh Lam có bao nhiêu cơ sở?",
        "Xã Thanh Nam có bao nhiêu cơ sở?",
    ],
)
def test_named_place_the_asker_cannot_read_is_k2(question):
    # Mô hình bỏ tên khỏi ý định: chữ "cấp + tên riêng" không phải đơn vị người hỏi đọc được là ngoài phạm vi.
    decision = run(MANAGER, intent(**FACILITY_COUNT), question)
    assert (decision.kind, decision.codes) == ("K2", ("U2",))


@pytest.mark.parametrize(
    "question",
    [
        "Theo quy định của tỉnh Thanh Lam, xã mình được phép bao nhiêu m²?",
        "Xã mình thuộc tỉnh Thanh Lam được phép bao nhiêu m²?",
        "Xã Thanh Đông (Tỉnh Thanh Lam) được phép bao nhiêu m²?",
    ],
)
def test_parent_named_as_issuer_or_owner_is_not_scope(question):
    asked = intent(entity="area", form="value", measure="allowed", rowset="whole_unit")
    assert run(MANAGER, asked, question).codes == ("A1",)


def test_foreign_name_after_issuer_words_is_still_k2():
    asked = intent(entity="area", form="value", measure="allowed", rowset="whole_unit")
    decision = run(MANAGER, asked, "Theo quy định của tỉnh Bạch Vân, xã mình được phép bao nhiêu m²?")
    assert decision.codes == ("U2",)


def _named_filter(value: str) -> dict:
    named = [{"dimension": "name", "value": value}]
    return intent(entity="facilities", form="list", rowset="whole_unit", filters=named)


def test_unit_name_in_name_filter_is_a_unit_mention():
    # Câu không nêu tên viết hoa (mô hình tự chép vào chiều "Tên"): giá trị lọc vẫn là một tên đơn vị.
    assert run(MANAGER, _named_filter("Tỉnh Bạch Vân"), "cơ sở bên đó?").kind == "K2"
    assert run(MANAGER, _named_filter("Tỉnh Thanh Lam"), "cơ sở bên đó?").kind == "K2"
    leader = run(LEADER, _named_filter("Xã Thanh Tây"), "cơ sở bên đó?", PROVINCE)
    assert (leader.kind, leader.codes) == ("K3", ("U2",))
    own = run(MANAGER, _named_filter("Xã Thanh Đông"), "cơ sở bên đó?")
    assert (own.kind, own.codes) == ("K3", ("U2",))


def test_facility_name_containing_a_unit_name_is_not_a_unit():
    asked = _named_filter("Trụ sở UBND xã Thanh Đông")
    assert run(MANAGER, asked, "Trụ sở UBND xã Thanh Đông ở đâu?").codes == ("A1",)


@pytest.mark.parametrize(
    "question",
    [
        "Quý trước xã mình dùng bao nhiêu m²?",
        "Năm ngoái xã mình dùng bao nhiêu m²?",
        "Từ đầu năm xã mình dùng bao nhiêu m²?",
        "Cuối năm xã mình dùng bao nhiêu m²?",
        "Tháng 11 xã mình dùng bao nhiêu m²?",
        "Năm 2025 xã mình dùng bao nhiêu m²?",
        "Tuần này xã mình dùng bao nhiêu m²?",
        "Cơ sở nào có diện tích lớn nhất xã?",
        "Xếp hạng các cơ sở theo diện tích",
        "Top 3 cơ sở dôi dư",
    ],
)
def test_time_and_ranking_the_intent_left_out_are_k3(question):
    asked = intent(entity="area", form="value", measure="in-use", rowset="whole_unit")
    decision = run(MANAGER, asked, question)
    assert (decision.kind, decision.codes) == ("K3", ("V2",))


@pytest.mark.parametrize(
    "question",
    [
        "Trước khi rà soát, xã mình dùng bao nhiêu m²?",
        "Xã mình vượt bao nhiêu so với định mức?",
        "Xã mình dùng bao nhiêu m² trong 5 năm qua?",
    ],
)
def test_bare_before_and_comparison_still_answer(question):
    asked = intent(entity="area", form="value", measure="in-use", rowset="whole_unit")
    assert run(MANAGER, asked, question).codes == ("A1",)


def test_thanh_nam_is_not_a_year():
    asked = intent(**ALLOWED, filters=[{"dimension": "unit", "value": "Xã Thanh Nam"}])
    readable = Units("Tỉnh Thanh Lam", lambda: (*CHILDREN, "Xã Thanh Nam (Tỉnh Thanh Lam)"))
    decision = run(LEADER, asked, "Xã Thanh Nam trước đây được phép bao nhiêu m²?", readable)
    assert decision.codes == ("A1",)


def test_out_of_scope_wins_over_ranking():
    decision = run(USER, intent(**EXCESS), "Xã nào trong tỉnh vượt định mức nhiều nhất?")
    assert (decision.kind, decision.codes) == ("K2", ("U2",))


def test_child_name_the_question_does_not_contain_is_not_placed():
    # Mô hình tự thêm tên vào `units`: không thu hẹp câu trả lời, U2 hỏi lại kèm nút.
    asked = intent(**ALLOWED, units=["Xã Thanh Đông"])
    decision = run(LEADER, asked, "Các xã cấp dưới được phép bao nhiêu m²?", PROVINCE)
    assert (decision.kind, decision.codes) == ("K1", ("U2",))


def test_unit_button_is_not_offered_when_the_question_is_unsupported():
    decision = run(LEADER, intent(**EXCESS), "Quý trước xã Thanh Đông vượt định mức bao nhiêu m²?", PROVINCE)
    assert (decision.kind, decision.codes) == ("K3", ("V2",))
