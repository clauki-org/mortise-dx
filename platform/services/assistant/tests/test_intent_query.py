# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử bộ dựng câu, kiểm tenant từng dòng và câu theo mẫu của ADR 0084: câu dựng ra qua guard, đọc cột
# phạm vi, thoát ký tự của `contains`, lọc qua quan hệ; dòng lệch tenant là E2; số đo dưới `min_group_size` là
# K2 (E4); chạm trần số dòng thì không nói số (E3); dòng phạm vi theo tập dòng đã chạy và số dòng thật.

import httpx
import pytest
from graphql import parse

from app import guard, intent_answer, intent_query
from app.intent_query import LIMIT, Result, ScopeBreach
from app.intent_rules import Decision, Pin, decide
from app.retrieval import Caller
from tests.intent_cases import EXAMPLE, FACILITIES, PROVINCE, ROLES, UNITS, intent
from tests.passages import USER_A

SURPLUS = [{"dimension": "status", "value": "surplus"}]


def plan_of(asked, roles=ROLES["manager"], package=FACILITIES, units=UNITS, question="Câu hỏi"):
    decision = decide(package, roles, asked, question, units)
    assert decision.kind == "answer", decision
    return decision.plan


def checked(plan, package=FACILITIES):
    query = intent_query.build(plan)
    guard.check(query, intent_query.allowlist(package, plan))
    return query


def test_list_query_reads_scope_and_declared_columns_and_passes_guard():
    plan = plan_of(intent(entity="facilities", form="list", filters=SURPLUS, rowset="whole_unit"))
    query = checked(plan)
    assert query == (
        'query { app_facilities_commune_facilities(where: {status: {_eq: "surplus"}}, limit: 100) '
        "{ tenant_id code name address status } }"
    )


def test_contains_escapes_like_wildcards():
    asked = intent(entity="facilities", form="list", filters=[{"dimension": "name", "value": 'a%_"b\\'}])
    query = checked(plan_of({**asked, "rowset": "whole_unit"}))
    assert '_ilike: "%a\\\\%\\\\_\\"b\\\\\\\\%"' in query
    parse(query)


def test_via_join_and_time_span_pass_guard():
    asked = intent(
        entity="items",
        form="list",
        filters=[{"dimension": "group", "value": "Nhóm 1"}, {"dimension": "status", "value": "Đang mở"}],
        time={"field": "created-on", "from": "2026-01-01", "to": "2026-03-31"},
        rowset="whole_unit",
    )
    query = checked(plan_of(asked, package=EXAMPLE), EXAMPLE)
    assert '_and: [{group: {name: {_eq: "Nhóm 1"}}}, {status: {_eq: "open"}}' in query
    assert '{created_at: {_gte: "2026-01-01", _lt: "2026-04-01"}}' in query


def test_measure_columns_are_read():
    plan = plan_of(intent(entity="facility-status", form="value", measure="clear-area", rowset="whole_unit"))
    assert intent_query.columns(plan) == ["tenant_id", "clear_area_m2"]
    checked(plan)


def test_rows_with_other_tenant_are_e2():
    plan = plan_of(intent(entity="facilities", form="list", rowset="whole_unit"))
    intent_query.check_scope(USER_A, plan.fitted.entity, [{"tenant_id": "xa-a"}])
    with pytest.raises(ScopeBreach):
        intent_query.check_scope(USER_A, plan.fitted.entity, [{"tenant_id": "xa-a"}, {"tenant_id": "xa-b"}])
    with pytest.raises(ScopeBreach):
        intent_query.check_scope(USER_A, plan.fitted.entity, [{"code": "no scope column"}])


def test_child_units_scope_is_parent_tenant():
    asked = intent(entity="child-units-area", form="list", rowset="child_units")
    plan = plan_of(asked, ROLES["leader"], units=PROVINCE)
    assert plan.role == "rollup_reader"
    assert intent_query.columns(plan)[0] == "parent_tenant_id"


def compose(plan, rows, capped=False, codes=None):
    result = Result("query { x }", rows, capped)
    return intent_answer.compose(
        plan, result, FACILITIES, UNITS.own, None, codes if codes is not None else ["A1"]
    )


def test_assigned_rows_answer_states_narrow_scope_first():
    # Ví dụ của #320: kết quả từ nguồn hẹp hơn cả đơn vị thì câu đầu nói rõ.
    plan = plan_of(intent(entity="facilities", form="list", rowset="assigned_to_me"), ROLES["user"])
    answer = compose(plan, [{"tenant_id": "xa-a", "code": "CS-1"}, {"tenant_id": "xa-a", "code": "CS-2"}])
    assert answer.scope == "Phạm vi: Xã Thanh Đông. Đây chỉ là 2 cơ sở giao cho bạn, không phải toàn xã."
    assert answer.answer.splitlines()[0] == answer.scope
    assert answer.evidence.rowset == "assigned_to_me"
    assert [c.key for c in answer.tables[0].columns] == ["code", "name", "address", "status"]


