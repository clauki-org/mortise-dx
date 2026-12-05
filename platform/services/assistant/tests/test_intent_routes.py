# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử đường hỏi dữ liệu theo ý định (ASSISTANT_DATA_MODE=intents, ADR 0084) qua route, với mô hình giả và
# Hasura giả: mô hình chỉ nhận nhãn và mã của lớp ngữ nghĩa, không nhận nguồn, cột, vai trò hay dòng; từ chối
# của bộ luật không đọc dữ liệu; câu trả lời chạy bằng vai trò luật chọn; dòng lệch tenant không hiện gì; nhật
# ký ghi ý định, mã luật và quyết định cả khi từ chối hay lỗi. Thân yêu cầu gửi tới hai nhà cung cấp mô hình
# mang schema ý định đúng dạng mỗi bên nhận.

import json
from dataclasses import replace

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from app import data_run, explain, intent_flow, intent_query, semantic_layer
from app import journal as journal_module
from app import main as main_module
from app.auth import caller_from_token
from app.deps import model
from app.main import app
from app.ollama_provider import Ollama
from app.providers import OpenAICompatible
from app.semantic_view import intent_schema
from tests.intent_cases import FACILITIES, ROOT, UNIT, intent
from tests.passages import USER_A
from tests.test_data_questions import INFO, FakeModel

client = TestClient(app)
LAYER = yaml.safe_load(
    (ROOT / "apps/facilities-commune/assistant/semantics.yaml").read_text(encoding="utf-8")
)
ITEM = [{"component": "assistant", "config": {"intro": "Hỏi", "data": {"max_rows": 20, "sources": []}}}]
REQUEST = {"question": "Xã mình có mấy cơ sở dôi dư?", "app": "facilities-commune", "item": "ask"}
SURPLUS = intent(
    entity="facilities",
    form="value",
    measure="facility-count",
    filters=[{"dimension": "status", "value": "surplus"}],
    rowset="whole_unit",
)
SENTINEL = "Dòng dữ liệu không bao giờ tới mô hình"


class Hasura:
    def __init__(self, rows=None, errors=None):
        self.rows, self.errors, self.calls = rows, errors, []

    def post(self, url, json, headers):
        self.calls.append((json["query"], headers.get("X-Hasura-Role")))
        query = json["query"]
        if query == data_run.ITEM_QUERY:
            return httpx.Response(200, json={"data": {"platform_menu_items": ITEM}})
        if query == semantic_layer.QUERY:
            layers = [{"app": "facilities-commune", "layer": LAYER}]
            return httpx.Response(200, json={"data": {"platform_semantic_layers": layers}})
        if query == intent_query.TENANT_QUERY:
            return httpx.Response(200, json={"data": {"core_tenants": [{"name": UNIT}]}})
        if self.errors:
            return httpx.Response(200, json={"errors": self.errors})
        return httpx.Response(
            200, json={"data": {"app_facilities_commune_facility_status_counts": self.rows}}
        )


@pytest.fixture
def setup(monkeypatch):
    logged: list[dict] = []

    def record(caller, request, duration_ms, answer, progress, failure=""):
        logged.append({"answer": answer, "failure": failure, "progress": progress})

    monkeypatch.setattr(journal_module, "record_intent_question", record)
    monkeypatch.setitem(app.dependency_overrides, caller_from_token, lambda: USER_A)
    for module in (main_module, intent_flow):
        monkeypatch.setattr(module, "settings", replace(module.settings, data_mode="intents"))
    # Lời giải thích (ADR 0100) gọi mô hình lần thứ hai; kiểm riêng ở test_explain.py.
    monkeypatch.setattr(explain, "settings", replace(explain.settings, explain=False))

    def install(*replies, rows=None, errors=None):
        fake, hasura = FakeModel([], *replies), Hasura(rows, errors)
        for module in (data_run, semantic_layer, intent_query):
            monkeypatch.setattr(module, "_client", hasura)
        monkeypatch.setitem(app.dependency_overrides, model, lambda: fake)
        return fake, hasura, logged

    return install


def ask(body: dict = REQUEST) -> dict:
    response = client.post("/v1/assistant/data-questions", json=body)
    return {"status": response.status_code, **response.json()}


def data_calls(hasura: Hasura) -> list:
    known = {data_run.ITEM_QUERY, semantic_layer.QUERY, intent_query.TENANT_QUERY}
    return [call for call in hasura.calls if call[0] not in known]


def test_answer_runs_built_query_with_rule_role_and_scope_line(setup):
    fake, hasura, logged = setup(SURPLUS, rows=[{"tenant_id": "xa-a", "facility_count": 2}])
    result = ask()
    assert (result["status"], result["outcome"], result["refused_by"]) == (200, "data", None)
    assert result["answer"] == "Phạm vi: Xã Thanh Đông, toàn xã.\nSố cơ sở (Tình trạng: Dôi dư): 2."
    assert result["decision"] == {"kind": "answer", "codes": ["A2"], "choices": [], "askable": []}
    ((query, role),) = data_calls(hasura)
    assert role == "user" and query == result["query"]
    assert "app_facilities_commune_facility_status_counts" in query
    (prompt,) = fake.calls
    text = json.dumps(prompt["messages"], ensure_ascii=False)
    assert "app_facilities_commune" not in text and "tenant_id" not in text and "rollup_reader" not in text
    assert prompt["schema"] == intent_schema(FACILITIES)
    progress = logged[0]["progress"]
    assert (progress.intent, progress.codes, progress.decision) == (SURPLUS, ["A2"], "answer")


