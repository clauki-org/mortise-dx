# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử route tiến độ hồ sơ theo dòng (ADR 0110): mỗi giá trị lấy hồ sơ mới nhất có biến bằng giá trị đó
# trong tenant của token, trả bước đang chờ, sự kiện kết thúc hay bị dừng; giá trị chưa có hồ sơ thì không có
# mục; lọc theo trường của bước hay biến lõi bị từ chối như danh sách hồ sơ; tài khoản dịch vụ 403; Flowable
# trả dòng ngoài điều kiện thì 502.

import httpx
import pytest
from fastapi.testclient import TestClient

from app import flowable
from app.auth import caller_from_token
from app.flowable import Definition
from app.main import app
from app.policy import Caller

USER = Caller(sub="u-a", username="user.a", tenant="xa-a", roles=frozenset({"user"}))
SERVICE = Caller(sub="svc", username="svc", tenant="xa-a", roles=frozenset(), service=True)
PERMIT = Definition(
    decisions=frozenset(),
    authorities=frozenset(),
    fields={"allow": frozenset({"allow_note", "allowed"}), "lock": frozenset({"lock_note"})},
    nodes={"allow": ("task", "Cho phép"), "lock": ("task", "Khóa"), "closed": ("end", "Đã khóa")},
)
URL = "/v1/workflow/processes/work-permit/record-status"


def instance(id_: str, value: str, **extra) -> dict:
    return {
        "id": id_,
        "tenantId": "xa-a",
        "processDefinitionId": "d1",
        "endTime": None,
        "variables": [{"name": "permitId", "value": value}, {"name": "initiator", "value": "someone-else"}],
    } | extra


# Hồ sơ mới nhất của từng giá trị; p3 chưa có hồ sơ.
LATEST = {
    "p1": instance("i1", "p1"),
    "p2": instance("i2", "p2", endTime="t", endActivityId="closed"),
    "p4": instance("i4", "p4", endTime="t", endActivityId=None, deleteReason="dừng"),
}


def as_caller(caller: Caller) -> TestClient:
    app.dependency_overrides[caller_from_token] = lambda: caller
    return TestClient(app)


@pytest.fixture(autouse=True)
def clear():
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def sent(monkeypatch) -> list[dict]:
    calls: list[dict] = []

    def call(_method, path, json=None, **_):
        calls.append(json)
        if path == "/query/tasks":
            task = {"processInstanceId": json["processInstanceId"], "tenantId": "xa-a"}
            rows = [task | {"taskDefinitionKey": "allow"}, task | {"taskDefinitionKey": "allow"}]
            return httpx.Response(200, json={"data": rows, "total": len(rows)})
        found = LATEST.get(json["variables"][0]["value"])
        return httpx.Response(200, json={"data": [found] if found else [], "total": 1 if found else 0})

    monkeypatch.setattr(flowable, "_call", call)
    monkeypatch.setattr(flowable, "definition", lambda key, tenant: PERMIT)
    monkeypatch.setattr(flowable, "process_key", lambda _id: "work-permit")
    return calls


def test_latest_case_per_value_in_callers_tenant(sent):
    values = ["p1", "p2", "p3", "p4", "p1"]
    response = as_caller(USER).get(URL, params={"variable": "permitId", "value": values})
    assert response.status_code == 200
    assert response.json()["items"] == [
        {"value": "p1", "state": "open", "steps": ["allow"], "outcome": None},
        {"value": "p2", "state": "ended", "steps": [], "outcome": "closed"},
        {"value": "p4", "state": "stopped", "steps": [], "outcome": None},
    ]
    case_queries = [q for q in sent if "variables" in q]
    # Giá trị trùng chỉ hỏi một lần; mỗi truy vấn lọc theo tenant của token, quy trình, biến, mới nhất trước.
    assert len(case_queries) == 4
    assert all(q["tenantId"] == "xa-a" and q["processDefinitionKey"] == "work-permit" for q in case_queries)
    assert case_queries[0]["variables"] == [
        {"name": "permitId", "value": "p1", "operation": "equals", "type": "string"}
    ]
    assert case_queries[0]["sort"] == "startTime" and case_queries[0]["order"] == "desc"


def test_step_fields_and_core_variables_are_refused(sent):
    for name in ("allowed", "initiator"):
        response = as_caller(USER).get(URL, params={"variable": name, "value": "x"})
        assert response.status_code == 400, name
    assert sent == []


def test_service_account_is_refused(sent):
    assert as_caller(SERVICE).get(URL, params={"variable": "permitId", "value": "p1"}).status_code == 403


def test_row_outside_the_filter_is_an_error(sent):
    LATEST["p9"] = instance("i9", "other")
    try:
        response = as_caller(USER).get(URL, params={"variable": "permitId", "value": "p9"})
    finally:
        del LATEST["p9"]
    assert response.status_code == 502


def test_too_many_values_are_refused(sent):
    values = [f"p{n}" for n in range(101)]
    assert as_caller(USER).get(URL, params={"variable": "permitId", "value": values}).status_code == 400
