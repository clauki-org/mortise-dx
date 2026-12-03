# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử thông báo trong ứng dụng (ADR 0073): câu khai trong BPMN và câu mặc định, người nhận đúng như bảng
# việc (vai trò trong tenant, tenant cha với bước phân cấp, người được giao, bỏ người lập hồ sơ ở bước bật
# người lập không tự duyệt), người lập chỉ nhận tên bước và kết quả, hồ sơ bị xóa và tài khoản dịch vụ không
# nhận gì, event_key không đổi giữa hai lần dựng. Flowable, Keycloak và CSDL được thay bằng bản giả.

import pytest

from app import db, flowable, history, keycloak, notify
from app.flowable import Definition
from app.notice import due_title, ended_title, step_title, task_title, texts_of

BPMN = b"""<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL" xmlns:mortise="https://mortise-dx/bpmn">
  <process id="p">
    <userTask id="approve" name="Duyet" mortise:notify="De nghi cho duyet"
              mortise:notify-initiator="De nghi cua ban dang duoc xem xet"/>
    <userTask id="check" name="Kiem tra"/>
    <endEvent id="ok" name="Da duyet" mortise:notify="De nghi cua ban da duoc duyet"/>
    <endEvent id="no" name="Tu choi"/>
  </process>
</definitions>"""

DEFINITION = Definition(
    decisions=frozenset(),
    authorities=frozenset(),
    nodes={
        "approve": ("task", "Duyet"),
        "check": ("task", "Kiem tra"),
        "ok": ("end", "Da duyet"),
        "no": ("end", "Tu choi"),
    },
    texts=texts_of(BPMN, "p"),
)
MEMBERS = {
    "xa-a": {
        "m-a": frozenset({"user", "manager"}),
        "m-a2": frozenset({"user", "manager"}),
        "u-a": frozenset({"user"}),
    },
    "xa-b": {"m-b": frozenset({"user", "manager"})},
    "tinh-mau": {"m-t": frozenset({"user", "manager"})},
}


def task(**overrides) -> dict:
    base = {
        "id": "t1",
        "name": "Duyet",
        "tenantId": "xa-a",
        "taskDefinitionKey": "approve",
        "processDefinitionId": "p:1:d",
        "processInstanceId": "c1",
        "assignee": None,
        "category": None,
        "dueDate": "2026-11-29T10:00:00.000+00:00",
        "variables": [{"name": "initiator", "value": "u-a"}, {"name": "comment", "value": "ý kiến kín"}],
    }
    return base | overrides


@pytest.fixture
def fakes(monkeypatch):
    state = {"groups": frozenset({"manager"}), "earlier": [], "waits": [], "children": frozenset({"xa-a"})}
    monkeypatch.setattr(flowable, "definition_of", lambda _id: DEFINITION)
    monkeypatch.setattr(flowable, "process_key", lambda _id: "p")
    monkeypatch.setattr(flowable, "candidate_groups", lambda _id: state["groups"])
    monkeypatch.setattr(history, "task_history", lambda _i: [{"id": "t1"}, *state["earlier"]])
    monkeypatch.setattr(history, "wait_history", lambda _i: state["waits"])
    monkeypatch.setattr(db, "children", lambda _t: state["children"])
    monkeypatch.setattr(keycloak, "members", lambda tenant: MEMBERS.get(tenant, {}))
    monkeypatch.setattr(
        keycloak,
        "holders",
        lambda tenant, role: frozenset(s for s, r in MEMBERS.get(tenant, {}).items() if role in r),
    )
    return state


def test_declared_and_default_texts():
    texts = DEFINITION.texts

    assert task_title(texts, "approve", "Duyet") == "De nghi cho duyet"
    assert task_title(texts, "check", "Kiem tra") == "Việc mới: Kiem tra"
    assert step_title(texts, "approve", "Duyet") == "De nghi cua ban dang duoc xem xet"
    assert step_title(texts, "check", "Kiem tra") == "Hồ sơ của bạn đã sang bước: Kiem tra"
    assert ended_title(texts, "ok", "Da duyet") == "De nghi cua ban da duoc duyet"
    assert ended_title(texts, "no", "Tu choi") == "Hồ sơ của bạn đã kết thúc: Tu choi"
    assert due_title(texts, "approve", "Duyet") == "Sắp đến hạn: De nghi cho duyet"
    assert len(task_title({}, "x", "a" * 400)) == 300


@pytest.mark.parametrize(
    "attributes",
    ['mortise:notify=""', f'mortise:notify="{"a" * 301}"'],
)
def test_bad_texts_are_refused(attributes):
    bpmn = BPMN.replace(
        b'<userTask id="check" name="Kiem tra"/>', f'<userTask id="check" {attributes}/>'.encode()
    )
    with pytest.raises(ValueError, match="mortise:notify"):
        texts_of(bpmn, "p")


def test_initiator_text_only_on_user_tasks():
    bpmn = BPMN.replace(
        b'<endEvent id="no" name="Tu choi"/>', b'<endEvent id="no" mortise:notify-initiator="x"/>'
    )
    with pytest.raises(ValueError, match="userTask"):
        texts_of(bpmn, "p")


