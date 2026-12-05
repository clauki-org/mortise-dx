# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử tìm kết hợp (ADR 0080) không cần mô hình hay CSDL: điểm trộn, lời gọi hàm tìm qua GraphQL bằng
# đúng token người hỏi, bỏ dòng của tenant khác, và quay về tìm theo từ khóa khi thiếu mô hình, thiếu véc-tơ
# hay Hasura từ chối. Mô hình embedding và Hasura được thay bằng đối tượng giả trong tiến trình.

import dataclasses
import json
import logging

import httpx
import pytest

from app import pipeline, retrieval, semantic
from app.config import settings
from app.embedding import EmbedderInfo, EmbeddingUnavailable
from app.schemas import Question
from tests.passages import AMENDMENT, BOOKING, PASSAGES, USER_A

INFO = EmbedderInfo("ollama", "bge-m3:567m", "sha256:abc")


class FixedEmbedder:
    info = INFO

    def embed(self, texts, kind):
        return [[0.6, 0.8] for _ in texts]


def row(tenant: str, passage, similarity: float) -> dict:
    return {
        "tenant_id": tenant,
        "similarity": similarity,
        "passage": {
            "document_id": passage.document_id,
            "passage_id": passage.passage_id,
            "label": passage.label,
            "text": passage.text,
            "document": {"title": passage.title},
        },
    }


def hasura(monkeypatch, status: int, body: dict) -> list[httpx.Request]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json=body)

    monkeypatch.setattr(semantic, "_client", httpx.Client(transport=httpx.MockTransport(handler)))
    return seen


def test_weight_one_orders_by_similarity_only():
    scored = semantic.combine("đặt trước tối đa bao nhiêu ngày", [(0.9, BOOKING), (0.2, AMENDMENT)], 1.0)
    assert [passage for _, passage in scored] == [BOOKING, AMENDMENT]
    assert scored[0][0] == pytest.approx(0.9)


def test_weight_zero_orders_by_keywords_on_the_candidates():
    scored = semantic.combine("đặt trước tối đa bao nhiêu ngày", [(0.9, BOOKING), (0.2, AMENDMENT)], 0.0)
    assert scored[0][1] == AMENDMENT


def test_mixed_score_and_negative_similarity_counts_as_zero():
    question = "đặt trước tối đa bao nhiêu ngày"
    keyword = dict((p, s) for s, p in retrieval.rank(question, PASSAGES))
    scored = dict((p, s) for s, p in semantic.combine(question, [(0.5, AMENDMENT), (-0.4, BOOKING)], 0.5))
    assert scored[AMENDMENT] == pytest.approx(0.5 * keyword[AMENDMENT] + 0.5 * 0.5)
    assert scored[BOOKING] == pytest.approx(0.5 * keyword[BOOKING])


def test_search_calls_the_function_with_the_askers_token(monkeypatch):
    seen = hasura(monkeypatch, 200, {"data": {"platform_search_passages": [row("xa-a", BOOKING, 0.7)]}})
    found = semantic.search(USER_A, "core", ["example-rules"], [0.6, 0.8], INFO)
    assert found == [(0.7, BOOKING)]
    request = seen[0]
    assert request.headers["Authorization"] == "Bearer token-of-user-a"
    assert "x-hasura-admin-secret" not in request.headers
    sent = json.loads(request.content)
    assert "platform_search_passages" in sent["query"]
    # Tenant không bao giờ do dịch vụ truyền: Hasura điền phiên của token vào hàm.
    assert "tenant" not in json.dumps(sent["variables"])
    assert sent["variables"] == {
        "vector": "[0.6,0.8]",
        "model": "bge-m3:567m",
        "digest": "sha256:abc",
        "app": "core",
        "documents": ["example-rules"],
        "k": settings.vector_candidates,
    }


def test_search_drops_rows_of_another_tenant_and_unreadable_passages(monkeypatch):
    rows = [row("xa-b", AMENDMENT, 0.99), row("xa-a", BOOKING, 0.5), {"tenant_id": "xa-a", "similarity": 0.4}]
    hasura(monkeypatch, 200, {"data": {"platform_search_passages": rows}})
    assert semantic.search(USER_A, "core", ["example-rules"], [1.0], INFO) == [(0.5, BOOKING)]


def test_graphql_error_falls_back(monkeypatch, caplog):
    monkeypatch.setattr(semantic.embedding, "embedder", FixedEmbedder)
    hasura(monkeypatch, 200, {"errors": [{"message": "field not found in type: 'query_root'"}]})
    with caplog.at_level(logging.WARNING, logger="assistant.semantic"):
        assert semantic.ranked(USER_A, {"core": ["example-rules"]}, "câu hỏi") is None
    assert "từ khóa" in caplog.text


def test_missing_model_falls_back_without_calling_hasura(monkeypatch, caplog):
    def missing():
        raise EmbeddingUnavailable("Ollama chưa có bge-m3:567m; tải bằng make ai-up")

    monkeypatch.setattr(semantic.embedding, "embedder", missing)
    seen = hasura(monkeypatch, 200, {"data": {"platform_search_passages": []}})
    with caplog.at_level(logging.WARNING, logger="assistant.semantic"):
        assert semantic.ranked(USER_A, {"core": ["example-rules"]}, "câu hỏi") is None
    assert seen == []
    assert "make ai-up" in caplog.text


def test_no_vectors_yet_falls_back(monkeypatch):
    monkeypatch.setattr(semantic.embedding, "embedder", FixedEmbedder)
    hasura(monkeypatch, 200, {"data": {"platform_search_passages": []}})
    assert semantic.ranked(USER_A, {"core": ["example-rules"]}, "câu hỏi") is None


def question(text: str) -> Question:
    return Question(app="core", documents=["example-rules", "example-rules-amendment"], question=text)


def test_keyword_is_the_default_and_never_embeds(monkeypatch):
    assert settings.retrieval == "keyword"
    monkeypatch.setattr(semantic, "ranked", lambda *args: pytest.fail("không được tìm theo nghĩa"))
    monkeypatch.setattr(retrieval, "fetch", lambda caller, app, documents: PASSAGES)
    text = "Phòng họp được đặt trước tối đa bao nhiêu ngày?"
    assert pipeline._evidence(USER_A, question(text), text) == retrieval.evidence(text, PASSAGES)


def test_hybrid_without_model_uses_keyword_path(monkeypatch):
    monkeypatch.setattr(pipeline, "settings", dataclasses.replace(settings, retrieval="hybrid"))
    monkeypatch.setattr(semantic, "ranked", lambda *args: None)
    monkeypatch.setattr(retrieval, "fetch", lambda caller, app, documents: PASSAGES)
    text = "Phòng họp được đặt trước tối đa bao nhiêu ngày?"
    assert pipeline._evidence(USER_A, question(text), text) == retrieval.evidence(text, PASSAGES)


def test_hybrid_uses_its_own_threshold_and_never_reads_every_passage(monkeypatch):
    monkeypatch.setattr(
        pipeline, "settings", dataclasses.replace(settings, retrieval="hybrid", hybrid_min_score=0.6)
    )
    monkeypatch.setattr(semantic, "ranked", lambda *args: [(0.8, BOOKING), (0.59, AMENDMENT)])
    monkeypatch.setattr(retrieval, "fetch", lambda *args: pytest.fail("không được đọc mọi đoạn"))
    sentences = pipeline._evidence(USER_A, question("phòng họp"), "phòng họp")
    assert {s.passage for s in sentences} == {BOOKING}
    assert sentences[0].id == "p1.s1"
