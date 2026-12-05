# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Các đường văn bản đơn vị (ADR 0119) qua route, với CSDL, API tệp và bộ tính véc-tơ thay bằng bản giả: chỉ
# quản trị đơn vị gọi được; đơn vị luôn lấy từ token, nên quản trị xã khác không thấy, không xóa được văn bản
# của xã này; tệp bị từ chối thì không lưu gì; tải lên xong thì có đoạn để trợ lý tìm theo từ khóa, chưa cần
# véc-tơ.

import dataclasses

import pytest
from fastapi.testclient import TestClient

from app import retrieval, unit_documents, unit_index, unit_store
from app.auth import caller_from_token
from app.main import app
from app.retrieval import Caller, Passage
from tests.docx_files import MACRO, docx, legal, paragraph

client = TestClient(app)
ADMIN_A = Caller(sub="admin-a", tenant="xa-a", token="token-a", roles=("user", "tenant_admin"))  # noqa: S106
ADMIN_B = Caller(sub="admin-b", tenant="xa-b", token="token-b", roles=("user", "tenant_admin"))  # noqa: S106
USER_A = Caller(sub="user-a", tenant="xa-a", token="token-u", roles=("user",))  # noqa: S106
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class FakeStore:
    """Bảng văn bản và đoạn trong bộ nhớ, lọc theo tenant như câu SQL của unit_store."""

    def __init__(self):
        self.documents: dict[tuple[str, str], dict] = {}
        self.passages: dict[tuple[str, str], list[dict]] = {}

    def save(self, tenant, sub, document, passages):
        key = (tenant, document["document_id"])
        self.documents[key] = document | {"uploaded_by": sub}
        self.passages[key] = passages

    def list(self, tenant):
        return [
            {
                "app": unit_store.UNIT,
                "document_id": doc_id,
                "title": doc["title"],
                "source_url": doc["source_url"],
                "file_id": doc["file_id"],
                "uploaded_by": doc["uploaded_by"],
                "created_at": "2026-12-05T10:00:00Z",
                "passages": len(self.passages[(owner, doc_id)]),
                "embedded": 0,
            }
            for (owner, doc_id), doc in self.documents.items()
            if owner == tenant
        ]

    def delete(self, tenant, sub, document_id):
        self.passages.pop((tenant, document_id), None)
        return self.documents.pop((tenant, document_id), None) is not None


@pytest.fixture
def store(monkeypatch) -> FakeStore:
    fake = FakeStore()
    monkeypatch.setattr(unit_store, "save", fake.save)
    monkeypatch.setattr(unit_store, "documents", fake.list)
    monkeypatch.setattr(unit_store, "delete", fake.delete)
    monkeypatch.setattr(
        unit_documents, "_store_original", lambda caller, name, content: f"file-of-{caller.tenant}"
    )
    # Véc-tơ không tính trong kiểm thử: chỉ ghi lại đơn vị nào được xếp lượt.
    monkeypatch.setattr(unit_index, "run", lambda tenant: None)
    return fake


@pytest.fixture
def as_caller(monkeypatch):
    def use(caller: Caller) -> None:
        monkeypatch.setitem(app.dependency_overrides, caller_from_token, lambda: caller)

    return use


def upload(content: bytes, title: str = "Quy chế làm việc"):
    return client.post(
        "/v1/assistant/documents",
        params={"title": title, "name": "quy-che.docx"},
        content=content,
        headers={"Content-Type": DOCX},
    )


def test_upload_stores_passages_for_the_tenant_in_the_token(store, as_caller):
    as_caller(ADMIN_A)
    response = upload(legal())
    assert response.status_code == 201
    body = response.json()
    assert (body["source"], body["status"], body["passages"]) == ("unit", "missing_vectors", 4)
    assert body["file_id"] == "file-of-xa-a"
    assert list(store.documents) == [("xa-a", body["document_id"])]
    assert store.documents[("xa-a", body["document_id"])]["uploaded_by"] == "admin-a"


def test_other_unit_admin_cannot_see_or_delete_the_upload(store, as_caller):
    as_caller(ADMIN_A)
    document_id = upload(legal()).json()["document_id"]
    as_caller(ADMIN_B)
    assert client.post("/v1/assistant/documents/list").json()["documents"] == []
    deleted = client.post("/v1/assistant/documents/delete", json={"document_id": document_id})
    assert deleted.status_code == 404
    as_caller(ADMIN_A)
    assert [d["document_id"] for d in client.post("/v1/assistant/documents/list").json()["documents"]] == [
        document_id
    ]
    assert client.post("/v1/assistant/documents/delete", json={"document_id": document_id}).status_code == 204
    assert store.documents == {}


@pytest.mark.parametrize(
    ("method", "path", "kwargs"),
    [
        ("post", "/v1/assistant/documents/list", {}),
        ("post", "/v1/assistant/documents/delete", {"json": {"document_id": "unit-abc"}}),
        ("post", "/v1/assistant/documents/reindex", {}),
    ],
)
def test_non_admin_is_refused(store, as_caller, method, path, kwargs):
    as_caller(USER_A)
    response = getattr(client, method)(path, **kwargs)
    assert response.status_code == 403
    assert "quản trị đơn vị" in response.json()["error"]


def test_non_admin_upload_is_refused_before_anything_is_stored(store, as_caller):
    as_caller(USER_A)
    assert upload(legal()).status_code == 403
    assert store.documents == {}


@pytest.mark.parametrize(
    ("content", "status"),
    [
        (docx(paragraph("x"), main_type=MACRO), 422),
        (b"%PDF-1.7", 422),
        (b"", 400),
    ],
    ids=["macro", "pdf", "empty"],
)
def test_rejected_file_stores_nothing(store, as_caller, content, status):
    as_caller(ADMIN_A)
    assert upload(content).status_code == status
    assert store.documents == {}


def test_title_is_required(store, as_caller):
    as_caller(ADMIN_A)
    assert upload(legal(), title="   ").status_code == 400


def test_body_over_the_cap_is_refused(store, as_caller, monkeypatch):
    monkeypatch.setattr(
        unit_documents, "settings", dataclasses.replace(unit_documents.settings, document_max_bytes=100)
    )
    as_caller(ADMIN_A)
    assert upload(legal()).status_code == 413
    assert store.documents == {}


def test_uploaded_passages_are_found_by_keyword(store, as_caller):
    # Trợ lý đọc đoạn qua Hasura (ở đây là kho giả) và xếp theo từ khóa, không cần véc-tơ hay Ollama.
    as_caller(ADMIN_A)
    document_id = upload(legal()).json()["document_id"]
    passages = [
        Passage(document_id, "Quy chế làm việc", p["id"], p["label"], p["text"])
        for p in store.passages[("xa-a", document_id)]
    ]
    best = retrieval.rank("Họp giao ban vào ngày nào?", passages)[0][1]
    assert best.passage_id == "art-3"