def test_role_holders_of_the_task_tenant_are_notified(fakes):
    rows = notify.new_task(task())
    assert [(r["tenant"], r["recipient"], r["kind"]) for r in rows] == [
        ("xa-a", "m-a", "task"),
        ("xa-a", "m-a2", "task"),
    ]
    assert {r["title"] for r in rows} == {"De nghi cho duyet"}
    assert rows[0] | {"recipient": None, "key": None} == {
        "tenant": "xa-a",
        "recipient": None,
        "kind": "task",
        "process": "p",
        "case": "c1",
        "task": "t1",
        "title": "De nghi cho duyet",
        "key": None,
    }
    # Hai lần dựng cùng một khóa: lần quét sau không thêm dòng.
    assert [r["key"] for r in rows] == [r["key"] for r in notify.new_task(task())]


def test_four_eyes_initiator_is_not_told_about_their_own_approval(fakes):
    rows = notify.new_task(task(variables=[{"name": "initiator", "value": "m-a"}], category="four-eyes"))
    assert [r["recipient"] for r in rows] == ["m-a2"]


def test_assigned_task_goes_only_to_the_assignee(fakes):
    rows = notify.new_task(task(assignee="u-a", variables=[{"name": "initiator", "value": "u-a"}]))
    assert [(r["recipient"], r["kind"]) for r in rows] == [("u-a", "task")]


def test_delegated_step_goes_to_the_parent_tenant(fakes):
    fakes["groups"] = frozenset({"tinh-mau/manager"})
    variables = [
        {"name": "initiator", "value": "u-a"},
        {"name": "authority_approve", "value": "tinh-mau/manager"},
    ]
    rows = notify.new_task(task(variables=variables))
    assert [(r["tenant"], r["recipient"]) for r in rows] == [("tinh-mau", "m-t")]


@pytest.mark.parametrize(
    ("variables", "children"),
    [
        # Nhóm có dấu / viết sẵn trong BPMN, không từ bảng phân cấp: tenant cha không làm được bước này.
        ([{"name": "initiator", "value": "u-a"}], frozenset({"xa-a"})),
        # Xã đã đổi sang tỉnh khác sau khi lập hồ sơ.
        ([{"name": "authority_approve", "value": "tinh-mau/manager"}], frozenset()),
    ],
)
def test_delegated_step_needs_the_authority_table_and_a_current_child(fakes, variables, children):
    fakes["groups"] = frozenset({"tinh-mau/manager"})
    fakes["children"] = children
    assert notify.new_task(task(variables=variables)) == []


def test_initiator_hears_about_a_later_step_without_comments(fakes):
    fakes["earlier"] = [{"id": "t0", "assignee": "m-a"}]
    rows = notify.new_task(task())
    step = [r for r in rows if r["kind"] == "step"]
    assert step == [
        {
            "tenant": "xa-a",
            "recipient": "u-a",
            "kind": "step",
            "process": "p",
            "case": "c1",
            "task": "t1",
            "title": "De nghi cua ban dang duoc xem xet",
            "key": "step:t1:u-a",
        }
    ]
    # Không lộ ý kiến hay người đã xử lý bước trước (ADR 0032).
    assert "ý kiến" not in str(step) and "m-a" not in str(step)


def test_first_step_after_submitting_is_not_announced_to_the_initiator(fakes):
    assert [r["kind"] for r in notify.new_task(task())] == ["task", "task"]


def test_step_after_a_timer_wait_is_announced(fakes):
    fakes["waits"] = [{"activityId": "hold"}]
    assert "step" in [r["kind"] for r in notify.new_task(task())]


def test_without_keycloak_role_steps_are_skipped_but_assignees_kept(fakes, monkeypatch):
    monkeypatch.setattr(keycloak, "holders", lambda _t, _r: None)
    monkeypatch.setattr(keycloak, "members", lambda _t: None)
    assert notify.new_task(task()) == []
    assert [r["recipient"] for r in notify.new_task(task(assignee="u-a"))] == ["u-a"]


ENDED = {
    "id": "c1",
    "tenantId": "xa-a",
    "processDefinitionId": "p:1:d",
    "endTime": "2026-11-28T10:00:00.000+00:00",
    "endActivityId": "ok",
    "deleteReason": None,
    "variables": [{"name": "initiator", "value": "u-a"}, {"name": "approved", "value": True}],
}


def test_ended_case_tells_the_initiator_the_outcome_only(fakes):
    assert notify.ended_case(ENDED) == [
        {
            "tenant": "xa-a",
            "recipient": "u-a",
            "kind": "ended",
            "process": "p",
            "case": "c1",
            "task": None,
            "title": "De nghi cua ban da duoc duyet",
            "key": "ended:c1:u-a",
        }
    ]


@pytest.mark.parametrize(
    "overrides",
    [
        # Hồ sơ bị xóa (dọn kiểm thử, hủy): không có kết quả.
        {"endActivityId": None, "deleteReason": "dọn"},
        # Tài khoản dịch vụ (iot-bridge) không thuộc group tenant nào.
        {"variables": [{"name": "initiator", "value": "service-account"}]},
    ],
)
def test_no_ended_notice_for_deleted_cases_or_services(fakes, overrides):
    assert notify.ended_case(ENDED | overrides) == []


def test_due_notice_key_changes_with_the_due_date(fakes):
    first = notify.due_task(task())
    later = notify.due_task(task(dueDate="2026-11-30T10:00:00.000+00:00"))
    assert {r["kind"] for r in first} == {"due"}
    assert first[0]["title"] == "Sắp đến hạn: De nghi cho duyet"
    assert {r["key"] for r in first}.isdisjoint({r["key"] for r in later})
