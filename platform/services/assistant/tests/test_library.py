# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử kho tài liệu chung mức 1 (library.py, ADR 0021 bổ sung 2026-12-05) với Hasura giả: `documents:
# unit` tìm mọi văn bản của các gói đang bật ở đơn vị, trừ văn bản mẫu của lõi; danh sách khai sẵn chạy như
# trước; trần số đoạn áp trên cả kho khi văn bản đến từ hai gói, cả tìm theo từ khóa lẫn tìm kết hợp; câu
# trích giữ tên văn bản của từng gói.

import dataclasses

import pytest

from app import library, pipeline, retrieval, semantic
from app.errors import Denied
from app.retrieval import Passage
from app.schemas import Question
from tests.passages import BOOKING, USER_A
from tests.test_semantic import INFO, FixedEmbedder

AREA = Passage(
    "co-so-mau",
    "Quy chế mẫu về cơ sở (hư cấu cho kiểm thử)",
    "d-9",
    "Điều 9",
    "Cơ sở được kiểm kê mỗi năm một lần.",
)
STORE = Passage(
    "kho-quy-che",
    "Quy chế kho (hư cấu cho kiểm thử)",
    "d-2",
    "Điều 2",
    "Phiếu xuất kho được lập trong 3 ngày.",
)
ENABLED = [
    {"tenant_id": "xa-a", "app": "facilities-commune"},
    {"tenant_id": "xa-a", "app": "supplies-commune"},
    {"tenant_id": "xa-b", "app": "other-tenant-app"},
]
DOCUMENTS = [
    {"tenant_id": "xa-a", "app": "facilities-commune", "document_id": "co-so-mau", "title": AREA.title},
    {"tenant_id": "xa-a", "app": "supplies-commune", "document_id": "kho-quy-che", "title": STORE.title},
    {"tenant_id": "xa-b", "app": "supplies-commune", "document_id": "khac", "title": "Của tenant khác"},
    {"tenant_id": "xa-a", "app": "unit", "document_id": "quy-che-mot-cua", "title": "Quy chế một cửa"},
]
BY_APP = {"facilities-commune": [AREA], "supplies-commune": [STORE], "core": [BOOKING], "unit": []}


@pytest.fixture
def hasura(monkeypatch):
    sent: list[dict] = []

    def post(caller, body):
        sent.append(body)
        if body["query"] == library.APPS:
            return {"platform_apps_by_tenant": ENABLED}
        if body["query"] == library.DOCUMENTS:
            apps = body["variables"]["apps"]
            return {"platform_knowledge_documents": [r for r in DOCUMENTS if r["app"] in apps]}
        if body["query"] == retrieval.TITLES:
            return {"platform_knowledge_documents": []}
        raise AssertionError(body["query"])

    monkeypatch.setattr(retrieval, "post", post)
    return sent


def test_unit_scope_is_every_enabled_package_without_core_samples(hasura):
    found = library.shelf(USER_A, "facilities-commune", "unit")
    assert [(d.app, d.document_id, d.title) for d in found] == [
        ("facilities-commune", "co-so-mau", AREA.title),
        ("supplies-commune", "kho-quy-che", STORE.title),
        ("unit", "quy-che-mot-cua", "Quy chế một cửa"),
    ]
    # Gói đang bật đọc bằng token người hỏi, cộng văn bản đơn vị tự tải lên (ADR 0119); lõi không nằm trong danh
    # sách hỏi, gói tenant khác bị bỏ.
    asked = hasura[-1]["variables"]["apps"]
    assert asked == ["facilities-commune", "supplies-commune", "unit"]
    assert library.groups(USER_A, "facilities-commune", "unit") == {
        "facilities-commune": ["co-so-mau"],
        "supplies-commune": ["kho-quy-che"],
        "unit": ["quy-che-mot-cua"],
    }


def test_core_sample_item_keeps_core_documents(hasura):
    library.shelf(USER_A, "core", "unit")
    assert "core" in hasura[-1]["variables"]["apps"]


def test_listed_documents_need_no_extra_read(hasura):
    assert library.groups(USER_A, "core", ["example-rules"]) == {"core": ["example-rules"]}
    assert hasura == []
    # Tên văn bản chưa nạp là mã của nó.
    assert [d.title for d in library.shelf(USER_A, "core", ["example-rules"])] == ["example-rules"]


def unit_question(text: str) -> Question:
    return Question(app="facilities-commune", documents="unit", question=text)


def test_keyword_top_passages_span_two_packages(hasura, monkeypatch):
    fetched = []

    def fetch(caller, app, documents):
        fetched.append((app, documents))
        return BY_APP[app]

    monkeypatch.setattr(retrieval, "fetch", fetch)
    # Ngưỡng 0 cho cả hai đoạn qua: chỉ trần một đoạn quyết định đoạn nào ở lại.
    narrow = dataclasses.replace(retrieval.settings, top_passages=1, min_score=0)
    monkeypatch.setattr(retrieval, "settings", narrow)
    text = "Phiếu xuất kho được lập trong bao nhiêu ngày?"
    sentences = pipeline._evidence(USER_A, unit_question(text), text)
    assert len(retrieval.rank(text, [AREA, STORE])) == 2
    assert fetched == [
        ("facilities-commune", ["co-so-mau"]),
        ("supplies-commune", ["kho-quy-che"]),
        ("unit", ["quy-che-mot-cua"]),
    ]
    # Đoạn gần nhất là của gói kho, dù mục là của gói cơ sở: trần một đoạn áp trên cả kho.
    assert {s.passage for s in sentences} == {STORE}
    assert {s.passage.title for s in sentences} == {STORE.title}


def test_hybrid_merges_candidates_of_two_packages(hasura, monkeypatch):
    searched = []

    def search(caller, app, documents, vector, info):
        searched.append(app)
        return [(0.9, STORE)] if app == "supplies-commune" else [(0.3, AREA)]

    monkeypatch.setattr(pipeline, "settings", dataclasses.replace(pipeline.settings, retrieval="hybrid"))
    monkeypatch.setattr(semantic, "settings", dataclasses.replace(semantic.settings, hybrid_weight=1.0))
    monkeypatch.setattr(semantic.embedding, "embedder", FixedEmbedder)
    monkeypatch.setattr(semantic, "search", search)
    scored = semantic.ranked(USER_A, {"facilities-commune": ["co-so-mau"], "supplies-commune": ["x"]}, "kho")
    assert [p for _, p in scored] == [STORE, AREA]
    assert searched == ["facilities-commune", "supplies-commune"]
    assert INFO.model == "bge-m3:567m"


def test_files_cannot_use_the_unit_scope(hasura):
    question = Question(app="files", documents="unit", question="Tệp nói gì?", source="x")
    with pytest.raises(Denied) as refused:
        pipeline._evidence(USER_A, question, "Tệp nói gì?")
    assert refused.value.status == 400


def test_request_accepts_unit_or_a_list_only():
    assert unit_question("?").documents == "unit"
    with pytest.raises(ValueError):
        Question(app="core", documents="all", question="?")
    with pytest.raises(ValueError):
        Question(app="core", documents=[], question="?")