def test_refusal_reads_no_data_and_is_logged(setup):
    fake, hasura, logged = setup(intent(entity="facilities", form="list", rowset="whole_unit"))
    result = ask({**REQUEST, "question": "Liệt kê tất cả cơ sở của xã"})
    assert (result["outcome"], result["refused_by"], result["query"]) == ("refused", "rules", "")
    assert result["reason"] == (
        "Trợ lý chưa chắc bạn hỏi trong phạm vi nào. "
        'Hãy hỏi lại và nêu rõ phạm vi, ví dụ: "Có những cơ sở nào giao cho tôi?".'
    )
    assert result["decision"]["choices"] == [
        {
            "label": "Chỉ các cơ sở giao cho bạn",
            "pin": {"entity": None, "rowset": "assigned_to_me", "own_unit": False, "unit": None},
        }
    ]
    assert data_calls(hasura) == []
    assert (logged[0]["progress"].codes, logged[0]["progress"].decision) == (["R1"], "K1")


def test_pinned_choice_answers_through_rules(setup):
    asked = intent(entity="facilities", form="list", rowset="whole_unit")
    fake, hasura, logged = setup(asked, rows=[])
    hasura.post = _rows_for(
        "app_facilities_commune_facilities", hasura.post, [{"tenant_id": "xa-a", "code": "CS-1"}]
    )
    result = ask({**REQUEST, "pin": {"rowset": "assigned_to_me"}})
    assert result["decision"]["codes"] == ["A1", "A3"]
    assert result["scope"] == "Phạm vi: Xã Thanh Đông. Đây chỉ là 1 cơ sở giao cho bạn, không phải toàn xã."


def _rows_for(source, post, rows):
    def wrapped(url, json, headers):
        if source in json["query"] and "core_" not in json["query"] and "platform_" not in json["query"]:
            return httpx.Response(200, json={"data": {source: rows}})
        return post(url, json, headers)

    return wrapped


def test_malformed_model_reply_is_k3_not_502(setup):
    fake, hasura, logged = setup("không phải JSON")
    result = ask()
    assert (result["status"], result["reason"]) == (200, "Trợ lý chưa trả lời được loại câu hỏi này.")
    assert (
        result["decision"]["codes"] == ["V1"]
        and "Diện tích nhà làm việc của xã" in result["decision"]["askable"]
    )
    assert "Diện tích nhà làm việc của các xã cấp dưới" not in result["decision"]["askable"]
    assert logged[0]["progress"].intent is None


def test_row_of_other_tenant_shows_nothing_e2(setup):
    rows = [{"tenant_id": "xa-a", "facility_count": 1}, {"tenant_id": "xa-b", "facility_count": SENTINEL}]
    fake, hasura, logged = setup(SURPLUS, rows=rows)
    result = ask()
    assert result["status"] == 502 and SENTINEL not in json.dumps(result, ensure_ascii=False)
    assert logged[0]["progress"].codes == ["A2", "E2"] and logged[0]["answer"] is None


def test_hasura_error_is_e1(setup):
    fake, hasura, logged = setup(SURPLUS, errors=[{"message": "field not found"}])
    result = ask()
    assert result["status"] == 502 and "field not found" not in result["error"]
    assert logged[0]["progress"].codes == ["A2", "E1"] and logged[0]["progress"].query


def test_graphql_mode_is_default(monkeypatch):
    assert main_module.settings.data_mode == "graphql"


def test_ollama_receives_full_intent_schema():
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": json.dumps(SURPLUS)}, "done_reason": "stop"})

    ollama = Ollama(httpx.Client(base_url="http://ollama.test", transport=httpx.MockTransport(handler)))
    schema = intent_schema(FACILITIES)
    assert ollama.chat([], schema, "intent", 5) == json.dumps(SURPLUS)
    assert seen[0]["format"] == schema
    assert seen[0]["format"]["properties"]["entity"]["enum"][-1] is None


def test_openai_compatible_receives_strict_schema_without_lengths():
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}]}
        )

    client_ = httpx.Client(base_url="https://llm.test/v1", transport=httpx.MockTransport(handler))
    OpenAICompatible("https://llm.test/v1", "m", "k", client_).chat(
        [], intent_schema(FACILITIES), "intent", 5
    )
    sent = seen[0]["response_format"]["json_schema"]
    assert (sent["name"], sent["strict"]) == ("intent", True)
    text = json.dumps(sent["schema"])
    assert "maxLength" not in text and "maxItems" in text
    entity = sent["schema"]["properties"]["entity"]
    assert entity["type"] == ["string", "null"] and entity["enum"][-1] is None
    assert sent["schema"]["properties"]["filters"]["items"]["additionalProperties"] is False


def test_info_is_reported(setup):
    fake, hasura, logged = setup(SURPLUS, rows=[{"tenant_id": "xa-a", "facility_count": 0}])
    assert ask()["model"] == INFO.model_dump()


def test_choice_label_follows_pinned_entity(setup):
    # Lượt trước hỏi lại V3 (mô hình không chọn thực thể); người hỏi ghim "Cơ sở", tập dòng vẫn chưa rõ: nút
    # R2 mang nhãn của thực thể đã ghim.
    fake, hasura, logged = setup(intent(kind="unclear", form="value", measure="facility-count"))
    result = ask({**REQUEST, "pin": {"entity": "facilities"}})
    assert result["decision"]["codes"] == ["R2"]
    assert "Chỉ các cơ sở giao cho bạn" in [c["label"] for c in result["decision"]["choices"]]
