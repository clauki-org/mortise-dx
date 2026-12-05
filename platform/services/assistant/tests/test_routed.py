# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử màn hình hỏi chung (ADR 0099) qua route, với mô hình giả và Hasura giả: không dịch ý định thì văn
# bản đi trước và từ chối ở bước tìm mà không gọi mô hình; theo ý định thì `kind` chọn đường, một lần dịch cho
# cả chọn đường lẫn phần dữ liệu, phần dữ liệu qua đúng bộ luật; nút đổi đường và nút hỏi lại; văn bản được
# hỏi lấy từ mục menu, không từ thân yêu cầu; mỗi phần một dòng nhật ký và một dòng giám sát của chính đường
# đó.

from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from app import (
    conversations,
    data_run,
    explain,
    intent_flow,
    intent_model,
    intent_query,
    library,
    pipeline,
    retrieval,
    routed,
    routing,
    semantic_layer,
)
from app import journal as journal_module
from app.auth import caller_from_token
from app.deps import model
from app.errors import Denied
from app.main import app
from app.semantic_view import intent_schema
from tests.intent_cases import FACILITIES, intent
from tests.passages import PASSAGES, USER_A
from tests.test_data_questions import GOOD, ROWS, FakeModel, wrote
from tests.test_data_routes import CONFIG, FakeHasura
from tests.test_intent_routes import SURPLUS, Hasura, _rows_for

client = TestClient(app)
DOCUMENTS = ["nd-155-2025", "nd-369-2026"]
BOTH = {"intro": "Hỏi", "documents": DOCUMENTS, "data": {"max_rows": 20, "sources": [], "examples": []}}
CORE = {**CONFIG, "documents": ["example-rules"]}
REQUEST = {"question": "Lương cơ sở hiện nay là bao nhiêu?", "app": "facilities-commune", "item": "ask"}
TITLES = ("Nghị định 155/2025 về tiêu chuẩn trụ sở (hư cấu)", "Nghị định 369/2026 sửa đổi (hư cấu)")
GROUNDED = {"answerable": True, "answer": "Tối đa 14 ngày.", "sentences": ["p1.s2"]}


class Menu(Hasura):
    """Hasura giả của test_intent_routes, mục menu là `config` của mỗi bài."""

    def __init__(self, config, rows=None):
        super().__init__(rows)
        self.config = config

    def post(self, url, json, headers):
        if json["query"] == data_run.ITEM_QUERY:
            self.calls.append((json["query"], headers.get("X-Hasura-Role")))
            items = [{"component": "assistant", "config": self.config}] if self.config else []
            return httpx.Response(200, json={"data": {"platform_menu_items": items}})
        return super().post(url, json, headers)


class Both(FakeModel):
    """Dịch ý định qua `chat` như FakeModel, trả lời văn bản qua `generate` và ghi hạn đã nhận."""

    def __init__(self, *replies, answer=GROUNDED):
        super().__init__([], *replies)
        self.answer, self.generated = answer, []

    def generate(self, question, sentences, timeout=None):
        self.generated.append(timeout)
        return self.answer


@pytest.fixture
def setup(monkeypatch):
    logged: dict[str, list] = {"documents": [], "data": []}
    fetched: list = []

    def documents(caller, question, duration_ms, answer, failure=""):
        logged["documents"].append((question.documents, answer.outcome if answer else failure))

    def data(caller, request, duration_ms, answer, progress, failure=""):
        logged["data"].append((progress.codes, answer.outcome if answer else failure))

    def fetch(caller, app_id, documents):
        fetched.append(documents)
        return PASSAGES

    monkeypatch.setattr(journal_module, "record", documents)
    monkeypatch.setattr(journal_module, "record_intent_question", data)
    monkeypatch.setattr(retrieval, "fetch", fetch)
    monkeypatch.setattr(retrieval, "titles", lambda caller, app_id, documents: TITLES[: len(documents)])
    monkeypatch.setitem(app.dependency_overrides, caller_from_token, lambda: USER_A)
    # Lời giải thích (ADR 0100) gọi mô hình thêm một lượt; bài riêng bên dưới bật nó.
    monkeypatch.setattr(explain, "settings", replace(explain.settings, explain=False))

    def install(config=BOTH, *replies, intents=True, rows=None, answer=GROUNDED):
        mode = "intents" if intents else "graphql"
        for module in (routed, intent_flow):
            monkeypatch.setattr(module, "settings", replace(module.settings, data_mode=mode))
        fake, hasura = Both(*replies, answer=answer), Menu(config, rows)
        for module in (data_run, semantic_layer, intent_query):
            monkeypatch.setattr(module, "_client", hasura)
        monkeypatch.setitem(app.dependency_overrides, model, lambda: fake)
        return fake, hasura, logged, fetched

    return install


