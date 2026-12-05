# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Trợ lý (ADR 0021, ADR 0027, ADR 0034, ADR 0071, ADR 0084), đứng sau APISIX tại /v1/assistant. Các đường: hỏi
# văn bản, nhận câu trả lời kèm câu trích đã kiểm hoặc lời từ chối có lý do (pipeline.py); chạy câu mẫu của
# mục hỏi dữ liệu, một câu GraphQL chỉ đọc đã qua guard, bằng token người hỏi, nhận bảng kèm câu đã chạy
# (data_run.py), không cần mô hình; hỏi dữ liệu gõ tự do, mô hình viết câu rồi câu đi cùng đường đó
# (data_question.py); soạn bản nháp cấu hình gói cho quản trị đơn vị, kiểm theo contracts/ (draft_routes.py
# gắn vào đây, ADR 0071); liệt kê điều người hỏi được hỏi về dữ liệu theo lớp ngữ nghĩa của gói
# (semantic_view.py, ADR 0084); xem, xóa lịch sử hội thoại, và viết lại câu hỏi tiếp thành câu đầy đủ trước
# khi hỏi văn bản hay hỏi dữ liệu (conversations.py, ADR 0101); hỏi chung văn bản và dữ liệu ở một màn hình,
# dịch vụ chọn đường (routed.py gắn vào đây, ADR 0099); quản trị đơn vị tải lên, xóa văn bản Word của đơn vị
# làm căn cứ (unit_documents.py gắn vào đây, ADR 0119). Mô hình là Ollama ở profile `ai` hay một API tương
# thích OpenAI theo cấu hình (providers.py).

import logging
import time

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from . import conversations, data_question, data_run, intent_flow, journal, semantic_layer, semantic_view
from .config import settings
from .deps import UNEXPECTED, CallerDep, ModelDep, choose_model, elapsed_ms, question_text
from .draft_routes import router as draft_router
from .errors import Denied
from .pipeline import ask
from .routed import router as routed_router
from .runs import monitored
from .schemas import Answer, Askable, DataAnswer, DataQuery, DataQuestion, ErrorBody, Question, SemanticsQuery
from .unit_documents import router as unit_documents_router

# Chỉ logger của dịch vụ ở mức cấu hình; gốc để WARNING, vì httpx ghi mỗi yêu cầu ở mức INFO. Không cấu hình
# gì thì Python chỉ in WARNING trở lên và dòng INFO của mỗi lời gọi mô hình không tới log của container.
logging.basicConfig(format="%(levelname)s %(name)s: %(message)s")
logging.getLogger("assistant").setLevel(settings.log_level)

# openapi_url=None: không phục vụ tài liệu qua cổng; hợp đồng nằm trong contracts/.
app = FastAPI(
    title="Mortise DX assistant API", version="0.1.0", docs_url=None, redoc_url=None, openapi_url=None
)
app.include_router(draft_router)
app.include_router(conversations.router)
app.include_router(routed_router)
app.include_router(unit_documents_router)
choose_model()
log = logging.getLogger("assistant")


@app.exception_handler(Denied)
def denied(_: Request, error: Denied) -> JSONResponse:
    return JSONResponse({"error": error.reason}, status_code=error.status)


# Thân yêu cầu sai dạng trả 400 kèm lý do ngắn, cùng dạng {"error": "..."} như mọi lỗi khác.
@app.exception_handler(RequestValidationError)
def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
    first = error.errors()[0]
    where = ".".join(str(part) for part in first["loc"][1:]) or "thân yêu cầu"
    return JSONResponse({"error": f"Yêu cầu không hợp lệ ở {where}: {first['msg']}."}, status_code=400)


@app.exception_handler(HTTPException)
def http_error(_: Request, error: HTTPException) -> JSONResponse:
    reasons = {404: "Không có đường này.", 405: "Đường này chỉ nhận POST."}
    return JSONResponse(
        {"error": reasons.get(error.status_code, error.detail)}, status_code=error.status_code
    )


# Healthcheck của Docker, không đi qua cổng nên không thuộc hợp đồng.
@app.get("/healthz", include_in_schema=False)
def healthz() -> dict:
    return {"status": "ok"}


