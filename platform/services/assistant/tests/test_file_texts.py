# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm câu hỏi về tệp tải lên (ADR 0092): chữ nhận dạng đọc qua quan hệ file_text của bảng nối bằng token
# người hỏi, dòng của tenant khác bị bỏ, mỗi đoạn của mỗi trang thành một đoạn tìm được, và câu trả lời đi
# qua cùng bước kiểm câu trích, có ghi câu đến từ chữ nhận dạng. Hasura được thay bằng máy chủ giả trong
# tiến trình.

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import file_texts, journal
from app.auth import caller_from_token
from app.deps import model
from app.main import app
from tests.passages import USER_A
from tests.test_routes import FakeModel

FILE = "6f1c2b0e-1111-4000-8000-000000000001"
OTHER = "6f1c2b0e-2222-4000-8000-000000000002"
SOURCE = "app_drive_document_files"
PAGES = [
    "Quyết định phân cấp quản lý chợ cho xã.\n\nĐiều 2. Giao Ủy ban nhân dân xã tổ chức thực hiện.",
    "Quyết định có hiệu lực sau 15 ngày kể từ ngày ký.",
]


def hasura(monkeypatch, rows: list[dict], body: dict | None = None) -> list[httpx.Request]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        links = [{"file_text": row} for row in rows]
        return httpx.Response(200, json=body or {"data": {"rows": links}})

    monkeypatch.setattr(file_texts, "_client", httpx.Client(transport=httpx.MockTransport(handler)))
    return seen


def row(tenant: str, file_id: str = FILE) -> dict:
    return {"tenant_id": tenant, "file_id": file_id, "name": "quyet-dinh-scan.pdf", "pages": PAGES}


def test_reads_with_askers_token_and_drops_other_tenants(monkeypatch):
    # Một tệp nằm ở hai dòng nối thì chỉ tính một lần; dòng nối mà Hasura trả file_text rỗng bị bỏ.
    seen = hasura(monkeypatch, [row("xa-a"), row("xa-b", OTHER), row("xa-a"), None])
    found = file_texts.fetch(USER_A, [FILE, OTHER], SOURCE)
    assert seen[0].headers["Authorization"] == "Bearer token-of-user-a"
    sent = json.loads(seen[0].content)
    assert sent["variables"] == {"ids": [FILE, OTHER]}
    # Chữ chỉ đọc qua dòng nối của gói, không qua trường gốc platform_file_texts (không còn cho người dùng).
    assert sent["query"].startswith("query FileTexts($ids: [uuid!]!) { rows: app_drive_document_files(")
    assert "platform_file_texts" not in sent["query"]
    assert [(p.document_id, p.passage_id, p.label, p.ocr) for p in found] == [
        (FILE, "t1-d1", "Trang 1, đoạn 1", True),
        (FILE, "t1-d2", "Trang 1, đoạn 2", True),
        (FILE, "t2-d1", "Trang 2, đoạn 1", True),
    ]
    assert found[1].text == "Điều 2. Giao Ủy ban nhân dân xã tổ chức thực hiện."


def test_document_that_is_not_a_file_id_is_rejected(monkeypatch):
    hasura(monkeypatch, [])
    with pytest.raises(file_texts.Denied) as error:
        file_texts.fetch(USER_A, ["example-rules"], SOURCE)
    assert error.value.status == 400


@pytest.mark.parametrize("source", [None, "", "app_x) { id } q: platform_file_texts(", "a b"])
def test_missing_or_unsafe_source_is_rejected_before_any_call(monkeypatch, source):
    seen = hasura(monkeypatch, [])
    with pytest.raises(file_texts.Denied) as error:
        file_texts.fetch(USER_A, [FILE], source)
    assert error.value.status == 400
    assert seen == []


def test_table_without_file_text_is_a_question_error(monkeypatch):
    body = {
        "errors": [{"message": "field 'file_text' not found", "extensions": {"code": "validation-failed"}}]
    }
    hasura(monkeypatch, [], body)
    with pytest.raises(file_texts.Denied) as error:
        file_texts.fetch(USER_A, [FILE], "app_x_items")
    assert error.value.status == 400


def test_other_graphql_error_is_a_server_error(monkeypatch):
    hasura(monkeypatch, [], {"errors": [{"message": "boom", "extensions": {"code": "unexpected"}}]})
    with pytest.raises(file_texts.Denied) as error:
        file_texts.fetch(USER_A, [FILE], SOURCE)
    assert error.value.status == 502


def test_source_only_with_files(monkeypatch):
    monkeypatch.setattr(journal, "record", lambda *args, **kwargs: None)
    monkeypatch.setitem(app.dependency_overrides, caller_from_token, lambda: USER_A)
    monkeypatch.setitem(app.dependency_overrides, model, lambda: FakeModel({"answerable": False}))
    body = {"question": "Hỏi gì?", "app": "core", "documents": ["example-rules"], "source": SOURCE}
    response = TestClient(app).post("/v1/assistant/questions", json=body)
    assert response.status_code == 400


@pytest.fixture
def asked(monkeypatch):
    hasura(monkeypatch, [row("xa-a")])
    monkeypatch.setattr(journal, "record", lambda *args, **kwargs: None)
    monkeypatch.setitem(app.dependency_overrides, caller_from_token, lambda: USER_A)

    def install(fake):
        monkeypatch.setitem(app.dependency_overrides, model, lambda: fake)
        body = {
            "question": "Quyết định có hiệu lực sau bao nhiêu ngày?",
            "app": "files",
            "documents": [FILE],
            "source": SOURCE,
        }
        return TestClient(app).post("/v1/assistant/questions", json=body).json()

    return install


def test_answer_quotes_ocr_text_and_marks_it(asked):
    result = asked(
        FakeModel({"answerable": True, "answer": "Sau 15 ngày kể từ ngày ký.", "sentences": ["p1.s1"]})
    )
    assert result["outcome"] == "answered"
    assert result["citations"] == [
        {
            "document_id": FILE,
            "title": "quyet-dinh-scan.pdf",
            "passage_id": "t2-d1",
            "label": "Trang 2, đoạn 1",
            "sentence": "Quyết định có hiệu lực sau 15 ngày kể từ ngày ký.",
            "ocr": True,
        }
    ]


def test_invented_number_is_still_refused(asked):
    result = asked(FakeModel({"answerable": True, "answer": "Sau 30 ngày.", "sentences": ["p1.s1"]}))
    assert result["outcome"] == "refused"
    assert "30" in result["reason"]