def ask(body: dict = REQUEST) -> dict:
    response = client.post("/v1/assistant/routed-questions", json=body)
    return {"status": response.status_code, **response.json()}


def test_without_intents_documents_go_first_and_refuse_without_the_model(setup, runs_recorded):
    fake, hasura, logged, fetched = setup(intents=False)
    result = ask()
    assert (result["status"], result["route"], result["routed_by"]) == (200, "documents", "fallback")
    assert result["data"] is None
    assert result["documents"]["outcome"] == "refused"
    assert (fake.calls, fake.generated) == ([], [])
    # Văn bản được hỏi là của mục menu; thân yêu cầu không có chỗ để gửi danh sách khác.
    assert fetched == [DOCUMENTS]
    assert logged == {"documents": [(DOCUMENTS, "refused")], "data": []}
    assert runs_recorded == [("documents", "refused", "no_evidence")]


def test_request_cannot_carry_its_own_documents(setup):
    setup(intents=False)
    result = ask({**REQUEST, "documents": ["other"]})
    assert result["status"] == 400


def test_intent_kind_both_answers_data_and_documents_with_one_translation(setup, runs_recorded):
    both = {**SURPLUS, "kind": "both"}
    fake, hasura, logged, _ = setup(BOTH, both, rows=[{"tenant_id": "xa-a", "facility_count": 2}])
    result = ask({**REQUEST, "question": "Phòng họp được đặt trước tối đa bao nhiêu ngày?"})
    assert (result["route"], result["routed_by"]) == ("both", "intent"), result
    assert result["documents"]["outcome"] == "answered", result["documents"]
    assert result["data"]["scope"] == "Phạm vi: Xã Thanh Đông, toàn xã."
    assert result["documents"]["outcome"] == "answered"
    # Một lần dịch, schema có thêm đường văn bản; phần văn bản nhận phần còn lại của hạn chung.
    (call,) = fake.calls
    assert call["schema"] == intent_schema(FACILITIES, documents=True)
    (timeout,) = fake.generated
    assert timeout is not None and 0 < timeout <= routed.settings.timeout_seconds
    assert logged["data"] == [(["A2"], "data")]
    assert sorted(runs_recorded) == [("data", "answered", None), ("documents", "answered", None)]


def test_intent_kind_documents_reads_no_data(setup):
    fake, hasura, logged, _ = setup(BOTH, intent(kind="documents"))
    result = ask({**REQUEST, "question": "Phòng họp được đặt trước tối đa bao nhiêu ngày?"})
    assert (result["route"], result["data"]) == ("documents", None)
    assert result["documents"]["outcome"] == "answered"
    assert logged["data"] == []
    assert all(query in (data_run.ITEM_QUERY, semantic_layer.QUERY) for query, _ in hasura.calls)


@pytest.mark.parametrize(
    "translated", [intent(kind="unclear"), "không phải JSON"], ids=["unclear", "malformed"]
)
def test_unclear_intent_asks_back_through_the_rules(setup, translated):
    setup(BOTH, translated)
    result = ask()
    assert (result["route"], result["documents"]) == ("unclear", None)
    assert result["data"]["refused_by"] == "rules"
    assert result["data"]["decision"]["kind"] in ("K1", "K3")


def test_chosen_route_skips_translation(setup):
    fake, *_ = setup(BOTH)
    result = ask({**REQUEST, "route": "documents"})
    assert (result["route"], result["routed_by"]) == ("documents", "user")
    assert fake.calls == []


def test_pin_goes_to_data_and_the_rules_still_decide(setup):
    asked = intent(entity="facilities", form="list", rowset="whole_unit")
    fake, hasura, logged, _ = setup(BOTH, asked, rows=[])
    hasura.post = _rows_for(
        "app_facilities_commune_facilities", hasura.post, [{"tenant_id": "xa-a", "code": "CS-1"}]
    )
    result = ask({**REQUEST, "pin": {"rowset": "assigned_to_me"}})
    assert result["status"] == 200, result
    assert (result["route"], result["routed_by"], result["documents"]) == ("data", "user", None)
    assert "A3" in result["data"]["decision"]["codes"]