@app.post(
    "/v1/assistant/questions",
    response_model=Answer,
    responses={code: {"model": ErrorBody} for code in (400, 401, 403, 500, 502, 503, 504)},
)
@monitored("documents")
def questions(question: Question, caller: CallerDep, chosen: ModelDep) -> Answer:
    """Trả lời từ các văn bản được hỏi, chỉ trong các đoạn mà token người hỏi đọc được.

    Không đủ căn cứ hay câu trả lời không qua bước kiểm thì `outcome` là `refused` kèm lý do (mã 200). Mỗi câu
    hỏi được ghi nhật ký; không ghi được thì trả 503 thay cho câu trả lời.
    """
    started = time.monotonic()
    typed = question_text(question.question)
    # Câu hỏi tiếp (ADR 0101) đi tiếp bằng câu đầy đủ: tìm đoạn, mô hình và nhật ký đều thấy câu đó.
    question, resolved = conversations.resolve(caller, question, typed, chosen)
    try:
        answer = ask(caller, question, chosen)
    except Denied as error:
        # Lỗi đầu vào (4xx) không phải câu hỏi đã được xử lý; lỗi phía máy chủ thì có, và phải để lại dấu vết.
        if error.status >= 500:
            journal.record(caller, question, elapsed_ms(started), None, error.reason)
        raise
    except Exception as error:
        # Lỗi không lường trước cũng phải có dòng nhật ký, như docs/api.md hứa. Chi tiết chỉ vào log của
        # dịch vụ: nội dung lỗi có thể chứa dữ liệu nội bộ, không đưa vào nhật ký hay vào phản hồi.
        log.exception("Lỗi không lường trước khi trả lời câu hỏi")
        journal.record(caller, question, elapsed_ms(started), None, UNEXPECTED)
        raise Denied(500, UNEXPECTED) from error
    journal.record(caller, question, elapsed_ms(started), answer)
    conversations.remember(caller, question, typed, resolved)
    return answer.model_copy(update={"understood_as": resolved})


@app.post(
    "/v1/assistant/data-queries",
    response_model=DataAnswer,
    responses={code: {"model": ErrorBody} for code in (400, 401, 403, 404, 500, 502, 503)},
)
@monitored("data", uses_model=False)
def data_queries(request: DataQuery, caller: CallerDep) -> DataAnswer:
    """Chạy một câu GraphQL chỉ đọc trên các bảng mà mục menu `item` của gói `app` khai, bằng token người hỏi.

    Câu không qua guard hay bị Hasura từ chối thì `outcome` là `refused` kèm lý do và câu bị từ chối (mã
    200). Mục menu không có trong tenant của token, hay không hỏi dữ liệu, là 404. Mỗi câu được ghi nhật ký
    kèm câu truy vấn và số dòng, không kèm dòng; không ghi được thì trả 503 thay cho bảng.
    """
    started = time.monotonic()
    typed = question_text(request.question)
    try:
        answer = data_run.answer(caller, request, data_run.data_config(caller, request.app, request.item))
    except Denied as error:
        if error.status >= 500:
            journal.record_data(caller, request, elapsed_ms(started), None, error.reason)
        raise
    except Exception as error:
        log.exception("Lỗi không lường trước khi chạy câu hỏi dữ liệu")
        journal.record_data(caller, request, elapsed_ms(started), None, UNEXPECTED)
        raise Denied(500, UNEXPECTED) from error
    journal.record_data(caller, request, elapsed_ms(started), answer)
    # Câu mẫu đã chạy là một câu đã hỏi của cuộc hội thoại (ADR 0101): "xe đó sẵn sàng chưa" sau câu mẫu "Có
    # những xe nào?" cần câu mẫu đó làm ngữ cảnh. Câu bị từ chối cũng nhớ, như câu gõ tự do.
    conversations.remember(caller, request, typed, None)
    return answer


