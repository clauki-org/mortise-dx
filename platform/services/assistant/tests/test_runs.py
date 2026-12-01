# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử dòng giám sát trợ lý (ADR 0091): mã lý do suy từ cấu trúc của kết quả chứ không chép chữ, dòng
# không mang câu hỏi, câu trả lời hay câu truy vấn, lỗi ghi không đổi phản hồi, lỗi đầu vào không ghi, lỗi
# phía máy chủ ghi `error` theo mã HTTP. Route chạy với Hasura và mô hình giả; dòng ghi qua runs_recorded
# của conftest.

import pytest
from fastapi.testclient import TestClient

from app import data_run, journal, pipeline, retrieval, runs
from app.auth import caller_from_token
from app.deps import model
from app.draft_schemas import PackageDraft
from app.errors import Denied
from app.main import app
from app.schemas import Answer, DataAnswer, IntentDecision, ModelInfo
from tests.passages import PASSAGES, USER_A

# Bản thật của runs.record, lấy trước khi fixture tự động của conftest thay nó.
REAL_RECORD = runs.record
INFO = ModelInfo(name="fake", provider="ollama", location="local", host=None)
PRIVATE = "Lương cơ sở của ông Nguyễn Văn A là bao nhiêu?"
client = TestClient(app)


def answer(outcome="refused", reason=None, info=None) -> Answer:
    return Answer(outcome=outcome, answer=None, reason=reason, citations=[], model=info)


def data(outcome="refused", reason="lý do", by=None) -> DataAnswer:
    return DataAnswer(outcome=outcome, reason=reason, query="{ x }", tables=[], refused_by=by)


def rules(kind: str) -> DataAnswer:
    # Lời từ chối của bộ luật (ADR 0084): mã lý do theo loại, không theo chữ của lý do.
    decision = IntentDecision(kind=kind, codes=["R1"], choices=[], askable=[])
    return DataAnswer(
        outcome="refused", reason=PRIVATE, query="", tables=[], refused_by="rules", decision=decision
    )


def draft(outcome: str) -> PackageDraft:
    return PackageDraft.model_construct(outcome=outcome)


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (answer("answered", info=INFO), ("answered", None)),
        (answer(reason=pipeline.NO_EVIDENCE), ("refused", "no_evidence")),
        (answer(reason=pipeline.DECLINED, info=INFO), ("refused", "model_declined")),
        (answer(reason=f"Câu trả lời không qua bước kiểm: {PRIVATE}", info=INFO), ("refused", "unverified")),
        (data("data", None), ("answered", None)),
        (data(by="model"), ("refused", "model_declined")),
        (data(by="guard"), ("refused", "guard")),
        (data(by="hasura"), ("refused", "hasura")),
        (data(reason=data_run.HASURA_REFUSED), ("refused", "hasura")),
        (rules("K1"), ("refused", "rules_k1")),
        (rules("K2"), ("refused", "rules_k2")),
        (rules("K3"), ("refused", "rules_k3")),
        (data(reason=f"Bảng {PRIVATE} không được hỏi."), ("refused", "guard")),
        (draft("drafted"), ("answered", None)),
        (draft("partial"), ("answered", "partial_draft")),
        (draft("invalid"), ("refused", "invalid_draft")),
        (draft("refused"), ("refused", "model_declined")),
    ],
)
def test_reason_code_comes_from_the_shape_of_the_result(result, expected):
    assert runs.classify(result) == expected


@pytest.mark.parametrize(
    ("status", "code"), [(500, "unexpected"), (502, "upstream_error"), (503, "unavailable")]
)
def test_server_errors_map_to_a_code_by_status_only(status, code):
    assert runs.error_code(status) == code


def test_row_carries_no_question_answer_or_query(monkeypatch):
    written = []
    monkeypatch.setattr(journal, "write", lambda caller, params, insert: written.append((params, insert)))
    REAL_RECORD(USER_A, "documents", True, 12, "refused", "no_evidence")
    [(params, insert)] = written
    assert "platform.assistant_runs" in insert
    assert params == {
        "tenant": "xa-a",
        "sub": "u-a",
        "kind": "documents",
        "outcome": "refused",
        "reason_code": "no_evidence",
        "model": runs.settings.model,
        "model_provider": "ollama",
        "duration_ms": 12,
    }


def test_sample_data_query_records_no_model(monkeypatch):
    written = []
    monkeypatch.setattr(journal, "write", lambda caller, params, insert: written.append(params))
    REAL_RECORD(USER_A, "data", False, 3, "answered", None)
    assert (written[0]["model"], written[0]["model_provider"]) == (None, None)


def test_failed_write_is_logged_and_does_not_raise(monkeypatch, caplog):
    def refuse(caller, params, insert):
        raise Denied(503, "Không ghi được nhật ký câu hỏi.")

    monkeypatch.setattr(journal, "write", refuse)
    REAL_RECORD(USER_A, "drafts", True, 5, "answered", None)
    assert "Không ghi được dòng giám sát trợ lý" in caplog.text


@pytest.fixture
def use(monkeypatch):
    monkeypatch.setattr(journal, "record", lambda *args, **kwargs: None)
    monkeypatch.setattr(retrieval, "fetch", lambda caller, app_id, documents: PASSAGES)
    monkeypatch.setitem(app.dependency_overrides, caller_from_token, lambda: USER_A)

    def install(fake):
        monkeypatch.setitem(app.dependency_overrides, model, lambda: fake)

    return install


class Model:
    info = INFO

    def __init__(self, reply=None, error=None):
        self.reply, self.error = reply, error

    def generate(self, question, sentences):
        if self.error:
            raise self.error
        return self.reply


def ask(question: str) -> int:
    body = {"question": question, "app": "core", "documents": ["x"]}
    return client.post("/v1/assistant/questions", json=body).status_code


def test_route_records_one_row_per_answered_question(use, runs_recorded):
    use(Model({"answerable": False, "answer": "", "sentences": []}))
    assert ask("Phòng họp được đặt trước tối đa bao nhiêu ngày?") == 200
    assert runs_recorded == [("documents", "refused", "model_declined")]


def test_route_records_server_errors_but_not_input_errors(use, runs_recorded):
    use(Model(error=Denied(504, "Mô hình quá giờ.")))
    assert ask("Phòng họp được đặt trước tối đa bao nhiêu ngày?") == 504
    assert ask("   ") == 400
    assert runs_recorded == [("documents", "error", "timeout")]


def test_failed_run_write_keeps_the_original_error(use, monkeypatch):
    monkeypatch.setattr(runs, "record", REAL_RECORD)

    def refuse(caller, params, insert):
        raise Denied(503, "CSDL không nhận.")

    monkeypatch.setattr(journal, "write", refuse)
    use(Model(error=Denied(504, "Mô hình quá giờ.")))
    response = client.post(
        "/v1/assistant/questions",
        json={
            "question": "Phòng họp được đặt trước tối đa bao nhiêu ngày?",
            "app": "core",
            "documents": ["x"],
        },
    )
    assert (response.status_code, response.json()) == (504, {"error": "Mô hình quá giờ."})


def test_unexpected_recorder_failure_keeps_answer_and_error(use, monkeypatch):
    def broken(*args):
        raise RuntimeError("lỗi lạ")

    monkeypatch.setattr(runs, "record", broken)
    use(Model({"answerable": False, "answer": "", "sentences": []}))
    assert ask("Phòng họp được đặt trước tối đa bao nhiêu ngày?") == 200
    use(Model(error=Denied(503, "Mô hình đang bận.")))
    assert ask("Phòng họp được đặt trước tối đa bao nhiêu ngày?") == 503
