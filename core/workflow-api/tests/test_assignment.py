# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử giao một việc cho một người cụ thể (ADR 0111): ai được giao, ai nhận được, quy tắc người lập không
# tự duyệt, và hai route với Flowable, danh bạ và thông báo giả.

import pytest
from fastapi.testclient import TestClient

from app import flowable, notify, user_store
from app.assignment import Person, check_can_assign, check_target, eligible
from app.auth import caller_from_token
from app.main import app
from app.policy import FOUR_EYES, Caller, Denied, TaskView, check_can_complete

USER_A = Caller(sub="u-a", username="user.a", tenant="xa-a", roles=frozenset({"user"}))
USER_A2 = Caller(sub="u-a2", username="user.a2", tenant="xa-a", roles=frozenset({"user"}))
MANAGER_A = Caller(
    sub="m-a",
    username="manager.a",
    tenant="xa-a",
    roles=frozenset({"user", "manager"}),
    methods=frozenset({"otp"}),
)
USER_B = Caller(sub="u-b", username="user.b", tenant="xa-b", roles=frozenset({"user"}))

PEOPLE = [
    Person("u-a", "Nguyễn Văn An", frozenset({"user"})),
    Person("u-a2", "Bùi Thị Bình", frozenset({"user"})),
    Person("m-a", "Lê Văn Cường", frozenset({"user", "manager"})),
    Person("off", "Tài khoản khóa", frozenset({"user"}), enabled=False),
    Person("admin", "Quản trị", frozenset({"tenant_admin"})),
]


def view(**changes) -> TaskView:
    base = {
        "tenant": "xa-a",
        "assignee": None,
        "candidate_groups": frozenset({"user"}),
        "category": FOUR_EYES,
        "initiator": "m-a",
    }
    return TaskView(**(base | changes))


def status(caller: Caller, task: TaskView) -> int:
    try:
        check_can_assign(caller, task)
    except Denied as error:
        return error.status
    return 200


def test_eligible_people_hold_the_step_role_are_enabled_and_are_not_the_initiator_of_four_eyes():
    assert [p.sub for p in eligible(PEOPLE, view())] == ["u-a2", "u-a"]
    assert [p.sub for p in eligible(PEOPLE, view(category=None))] == ["u-a2", "m-a", "u-a"]


def test_role_holder_assigns_an_unclaimed_task_and_holder_hands_it_on():
    assert status(USER_A, view()) == 200
    assert status(USER_A, view(assignee="u-a")) == 200


def test_someone_else_cannot_take_a_task_already_assigned_but_the_unit_manager_can():
    assert status(USER_A2, view(assignee="u-a")) == 403
    assert status(MANAGER_A, view(assignee="u-a", initiator="x")) == 200


def test_initiator_cannot_choose_who_approves_their_own_case():
    assert status(MANAGER_A, view()) == 403
    assert status(MANAGER_A, view(category=None)) == 200


def test_other_tenant_sees_not_found_and_role_outsiders_are_refused():
    assert status(USER_B, view()) == 404
    assert status(USER_A, view(candidate_groups=frozenset({"manager"}))) == 403


def test_manager_and_authority_steps_need_a_second_factor():
    password_only = Caller(sub="m-a", username="manager.a", tenant="xa-a", roles=frozenset({"manager"}))
    assert status(password_only, view(initiator="x")) == 403
    assert status(USER_A, view(authority=True)) == 403


def test_target_must_be_eligible_and_release_needs_an_assignee():
    check_target("u-a2", view(), PEOPLE)
    for target in ("m-a", "off", "admin", "stranger"):
        with pytest.raises(Denied) as error:
            check_target(target, view(), PEOPLE)
        assert error.value.status == 400
    with pytest.raises(Denied) as error:
        check_target(None, view(), PEOPLE)
    assert error.value.status == 409
    check_target(None, view(assignee="u-a"), PEOPLE)


def test_assignee_who_lost_the_step_role_cannot_complete():
    task = view(assignee="u-a", candidate_groups=frozenset({"manager"}))
    with pytest.raises(Denied) as error:
        check_can_complete(USER_A, task)
    assert error.value.status == 403
    check_can_complete(USER_A, view(assignee="u-a", initiator="x"))


@pytest.fixture
def stack(monkeypatch) -> dict:
    state: dict = {"caller": USER_A, "assignee": None, "assigned": [], "notified": []}

    def task(task_id):
        if task_id != "t1":
            return None
        return {
            "id": "t1",
            "name": "Cho phép",
            "tenantId": "xa-a",
            "taskDefinitionKey": "allow",
            "processDefinitionId": "permit:1:x",
            "processInstanceId": "p1",
            "assignee": state["assignee"],
            "category": FOUR_EYES,
            "variables": [{"name": "initiator", "value": "m-a"}],
        }

    monkeypatch.setattr(flowable, "task", task)
    monkeypatch.setattr(flowable, "candidate_groups", lambda _id: frozenset({"user"}))
    monkeypatch.setattr(flowable, "assign", lambda *args: state["assigned"].append(args))
    monkeypatch.setattr(user_store, "members", lambda _tenant: PEOPLE)
    monkeypatch.setattr(notify, "assigned", lambda raw, sub: [{"recipient": sub}])
    monkeypatch.setattr(notify, "save", lambda rows: state["notified"].extend(rows))
    monkeypatch.setitem(app.dependency_overrides, caller_from_token, lambda: state["caller"])
    return state


client = TestClient(app)


def test_people_route_lists_eligible_people(stack):
    response = client.get("/v1/workflow/tasks/t1/people")
    assert response.status_code == 200
    assert response.json() == {
        "assignee": None,
        "people": [{"sub": "u-a2", "name": "Bùi Thị Bình"}, {"sub": "u-a", "name": "Nguyễn Văn An"}],
    }
    assert client.get("/v1/workflow/tasks/nope/people").status_code == 404


def test_assign_route_gives_the_task_to_a_colleague_and_notifies_them(stack):
    response = client.put("/v1/workflow/tasks/t1/assignee", json={"assignee": "u-a2"})
    assert response.status_code == 204
    assert stack["assigned"] == [("t1", "u-a2", None)]
    assert stack["notified"] == [{"recipient": "u-a2"}]


def test_assign_route_refuses_the_initiator_as_target_and_unknown_keys(stack):
    assert client.put("/v1/workflow/tasks/t1/assignee", json={"assignee": "m-a"}).status_code == 400
    assert client.put("/v1/workflow/tasks/t1/assignee", json={"user": "u-a2"}).status_code == 422
    assert stack["assigned"] == []


def test_holder_releases_the_task_back_to_the_group(stack):
    stack["assignee"] = "u-a"
    assert client.put("/v1/workflow/tasks/t1/assignee", json={"assignee": None}).status_code == 204
    assert stack["assigned"] == [("t1", None, "u-a")]
    assert stack["notified"] == []