@app.post(
    "/v1/assistant/data-questions",
    response_model=DataAnswer,
    responses={code: {"model": ErrorBody} for code in (400, 401, 403, 404, 500, 502, 503, 504)},
)
@monitored("data")
def data_questions(request: DataQuestion, caller: CallerDep, chosen: ModelDep) -> DataAnswer:
    """Trả lời câu hỏi dữ liệu gõ tự do: mô hình viết một câu GraphQL chỉ đọc, câu qua guard rồi chạy.

    Với ASSISTANT_DATA_MODE=intents (ADR 0084), mô hình chỉ dịch câu hỏi thành ý định; bộ luật trong mã trả
    lời kèm dòng phạm vi, hỏi lại (K1), từ chối vì ngoài phạm vi (K2) hay chưa hỗ trợ (K3), và mã dựng câu
    truy vấn. Câu trả lời có dữ liệu có thể kèm `explanation`: đoạn mô hình viết từ những gì câu trả lời đã
    hiện, chỉ có khi qua bước kiểm X1 tới X5 (ADR 0100).
    Ở chế độ mặc định, mô hình chỉ nhận câu hỏi và mô tả bảng, cột của mục `item`, không nhận dòng dữ liệu.
    Guard từ chối thì mô hình được viết lại một lần theo lý do của guard. Mô hình nói không trả lời được,
    guard vẫn từ chối hay Hasura từ chối thì `outcome` là `refused` kèm `refused_by` (mã 200). Mô hình chưa
    chạy hay đang bận là 503, quá giờ ở lượt đầu là 504. Mỗi câu được ghi nhật ký kèm mô hình, câu truy vấn,
    số lượt và số dòng, không kèm dòng.
    """
    started = time.monotonic()
    typed = question_text(request.question)
    # Câu hỏi tiếp (ADR 0101): bộ luật, mô hình và nhật ký nhận câu đầy đủ; lựa chọn đã bấm (`pin`) là của
    # lượt này.
    request, resolved = conversations.resolve(caller, request, typed, chosen)
    text = resolved or typed
    if settings.data_mode == "intents":
        answer = _intent_question(request, text, caller, chosen, started)
        conversations.remember(caller, request, typed, resolved)
        return answer.model_copy(update={"understood_as": resolved})
    progress = data_question.Progress()
    try:
        answer = data_question.ask(caller, request, text, chosen, progress)
    except Denied as error:
        if error.status >= 500:
            journal.record_data_question(
                caller, request, elapsed_ms(started), None, error.reason, progress.query, progress.attempts
            )
        raise
    except Exception as error:
        log.exception("Lỗi không lường trước khi trả lời câu hỏi dữ liệu")
        journal.record_data_question(
            caller, request, elapsed_ms(started), None, UNEXPECTED, progress.query, progress.attempts
        )
        raise Denied(500, UNEXPECTED) from error
    journal.record_data_question(caller, request, elapsed_ms(started), answer)
    conversations.remember(caller, request, typed, resolved)
    return answer.model_copy(update={"understood_as": resolved})


def _intent_question(
    request: DataQuestion, text: str, caller: CallerDep, chosen: ModelDep, started: float
) -> DataAnswer:
    # ADR 0084: mô hình chỉ dịch câu hỏi thành ý định, bộ luật trong mã quyết định, mã dựng câu. Nhật ký ghi ý
    # định và mã luật cả khi lỗi giữa chừng, như đường GraphQL ghi câu đã viết.
    progress = intent_flow.Progress()
    try:
        answer = intent_flow.ask(caller, request, text, chosen, progress)
    except Denied as error:
        if error.status >= 500:
            journal.record_intent_question(caller, request, elapsed_ms(started), None, progress, error.reason)
        raise
    except Exception as error:
        log.exception("Lỗi không lường trước khi trả lời câu hỏi dữ liệu theo ý định")
        journal.record_intent_question(caller, request, elapsed_ms(started), None, progress, UNEXPECTED)
        raise Denied(500, UNEXPECTED) from error
    journal.record_intent_question(caller, request, elapsed_ms(started), answer, progress)
    return answer


@app.post(
    "/v1/assistant/semantics",
    response_model=Askable,
    responses={code: {"model": ErrorBody} for code in (400, 401, 403, 502, 503)},
)
def semantics(request: SemanticsQuery, caller: CallerDep) -> Askable:
    """Điều người hỏi được hỏi về dữ liệu, theo lớp ngữ nghĩa của các gói đang bật ở tenant (ADR 0084).

    Chỉ có thực thể mà ít nhất một vai trò trong token được khai hỏi, kèm tập dòng nó nhận; không có nguồn,
    cột hay tên vai trò. Chưa trả lời câu hỏi nào và không cần mô hình.
    """
    return semantic_view.askable(caller, semantic_layer.load(caller), request.app)