def test_choice_columns_show_labels_not_stored_codes():
    plan = plan_of(intent(entity="facilities", form="list", rowset="whole_unit"))
    rows = [
        {"tenant_id": "xa-a", "code": "CS-1", "status": "surplus"},
        {"tenant_id": "xa-a", "code": "CS-2", "status": "in_use"},
        # Giá trị chưa khai trong lớp ngữ nghĩa (dữ liệu cũ) giữ nguyên, không thành ô trống.
        {"tenant_id": "xa-a", "code": "CS-3", "status": "legacy"},
    ]
    assert [r["status"] for r in compose(plan, rows).tables[0].rows] == ["Dôi dư", "Đang sử dụng", "legacy"]


def test_no_assigned_rows_says_so_without_sounding_like_a_permission_error():
    mine = intent(entity="facilities", form="list", rowset="assigned_to_me")
    plan = plan_of(mine, ROLES["manager"], question="Cơ sở tôi phụ trách")
    result = Result("query { x }", [], False)
    hinted = intent_answer.compose(plan, result, FACILITIES, UNITS.own, None, ["A1"], ROLES["manager"])
    assert hinted.scope == (
        'Phạm vi: Xã Thanh Đông. Bạn chưa được giao cơ sở nào; hỏi "toàn xã" để xem mọi cơ sở của xã.'
    )
    # Cán bộ không đọc được cả xã ở thực thể này: không gợi một câu hỏi chỉ dẫn tới lời hỏi lại.
    plain = intent_answer.compose(plan, result, FACILITIES, UNITS.own, None, ["A1"], ROLES["user"])
    assert plain.scope == "Phạm vi: Xã Thanh Đông. Bạn chưa được giao cơ sở nào."


def test_whole_unit_sum_answer():
    asked = intent(entity="facility-status", form="value", measure="clear-area", filters=SURPLUS)
    plan = plan_of({**asked, "rowset": "whole_unit"}, ROLES["user"])
    answer = compose(
        plan, [{"tenant_id": "xa-a", "clear_area_m2": 1000.5}, {"tenant_id": "xa-a", "clear_area_m2": 20}]
    )
    assert answer.answer == (
        "Phạm vi: Xã Thanh Đông, toàn xã.\nDiện tích thông thủy (Tình trạng: Dôi dư): 1.020,5 m²."
    )
    assert (answer.tables, answer.decision.codes, answer.evidence.filters) == (
        [],
        ["A1"],
        ["Tình trạng: Dôi dư"],
    )


def test_row_count_measure_counts_rows_read():
    plan = plan_of(intent(entity="facilities", form="value", measure="facility-count", rowset="whole_unit"))
    answer = compose(plan, [{"tenant_id": "xa-a"}] * 3)
    assert answer.answer.endswith("Số cơ sở: 3.")


def test_capped_rows_give_no_count_e3():
    plan = plan_of(
        intent(entity="facilities", form="value", measure="facility-count", rowset="assigned_to_me"),
        question="Tôi phụ trách mấy cơ sở?",
    )
    codes = ["A1"]
    answer = compose(plan, [{"tenant_id": "xa-a"}] * LIMIT, capped=True, codes=codes)
    assert codes == ["A1", "E3"]
    assert "Đây chỉ là các cơ sở giao cho bạn" in answer.scope
    assert str(LIMIT) not in answer.answer and intent_answer.CAPPED in answer.answer
    assert len(answer.tables[0].rows) == LIMIT


def test_group_below_threshold_is_k2_e4():
    plan = plan_of(
        intent(entity="groups", form="value", measure="item-count", rowset="whole_unit"), ("user",), EXAMPLE
    )
    result = Result("query { x }", [{"tenant_id": "xa-a", "item_count": 2}], False)
    answer = intent_answer.compose(plan, result, EXAMPLE, UNITS.own, None, ["A1"])
    assert (answer.outcome, answer.reason, answer.decision.codes) == (
        "refused",
        intent_answer.K2,
        ["A1", "E4"],
    )
    assert answer.tables == [] and answer.answer is None
    enough = Result(
        "query { x }", [{"tenant_id": "xa-a", "item_count": 2}, {"tenant_id": "xa-a", "item_count": 1}], False
    )
    assert intent_answer.compose(plan, enough, EXAMPLE, UNITS.own, None, ["A1"]).outcome == "data"


@pytest.mark.parametrize(("value", "text"), [(1000, "1.000"), (1234.5, "1.234,5"), (0.25, "0,25"), (7, "7")])
def test_vietnamese_numbers(value, text):
    assert intent_answer.number(value) == text


def test_time_upper_bound_keeps_the_whole_last_day():
    asked = intent(
        entity="items",
        form="list",
        time={"field": "created-on", "from": None, "to": "2026-12-31"},
        rowset="whole_unit",
    )
    query = checked(plan_of(asked, package=EXAMPLE), EXAMPLE)
    assert '{created_at: {_lt: "2027-01-01"}}' in query and "_lte" not in query


