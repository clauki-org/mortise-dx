# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm câu hỏi về tệp tải lên (ADR 0092): chữ nhận dạng đọc qua GraphQL bằng token người hỏi, dòng của tenant
# khác bị bỏ, mỗi đoạn của mỗi trang thành một đoạn tìm được, và câu trả lời đi qua cùng bước kiểm câu trích,
# có ghi câu đến từ chữ nhận dạng. Hasura được thay bằng máy chủ giả trong tiến trình.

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
PAGES = [
    "Quyết định phân cấp quản lý chợ cho xã.\n\nĐiều 2. Giao Ủy ban nhân dân xã tổ chức thực hiện.",
    "Quyết định có hiệu lực sau 15 ngày kể từ ngày ký.",
]


def hasura(monkeypatch, rows: list[dict]) -> list[httpx.Request]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"data": {"platform_file_texts": rows}})

    monkeypatch.setattr(file_texts, "_client", httpx.Client(transport=httpx.MockTransport(handler)))
    return seen


def row(tenant: str, file_id: str = FILE) -> dict:
    return {"tenant_id": tenant, "file_id": file_id, "name": "quyet-dinh-scan.pdf", "pages": PAGES}


def test_reads_with_askers_token_and_drops_other_tenants(monkeypatch):
    seen = hasura(monkeypatch, [row("xa-a"), row("xa-b", OTHER)])
    found = file_texts.fetch(USER_A, [FILE, OTHER])
    assert seen[0].headers["Authorization"] == "Bearer token-of-user-a"
    assert json.loads(seen[0].content)["variables"] == {"ids": [FILE, OTHER]}
    assert [(p.document_id, p.passage_id, p.label, p.ocr) for p in found] == [
        (FILE, "t1-d1", "Trang 1, đoạn 1", True),
        (FILE, "t1-d2", "Trang 1, đoạn 2", True),
        (FILE, "t2-d1", "Trang 2, đoạn 1", True),
    ]
    assert found[1].text == "Điều 2. Giao Ủy ban nhân dân xã tổ chức thực hiện."


def test_document_that_is_not_a_file_id_is_rejected(monkeypatch):
    hasura(monkeypatch, [])
    with pytest.raises(file_texts.Denied) as error:
        file_texts.fetch(USER_A, ["example-rules"])
    assert error.value.status == 400


@pytest.fixture
def asked(monkeypatch):
    hasura(monkeypatch, [row("xa-a")])
    monkeypatch.setattr(journal, "record", lambda *args, **kwargs: None)
    monkeypatch.setitem(app.dependency_overrides, caller_from_token, lambda: USER_A)

    def install(fake):
        monkeypatch.setitem(app.dependency_overrides, model, lambda: fake)
        body = {"question": "Quyết định có hiệu lực sau bao nhiêu ngày?", "app": "files", "documents": [FILE]}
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