@pytest.mark.parametrize(
    ("config", "route"),
    [({"intro": "Hỏi", "documents": DOCUMENTS}, "data"), ({**BOTH, "documents": []}, "documents")],
    ids=["documents-only", "data-only"],
)
def test_route_the_item_does_not_offer_is_a_400(setup, config, route):
    setup(config, intents=False)
    result = ask({**REQUEST, "route": route})
    assert result["status"] == 400
    assert result["error"].startswith("Mục trợ lý này không hỏi được")


def test_item_with_one_route_needs_no_choice(setup):
    fake, *_ = setup({"intro": "Hỏi", "documents": DOCUMENTS})
    result = ask()
    assert (result["route"], result["routed_by"]) == ("documents", "item")
    assert fake.calls == []


def test_missing_item_is_a_404(setup):
    setup(None)
    assert ask()["status"] == 404


def test_documents_after_the_deadline_is_a_logged_504_not_a_second_full_wait(
    setup, monkeypatch, runs_recorded
):
    fake, _, logged, _ = setup(BOTH, intent(kind="documents"))
    ticks = iter([0.0])
    monkeypatch.setattr(routed, "clock", lambda: next(ticks, 1e9))
    result = ask()
    assert (result["status"], result["error"]) == (504, routed.LATE)
    assert fake.generated == []
    assert logged["documents"] == [(DOCUMENTS, routed.LATE)]
    assert runs_recorded == [("documents", "error", "timeout")]


def test_chosen_both_gives_documents_only_what_is_left(setup, monkeypatch):
    # Không dịch ý định nhưng phần dữ liệu đã gọi mô hình: phần văn bản không được thêm một hạn đầy đủ.
    asked = intent(entity="facilities", form="list", rowset="whole_unit")
    fake, *_ = setup(BOTH, asked)
    result = ask({**REQUEST, "question": "Phòng họp được đặt trước tối đa bao nhiêu ngày?", "route": "both"})
    assert (result["route"], result["routed_by"]) == ("both", "user")
    (timeout,) = fake.generated
    assert timeout is not None and timeout <= routed.settings.timeout_seconds


def test_routed_prompt_lists_entities_and_document_titles_and_data_prompt_does_not(setup):
    fake, *_ = setup(BOTH, intent(kind="documents"))
    ask({**REQUEST, "question": FULL})
    (routed_call,) = fake.calls
    system, user = (m["content"] for m in routed_call["messages"])
    assert intent_model.DOCUMENTS in system
    # Mô hình chọn đường theo điều mỗi bên trả lời được: thực thể, số đo của gói và tên văn bản của mục.
    assert "entity facilities: Cơ sở (còn gọi: trụ sở, nhà đất, cơ sở nhà đất)" in user
    assert "measure facility-count: Số cơ sở" in user
    assert all(f"- {title}" in user for title in TITLES)
    plain = intent_model.messages(FACILITIES, "Câu hỏi?")
    assert intent_model.DOCUMENTS not in plain[0]["content"]
    assert plain[0]["content"] == intent_model.SYSTEM
    assert "Văn bản được liệt kê" not in plain[1]["content"]


def test_documents_without_basis_falls_back_to_data_once(setup, runs_recorded):
    fake, _, logged, _ = setup(
        BOTH, intent(kind="documents"), SURPLUS, rows=[{"tenant_id": "xa-a", "facility_count": 2}]
    )
    result = ask()
    assert (result["route"], result["routed_by"], result["fallback_from"]) == ("data", "intent", "documents")
    assert result["documents"]["reason"] == pipeline.NO_EVIDENCE
    assert result["data"]["outcome"] == "data"
    # Một lượt mô hình thêm: dịch lại chỉ cho dữ liệu, vì bản dịch chọn văn bản để trống thực thể.
    first, second = fake.calls
    assert intent_model.DOCUMENTS in first["messages"][0]["content"]
    assert second["schema"] == intent_schema(FACILITIES)
    assert second["messages"][0]["content"] == intent_model.SYSTEM
    assert fake.generated == []
    assert logged == {"documents": [(DOCUMENTS, "refused")], "data": [(["A2"], "data")]}
    assert runs_recorded == [("documents", "refused", "no_evidence"), ("data", "answered", None)]


def test_data_without_basis_falls_back_to_documents(setup, runs_recorded):
    fake, _, logged, _ = setup(BOTH, intent(kind="unclear"))
    result = ask({**REQUEST, "question": FULL})
    assert (result["route"], result["fallback_from"]) == ("documents", "unclear")
    assert result["data"]["decision"]["codes"] == ["V3"]
    assert result["documents"]["outcome"] == "answered"
    # Phần văn bản nhận phần còn lại của hạn chung, không một hạn đầy đủ.
    (timeout,) = fake.generated
    assert timeout is not None and timeout <= routed.settings.timeout_seconds
    assert len(fake.calls) == 1
    assert sorted(runs_recorded) == [("data", "refused", "rules_k1"), ("documents", "answered", None)]