def test_unit_names_are_read_with_caller_token_and_role_serving_entity(monkeypatch):
    calls = []

    class Fake:
        def post(self, url, json, headers):
            calls.append((json["query"], headers))
            rows = [{"tenant_name": name} for name in PROVINCE.readable()] + [{"tenant_name": None}]
            return httpx.Response(200, json={"data": {"app_facilities_commune_area_rollup": rows}})

    monkeypatch.setattr(intent_query, "_client", Fake())
    leader = Caller(sub="l", tenant="tinh-mau", token="token-of-leader", roles=ROLES["leader"])  # noqa: S106
    assert intent_query.unit_names(leader, FACILITIES) == PROVINCE.readable()
    ((query, headers),) = calls
    assert query == "query { app_facilities_commune_area_rollup(limit: 100) { tenant_name } }"
    assert headers == {"Authorization": "Bearer token-of-leader", "X-Hasura-Role": "rollup_reader"}
    # Người không có vai trò ở thực thể có chiều tên đơn vị thì không đọc gì.
    assert intent_query.unit_names(USER_A, FACILITIES) == () and len(calls) == 1


def test_zero_rows_give_no_number_e5_and_province_scope_is_not_package_noun():
    # Lượt chạy thật: leader.tinh nhận "Phạm vi: Tỉnh Thanh Lam, toàn xã. ...: 0 m²" từ view không có dòng
    # nào.
    asked = intent(entity="area", form="value", measure="excess", rowset="whole_unit")
    plan = plan_of(asked, ROLES["leader"], units=PROVINCE, question="Tỉnh mình vượt bao nhiêu?")
    codes = ["A1"]
    result = Result("query { x }", [], False)
    answer = intent_answer.compose(plan, result, FACILITIES, PROVINCE.own, None, codes)
    assert answer.scope == "Phạm vi: Tỉnh Thanh Lam, toàn đơn vị."
    assert answer.answer.endswith(intent_answer.EMPTY) and "0" not in answer.answer
    assert codes == ["A1", "E5"] and answer.decision.codes == ["A1", "E5"]
    # Hàng có mà ô trống cũng vậy; đếm dòng (kind: rows) thì 0 vẫn là số thật.
    nulls = Result("query { x }", [{"tenant_id": "tinh-mau", "excess_m2": None}], False)
    assert intent_answer.compose(plan, nulls, FACILITIES, PROVINCE.own, None, ["A1"]).answer.endswith(
        intent_answer.EMPTY
    )
    rows = plan_of(intent(entity="facilities", form="value", measure="facility-count", rowset="whole_unit"))
    assert compose(rows, []).answer.endswith("Số cơ sở: 0.")


def test_k1_without_buttons_says_how_to_name_the_scope():
    # T1 không có nút: lời hỏi lại phải nói cách hỏi lại, câu ví dụ theo tập dòng vai trò nhận được.
    two = intent(entity="facilities", form="list", rowset="whole_unit")
    decision = decide(FACILITIES, ROLES["manager"], two, "Có những cơ sở nào?", UNITS, disagree=True)
    assert (decision.kind, decision.choices) == ("K1", ())
    refused = intent_answer.refusal(decision, FACILITIES, UNITS.own, "Cơ sở", None, ROLES["manager"])
    assert refused.reason == (
        "Trợ lý chưa chắc bạn hỏi trong phạm vi nào. Hãy hỏi lại và nêu rõ phạm vi, ví dụ: "
        '"Có những cơ sở nào giao cho tôi?" hay "Có những cơ sở nào của Xã Thanh Đông?".'
    )


def test_k1_for_a_leader_names_own_unit_and_sub_units():
    decision = Decision("K1", ("R2",), None, (Pin(rowset="whole_unit"), Pin(rowset="child_units")))
    refused = intent_answer.refusal(decision, FACILITIES, PROVINCE.own, "Cơ sở", None, ROLES["leader"])
    assert refused.reason.endswith(
        'ví dụ: "Có những cơ sở nào của Tỉnh Thanh Lam?" hay "Có những cơ sở nào của các xã cấp dưới?".'
    )


def test_k1_without_a_known_entity_names_what_can_be_asked():
    unknown = {**intent(entity="facilities", form="list"), "entity": None}
    decision = decide(FACILITIES, ROLES["user"], unknown, "Cái đó thì sao?", UNITS)
    assert decision.kind == "K1"
    refused = intent_answer.refusal(decision, FACILITIES, UNITS.own, "dòng", None, ROLES["user"])
    assert "Hãy hỏi lại và nêu rõ dữ liệu cần xem, ví dụ:" in refused.reason
    assert '"Có những cơ sở nào?"' in refused.reason
    assert "—" not in refused.reason and "·" not in refused.reason
