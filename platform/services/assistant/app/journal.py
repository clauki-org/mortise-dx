# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Nhật ký câu hỏi (ADR 0021, bước 6): mỗi câu hỏi đã qua bước kiểm đầu vào một dòng trong
# platform.assistant_questions, ghi bằng vai trò CSDL `assistant` chỉ được thêm dòng. Không ghi được thì
# main.py không trả câu trả lời: câu hỏi nào cũng phải có dấu vết. Câu hỏi dữ liệu (ADR 0027, ADR 0034) ghi
# câu truy vấn và số dòng, không ghi dòng kết quả; câu do mô hình viết ghi thêm mô hình và số lượt; câu hỏi
# theo ý định (ADR 0084) ghi thêm ý định, mã luật và loại quyết định. Bản nháp cấu hình gói (ADR 0071) ghi qua
# draft_journal.py, bằng cùng hàm `write`.

import json
import logging
from typing import TYPE_CHECKING

import pg8000.native
from opentelemetry import trace
from pg8000.exceptions import DatabaseError, InterfaceError

from .config import settings
from .errors import Denied
from .retrieval import Caller
from .schemas import Answer, DataAnswer, DataQuery, DataQuestion, Question

if TYPE_CHECKING:
    from .intent_flow import Progress as IntentProgress

log = logging.getLogger("assistant.journal")
# pg8000.native không có instrumentation của OpenTelemetry: span tự viết quanh lần ghi nhật ký (ADR 0038),
# không ghi câu SQL hay tham số (câu hỏi, người hỏi). Tắt truy vết thì span không làm gì.
_tracer = trace.get_tracer(__name__)

INSERT = """
INSERT INTO platform.assistant_questions
    (tenant_id, asked_by, app, documents, question, outcome, answer, reason, citations, model, model_provider,
    model_host, duration_ms, item, query, row_count, attempts, intent, rule_codes, decision)
VALUES (:tenant, :sub, :app, CAST(:documents AS text[]), :question, :outcome, :answer, :reason,
    CAST(:citations AS jsonb), :model, :model_provider, :model_host, :duration_ms, :item, :query, :row_count,
    :attempts, CAST(:intent AS jsonb), CAST(:rule_codes AS text[]), :decision)
"""
# Cột của hỏi dữ liệu theo ý định (ADR 0084); trống ở mọi đường khác.
NO_INTENT = {"intent": None, "rule_codes": None, "decision": None}


def _connect() -> pg8000.native.Connection:
    return pg8000.native.Connection(
        settings.db_user,
        host=settings.db_host,
        database=settings.db_name,
        password=settings.db_password,
        timeout=10,
    )


def record(
    caller: Caller, question: Question, duration_ms: int, answer: Answer | None, failure: str = ""
) -> None:
    """Ghi một câu hỏi: `answer` là câu trả lời hay lời từ chối; None kèm `failure` khi lỗi chặn trả lời."""
    params = {
        "tenant": caller.tenant,
        "sub": caller.sub,
        "app": question.app,
        # pg8000 đổi list thành mảng PostgreSQL và tự thoát ký tự trong từng phần tử.
        # Kho tài liệu chung ghi đúng chữ `unit` mục đã khai, không ghi danh sách văn bản lúc hỏi.
        "documents": (
            [question.documents] if isinstance(question.documents, str) else list(question.documents)
        ),
        "question": question.question.strip(),
        "outcome": answer.outcome if answer else "failed",
        "answer": answer.answer if answer else None,
        "reason": answer.reason if answer else failure,
        "citations": json.dumps(
            [c.model_dump() for c in answer.citations] if answer else [], ensure_ascii=False
        ),
        # Lấy từ cấu hình chứ không từ câu trả lời: dòng của câu hỏi lỗi hay từ chối không gọi mô hình
        # cũng ghi câu hỏi lẽ ra đi tới đâu, kể cả khi cấu hình sai (providers.Unconfigured).
        "model": settings.model,
        "model_provider": settings.llm_provider,
        "model_host": settings.llm_host,
        "duration_ms": duration_ms,
        "item": None,
        "query": None,
        "row_count": None,
        "attempts": None,
        **NO_INTENT,
    }
    write(caller, params)


def record_data(
    caller: Caller, request: DataQuery, duration_ms: int, answer: DataAnswer | None, failure: str = ""
) -> None:
    """Ghi một câu hỏi dữ liệu: `answer` là bảng hay lời từ chối; None kèm `failure` khi lỗi chặn trả lời.

    Câu chạy từ câu mẫu không qua mô hình, nên `model` và `attempts` trống."""
    outcome = "failed"
    if answer:
        outcome = "answered" if answer.outcome == "data" else "refused"
    params = {
        "tenant": caller.tenant,
        "sub": caller.sub,
        "app": request.app,
        "documents": [],
        "question": request.question.strip(),
        "outcome": outcome,
        "answer": None,
        "reason": answer.reason if answer else failure,
        "citations": "[]",
        "model": None,
        "model_provider": None,
        "model_host": None,
        "duration_ms": duration_ms,
        "item": request.item,
        "query": answer.query if answer else request.query,
        "row_count": sum(len(table.rows) for table in answer.tables) if outcome == "answered" else None,
        "attempts": None,
        **NO_INTENT,
    }
    write(caller, params)