@pytest.mark.parametrize(
    ("translated", "question", "code"),
    [
        ({**SURPLUS, "units": ["Xã Thanh Tây"]}, "Xã Thanh Tây có mấy cơ sở dôi dư?", "U1"),
        # Cán bộ hỏi cả xã ở thực thể chỉ có phần được giao.
        (
            intent(
                entity="facilities",
                form="list",
                filters=[{"dimension": "name", "value": "Trụ sở"}],
                rowset="whole_unit",
            ),
            "Trụ sở nào của xã?",
            "R1",
        ),
        (
            intent(entity="facilities", form="list", rowset="assigned_to_me"),
            "Liệt kê tất cả cơ sở của xã",
            "W1",
        ),
        (
            intent(entity="area", form="value", measure="excess", rowset="whole_unit"),
            "Các xã cấp dưới vượt?",
            "W2",
        ),
    ],
    ids=["U1", "R1", "W1", "W2"],
)
def test_data_refused_by_scope_rules_never_falls_back(setup, translated, question, code):
    fake, *_ = setup(BOTH, translated)
    result = ask({**REQUEST, "question": question})
    assert result["data"]["refused_by"] == "rules"
    assert result["data"]["decision"]["codes"] == [code]
    assert (result["documents"], result["fallback_from"], fake.generated) == (None, None, [])


def test_data_only_item_never_falls_back_to_documents(setup):
    fake, *_ = setup({**BOTH, "documents": []}, intent(kind="unclear"))
    result = ask({**REQUEST, "question": FULL})
    assert (result["status"], result["route"], result["routed_by"]) == (200, "data", "item")
    assert (result["documents"], result["fallback_from"]) == (None, None)


def test_no_fallback_when_both_routes_lack_basis_or_route_was_chosen(setup, runs_recorded):
    fake, *_ = setup(BOTH, intent(kind="unclear"))
    result = ask()
    # Văn bản cũng không có căn cứ: giữ lời hỏi lại của phần dữ liệu, không thêm phần văn bản.
    assert (result["route"], result["documents"], result["fallback_from"]) == ("unclear", None, None)
    assert ("documents", "refused", "no_evidence") in runs_recorded
    fake, *_ = setup(BOTH)
    chosen = ask({**REQUEST, "route": "documents"})
    assert (chosen["data"], chosen["fallback_from"], fake.calls) == (None, None, [])


def test_documents_to_data_fallback_is_skipped_when_translating_twice(setup, monkeypatch):
    fake, *_ = setup(BOTH, intent(kind="documents"), intent(kind="documents"))
    monkeypatch.setattr(intent_flow, "settings", replace(intent_flow.settings, intent_twice=True))
    monkeypatch.setattr(routed, "settings", replace(routed.settings, intent_twice=True))
    result = ask()
    assert (result["route"], result["data"], result["fallback_from"]) == ("documents", None, None)
    assert len(fake.calls) == 2


def test_default_mode_data_route_writes_graphql_and_logs_it(monkeypatch, runs_recorded):
    rows: list = []

    def record(caller, request, duration_ms, answer, failure="", query=None, attempts=None):
        rows.append((request.item, answer.outcome if answer else failure))

    monkeypatch.setattr(journal_module, "record_data_question", record)
    monkeypatch.setattr(routed, "settings", replace(routed.settings, data_mode="graphql"))
    monkeypatch.setattr(
        data_run, "_client", FakeHasura(items=[{"component": "assistant", "config": CORE}], data=ROWS)
    )
    monkeypatch.setitem(app.dependency_overrides, caller_from_token, lambda: USER_A)
    monkeypatch.setitem(app.dependency_overrides, model, lambda: Both(wrote(GOOD)))
    body = {"question": "Đơn vị mình có những văn bản nào?", "app": "core", "item": "ask-routed-example"}
    result = ask({**body, "route": "data"})
    assert (result["status"], result["route"], result["data"]["outcome"]) == (200, "data", "data")
    assert rows == [("ask-routed-example", "data")]
    assert runs_recorded == [("data", "answered", None)]


def test_model_error_while_routing_is_logged_as_a_data_failure(setup, runs_recorded):
    setup(BOTH, Denied(503, "Mô hình chưa chạy"))
    result = ask()
    assert result["status"] == 503
    assert runs_recorded == [("data", "error", "unavailable")]


