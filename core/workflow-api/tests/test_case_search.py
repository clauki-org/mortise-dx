# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử tìm hồ sơ theo chữ (ADR 0093): chuẩn hóa như platform.search_normalize, chỉ so với biến trang
# theo dõi hiện và người lập được xem, vẫn chỉ hỏi Flowable hồ sơ của chính người gọi, và báo `partial` khi
# chưa xét hết.

import httpx
import pytest
from fastapi.testclient import TestClient

from app import case_search, flowable
from app.auth import caller_from_token
from app.flowable import Definition
from app.main import app
from app.policy import Caller

USER_A = Caller(sub="u-a", username="user.a", tenant="xa-a", roles=frozenset({"user"}))
DEFINITION = Definition(
    decisions=frozenset({"approved"}),
    authorities=frozenset(),
    fields={"review": frozenset({"comment", "approved"})},
    nodes={"review": ("task", "Duyệt yêu cầu")},
)


def instance(id_: str, **variables: object) -> dict:
    values = {"initiator": "u-a", **variables}
    return {
        "id": id_,
        "processDefinitionId": "core-approval:1:d1",
        "tenantId": "xa-a",
        "startTime": "2026-12-01T09:00:00Z",
        "endTime": None,
        "variables": [{"name": name, "value": value} for name, value in values.items()],
    }


@pytest.fixture
def client():
    app.dependency_overrides[caller_from_token] = lambda: USER_A
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def flowable_rows(monkeypatch):
    """Flowable giả trả `rows` theo trang của truy vấn; ghi lại thân đã gửi."""
    state: dict = {"rows": [], "sent": []}

    def call(_method, path, json=None, **_):
        state["sent"].append((path, json))
        if path != "/query/historic-process-instances":
            return httpx.Response(200, json={"data": [], "total": 0})
        page = state["rows"][json["start"] : json["start"] + json["size"]]
        return httpx.Response(200, json={"data": page, "total": len(state["rows"])})

    monkeypatch.setattr(flowable, "_call", call)
    monkeypatch.setattr(flowable, "definition_of", lambda _id: DEFINITION)
    monkeypatch.setattr(flowable, "process_key", lambda _id: "core-approval")
    monkeypatch.setattr(
        case_search, "shown_by_process", lambda _t, _p: {"core-approval": frozenset({"title", "place"})}
    )
    return state


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Trường Mầm non", "truong mam non"),
        ("Đường Đông", "duong dong"),
        ("155/2025/NĐ-CP", "155 2025 nd cp"),
        # Nguyên âm gõ kiểu tổ hợp (dấu rời) về cùng dạng với chữ dựng sẵn.
        ("Trường", "truong"),
        ("ten_bien", "ten bien"),
    ],
)
def test_normalize_matches_the_database_rule(text, expected):
    assert case_search.normalize(text).strip() == expected


def test_every_word_must_prefix_some_word():
    values = ["Sửa mái trường mầm non Thanh Đông"]
    assert case_search.matches(case_search.query_words("truong mam"), values)
    assert case_search.matches(case_search.query_words("mầm TRƯỜNG"), values)
    assert not case_search.matches(case_search.query_words("truong amnon"), values)
    assert not case_search.matches([], values)


def test_shown_names_come_from_title_and_details_only():
    configs = [
        {"title": "title", "details": [{"variable": "place", "label": "Nơi"}, "sai"]},
        {"form": "x", "details": "sai"},
    ]
    assert case_search.shown_names(configs) == frozenset({"title", "place"})


def test_searchable_keeps_text_and_numbers_of_shown_names():
    variables = {"title": "Mái", "place": 12, "flag": True, "other": "ẩn"}
    assert case_search.searchable(variables, frozenset({"title", "place", "flag"})) == ["12", "Mái"]


def test_search_finds_own_case_without_accents(client, flowable_rows):
    flowable_rows["rows"] = [
        instance("p1", title="Sửa mái trường mầm non"),
        instance("p2", title="Mua bàn ghế"),
    ]
    response = client.get("/v1/workflow/cases?process=core-approval&q=truong%20mam")
    assert response.status_code == 200
    body = response.json()
    assert [item["id"] for item in body["items"]] == ["p1"]
    assert (body["total"], body["partial"]) == (1, False)
    # Vẫn chỉ hỏi hồ sơ của chính người gọi trong tenant của họ.
    path, query = flowable_rows["sent"][0]
    assert path == "/query/historic-process-instances"
    assert query["tenantId"] == "xa-a"
    assert query["variables"][0]["value"] == "u-a"


def test_search_ignores_step_fields_and_undisplayed_variables(client, flowable_rows):
    # comment là trường của bước (người lập không xem được); note không được khai để hiện trên trang theo dõi.
    flowable_rows["rows"] = [instance("p1", title="Khác", comment="truong mam non", note="truong mam non")]
    assert client.get("/v1/workflow/cases?process=core-approval&q=truong").json()["items"] == []


def test_search_drops_cases_of_other_people(client, flowable_rows):
    # Flowable bỏ qua khóa lọc người lập ở một phiên bản sau thì hồ sơ của người khác vẫn không ra.
    other = instance("p9", title="Trường mầm non")
    other["variables"][0]["value"] = "u-b"
    flowable_rows["rows"] = [other]
    assert client.get("/v1/workflow/cases?process=core-approval&q=truong").json()["items"] == []


def test_search_reports_partial_past_the_scan_limit(client, flowable_rows, monkeypatch):
    monkeypatch.setattr(case_search, "SCAN_LIMIT", 2)
    monkeypatch.setattr(case_search, "SCAN_PAGE", 2)
    flowable_rows["rows"] = [instance(f"p{n}", title="Trường") for n in range(3)]
    body = client.get("/v1/workflow/cases?process=core-approval&q=truong").json()
    assert (body["total"], body["partial"]) == (2, True)


def test_search_pages_the_matches(client, flowable_rows):
    flowable_rows["rows"] = [instance(f"p{n}", title="Trường") for n in range(5)]
    body = client.get("/v1/workflow/cases?process=core-approval&q=truong&offset=2&limit=2").json()
    assert body["total"] == 5
    assert [item["id"] for item in body["items"]] == ["p2", "p3"]


def test_search_needs_a_process(client, flowable_rows):
    response = client.get("/v1/workflow/cases?q=truong")
    assert response.status_code == 400
    assert flowable_rows["sent"] == []