def record_data_question(
    caller: Caller,
    request: DataQuestion,
    duration_ms: int,
    answer: DataAnswer | None,
    failure: str = "",
    query: str | None = None,
    attempts: int | None = None,
) -> None:
    """Ghi một câu hỏi dữ liệu gõ tự do (ADR 0034): như record_data, kèm mô hình và số lượt mô hình viết câu.

    `answer` None kèm `failure` khi lỗi chặn trả lời; khi đó `query` và `attempts` là phần đã có trước lỗi."""
    outcome = "failed"
    if answer:
        outcome = "answered" if answer.outcome == "data" else "refused"
        query, attempts = answer.query, answer.attempts
    params = {
        "tenant": caller.tenant,
        "sub": caller.sub,
        "app": request.app,
        "documents": [],
        "question": request.question.strip(),
        "outcome": outcome,
        "answer": None,
        "reason": answer.reason if answer else failure,
        "citations": "[]",
        # Từ cấu hình như record(): dòng của câu lỗi trước khi gọi được mô hình vẫn ghi câu hỏi lẽ ra đi tới
        # đâu, và ràng buộc "có mô hình hay có câu truy vấn" của bảng luôn được thỏa.
        "model": settings.model,
        "model_provider": settings.llm_provider,
        "model_host": settings.llm_host,
        "duration_ms": duration_ms,
        "item": request.item,
        # Mô hình từ chối thì không có câu nào: NULL, không phải chuỗi rỗng, để "có query" vẫn nghĩa là có
        # câu.
        "query": query or None,
        "row_count": sum(len(table.rows) for table in answer.tables) if outcome == "answered" else None,
        "attempts": attempts,
        **NO_INTENT,
    }
    write(caller, params)


def record_intent_question(
    caller: Caller,
    request: DataQuestion,
    duration_ms: int,
    answer: DataAnswer | None,
    progress: "IntentProgress",
    failure: str = "",
) -> None:
    """Ghi một câu hỏi theo ý định (ADR 0084): như record_data_question, kèm ý định mô hình dịch, mã luật
    và loại quyết định. Lời từ chối vì quyền (K2) cũng là một dòng; câu trả lời theo mẫu không vào nhật ký
    vì nó chứa số của dòng kết quả."""
    outcome = "failed"
    if answer:
        outcome = "answered" if answer.outcome == "data" else "refused"
    params = {
        "tenant": caller.tenant,
        "sub": caller.sub,
        "app": request.app,
        "documents": [],
        "question": request.question.strip(),
        "outcome": outcome,
        "answer": None,
        "reason": answer.reason if answer else failure,
        "citations": "[]",
        "model": settings.model,
        "model_provider": settings.llm_provider,
        "model_host": settings.llm_host,
        "duration_ms": duration_ms,
        "item": request.item,
        # Câu đã dựng, kể cả khi Hasura từ chối nó; NULL khi luật từ chối trước khi dựng câu.
        "query": (answer.query if answer else None) or progress.query,
        "row_count": progress.rows if outcome == "answered" else None,
        "attempts": 1 if progress.intent is not None or answer else None,
        "intent": json.dumps(progress.intent, ensure_ascii=False) if progress.intent is not None else None,
        "rule_codes": list(progress.codes),
        "decision": progress.decision,
    }
    write(caller, params)


@_tracer.start_as_current_span(
    "postgres INSERT",
    kind=trace.SpanKind.CLIENT,
    attributes={"db.system.name": "postgresql", "db.operation.name": "INSERT"},
    record_exception=False,
)
def write(caller: Caller, params: dict, insert: str = INSERT) -> None:
    """Thêm một dòng nhật ký bằng câu `insert`, ghi người làm cho nhật ký thay đổi; lỗi CSDL là 503."""
    try:
        connection = _connect()
    except (InterfaceError, DatabaseError) as error:
        log.error("Không kết nối được CSDL để ghi nhật ký câu hỏi: %s", error)
        raise Denied(503, "Không ghi được nhật ký câu hỏi; báo người vận hành kiểm tra `make ps`.") from error
    try:
        # Nhật ký thay đổi (core.audit_row) đọc người làm từ mortise.actor, chỉ sống trong giao dịch hiện tại.
        connection.run("BEGIN")
        connection.run("SELECT set_config('mortise.actor', :actor, true)", actor=caller.sub)
        connection.run(insert, **params)
        connection.run("COMMIT")
    except (InterfaceError, DatabaseError) as error:
        log.error("CSDL từ chối ghi nhật ký câu hỏi: %s", error)
        raise Denied(
            503, "Không ghi được nhật ký câu hỏi; báo người vận hành xem log của assistant."
        ) from error
    finally:
        _close(connection)


def _close(connection: pg8000.native.Connection) -> None:
    # Lỗi khi đóng không được đè lên kết quả của lần ghi: dòng đã COMMIT thì câu trả lời vẫn trả, ghi hỏng
    # thì người hỏi vẫn nhận 503 có lý do thay vì 500.
    try:
        connection.close()
    except (InterfaceError, DatabaseError, OSError) as error:
        log.warning("Không đóng được kết nối nhật ký câu hỏi: %s", error)