def test_routing_rules():
    both, docs = routing.Offer(documents=True, data=True), routing.Offer(documents=True, data=False)
    assert (routing.only(both), routing.only(docs)) == (None, "documents")
    assert routing.chosen(both, "both") == "both"
    with pytest.raises(Denied):
        routing.chosen(docs, "both")
    assert [routing.by_intent(i) for i in (None, {"kind": "data"}, {"kind": "x"})] == [
        "unclear",
        "data",
        "unclear",
    ]


def test_explanation_of_the_data_half_comes_back_as_on_data_questions(setup, monkeypatch):
    monkeypatch.setattr(explain, "settings", replace(explain.settings, explain=True))
    good = "Con số 2 đếm mọi cơ sở dôi dư của Xã Thanh Đông."
    fake, *_ = setup(BOTH, SURPLUS, {"text": good}, rows=[{"tenant_id": "xa-a", "facility_count": 2}])
    result = ask()
    assert (result["route"], result["documents"]) == ("data", None)
    assert result["data"]["explanation"] == {"text": good, "numbers": ["2"], "names": ["Xã Thanh Đông"]}
    assert result["data"]["decision"]["codes"] == ["A2", "X"]


CONVERSATION = "7f0c6a8e-3d2b-4c1a-9e5f-0a1b2c3d4e5f"
FULL = "Phòng họp được đặt trước tối đa bao nhiêu ngày?"


@pytest.fixture
def memory(monkeypatch):
    calls: dict[str, list] = {"resolve": [], "remember": []}

    def resolve(caller, request, text, model):
        calls["resolve"].append((str(request.conversation_id), text))
        return request.model_copy(update={"question": FULL}), FULL

    def remember(caller, request, typed, resolved):
        calls["remember"].append((str(request.conversation_id), request.app, typed, resolved))

    monkeypatch.setattr(conversations, "resolve", resolve)
    monkeypatch.setattr(conversations, "remember", remember)
    return calls


def test_follow_up_is_rewritten_before_routing_and_remembered(setup, memory):
    fake, _, logged, _ = setup(intents=False)
    result = ask({**REQUEST, "question": "Còn đặt trước?", "conversation_id": CONVERSATION})
    assert result["understood_as"] == FULL
    # Phần văn bản hỏi bằng câu đầy đủ, nên tìm được đoạn và mô hình trả lời.
    assert result["documents"]["outcome"] == "answered"
    assert memory == {
        "resolve": [(CONVERSATION, "Còn đặt trước?")],
        "remember": [(CONVERSATION, "facilities-commune", "Còn đặt trước?", FULL)],
    }


def test_pinned_re_ask_is_neither_rewritten_nor_remembered_again(setup, memory):
    asked = intent(entity="facilities", form="list", rowset="whole_unit")
    fake, hasura, *_ = setup(BOTH, asked, rows=[])
    hasura.post = _rows_for(
        "app_facilities_commune_facilities", hasura.post, [{"tenant_id": "xa-a", "code": "CS-1"}]
    )
    body = {**REQUEST, "pin": {"rowset": "assigned_to_me"}, "conversation_id": CONVERSATION}
    result = ask(body)
    assert result["status"] == 200 and result["understood_as"] is None
    assert memory == {"resolve": [], "remember": []}


def test_unit_scope_item_searches_and_names_documents_of_every_package(setup, monkeypatch):
    shelf = [
        library.Document("facilities-commune", "co-so-mau", "Quy chế mẫu về cơ sở (hư cấu)"),
        library.Document("supplies-commune", "kho-quy-che", "Quy chế kho (hư cấu)"),
    ]
    monkeypatch.setattr(library, "shelf", lambda caller, app_id, documents: shelf)
    fake, _, logged, fetched = setup({**BOTH, "documents": "unit"}, intent(kind="documents"))
    result = ask({**REQUEST, "question": FULL})
    assert result["documents"]["outcome"] == "answered"
    (call,) = fake.calls
    assert "- Quy chế mẫu về cơ sở (hư cấu)" in call["messages"][1]["content"]
    assert "- Quy chế kho (hư cấu)" in call["messages"][1]["content"]
    # Đoạn đọc từng gói một bằng token người hỏi; câu trích giữ tên văn bản của đoạn.
    assert fetched == [["co-so-mau"], ["kho-quy-che"]]
    assert all(c["title"] for c in result["documents"]["citations"])
    assert logged["documents"] == [("unit", "answered")]
