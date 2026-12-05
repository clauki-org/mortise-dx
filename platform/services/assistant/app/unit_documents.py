# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Văn bản của trợ lý do quản trị đơn vị tự quản lý (ADR 0118), trang "Văn bản của trợ lý": xem mọi văn bản đã
# nạp cho đơn vị kèm trạng thái véc-tơ, tải lên tệp Word, xóa văn bản đơn vị đã tải lên, tính véc-tơ còn
# thiếu. Chỉ `tenant_admin`; đơn vị luôn lấy từ token, thân yêu cầu không có trường đơn vị. Tải lên theo thứ
# tự: kiểm và tách đoạn trước (không ghi gì), lưu bản gốc qua /v1/files bằng token người tải (quét mã độc, gán
# đơn vị như mọi tệp), rồi ghi văn bản và đoạn trong một giao dịch có nhật ký thay đổi, cuối cùng tính véc-tơ
# ở nền. Mọi đường chỉ nhận POST như các đường khác dưới /v1/assistant.

import hashlib
import logging
import uuid
from typing import Annotated

import httpx
from fastapi import APIRouter, BackgroundTasks, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from . import docx_text, unit_index, unit_split, unit_store
from .config import settings
from .deps import CallerDep
from .errors import Denied
from .retrieval import Caller
from .schemas import ErrorBody
from .unit_schemas import DeleteRequest, ExternalModel, Reindex, UnitDocument, UnitDocuments

router = APIRouter()
log = logging.getLogger("assistant.unit_documents")
_files = httpx.Client(timeout=60)

ADMIN_ONLY = "Chỉ quản trị đơn vị quản lý được văn bản của trợ lý."
MAX_TITLE = 200


def _errors(*codes: int) -> dict:
    return {code: {"model": ErrorBody} for code in (400, 401, 403, *codes)}


def _admin(caller: Caller) -> Caller:
    if "tenant_admin" not in caller.roles:
        raise Denied(403, ADMIN_ONLY)
    return caller


def _source(app: str) -> str:
    return {unit_store.UNIT: "unit", "core": "sample"}.get(app, "package")


def _document(row: dict) -> UnitDocument:
    ready = row["passages"] > 0 and row["embedded"] >= row["passages"]
    return UnitDocument(**row, source=_source(row["app"]), status="ready" if ready else "missing_vectors")


@router.post("/v1/assistant/documents/list", response_model=UnitDocuments, responses=_errors(503))
def list_documents(caller: CallerDep) -> UnitDocuments:
    """Mọi văn bản đã nạp cho đơn vị trong token: của gói, văn bản mẫu và văn bản đơn vị tải lên."""
    _admin(caller)
    documents = [_document(row) for row in unit_store.documents(caller.tenant)]
    external = None
    if settings.llm_provider != "ollama":
        external = ExternalModel(host=settings.llm_host, model=settings.model)
    return UnitDocuments(
        documents=documents,
        missing_vectors=sum(d.passages - min(d.embedded, d.passages) for d in documents),
        indexing=unit_index.running(caller.tenant),
        index_error=unit_index.last_error(caller.tenant),
        external_model=external,
        max_bytes=settings.document_max_bytes,
    )


@router.post(
    "/v1/assistant/documents",
    status_code=201,
    response_model=UnitDocument,
    responses=_errors(413, 422, 502, 503),
    openapi_extra={
        "requestBody": {
            "required": True,
            "description": "Nội dung tệp .docx, gửi nguyên văn (không multipart)",
            "content": {docx_text.MEDIA_TYPE: {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def upload(
    request: Request,
    caller: CallerDep,
    background: BackgroundTasks,
    title: Annotated[str, Query(description="Tên văn bản hiện trong danh sách và trong câu trích")],
    name: Annotated[str, Query(description="Tên tệp gốc, ví dụ quy-che.docx")],
) -> UnitDocument:
    """Nhận một tệp Word của đơn vị, tách đoạn, lưu bản gốc và văn bản; véc-tơ tính ở nền sau khi trả lời.

    Kiểm loại tệp theo nội dung; tệp có macro, ActiveX, đối tượng nhúng, mật khẩu hay không đọc được chữ
    nào bị từ chối (422)."""
    _admin(caller)
    clean_title = " ".join(title.split())
    if not clean_title or len(clean_title) > MAX_TITLE:
        raise Denied(400, f"Tên văn bản phải có từ 1 tới {MAX_TITLE} ký tự.")
    content = await _body(request)
    passages = await run_in_threadpool(_passages, content)
    file_id = await run_in_threadpool(_store_original, caller, name, content)
    document = {
        "document_id": f"unit-{uuid.uuid4().hex[:12]}",
        "title": clean_title,
        "source_url": f"/v1/files/{file_id}/content",
        "sha256": hashlib.sha256(content).hexdigest(),
        "file_id": file_id,
    }
    try:
        await run_in_threadpool(unit_store.save, caller.tenant, caller.sub, document, passages)
    except Denied:
        # files-api không có đường xóa: bản gốc vừa lưu ở lại mà không văn bản nào trỏ tới (ADR 0118).
        log.error("Không ghi được văn bản; bản gốc %s ở lại trong kho tệp của %s", file_id, caller.tenant)
        raise
    if unit_index.claim(caller.tenant):
        background.add_task(unit_index.run, caller.tenant)
    rows = await run_in_threadpool(unit_store.documents, caller.tenant)
    return _document(next(row for row in rows if row["document_id"] == document["document_id"]))


async def _body(request: Request) -> bytes:
    limit = settings.document_max_bytes
    too_big = Denied(413, f"Tệp lớn quá giới hạn {limit // (1024 * 1024)} MB.")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > limit:
        raise too_big
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > limit:
            raise too_big
    if not content:
        raise Denied(400, "Tệp rỗng.")
    return bytes(content)


def _passages(content: bytes) -> list[dict]:
    try:
        blocks = docx_text.read(content)
    except docx_text.Rejected as rejected:
        raise Denied(422, str(rejected)) from rejected
    found = unit_split.passages(blocks)
    if not found:
        raise Denied(422, "Không đọc được chữ nào trong tệp; tệp chỉ có ảnh thì chưa dùng làm căn cứ được.")
    return found


def _store_original(caller: Caller, name: str, content: bytes) -> str:
    """Lưu bản gốc qua API tệp bằng token người tải: files-api quét mã độc và gán đơn vị theo token."""
    try:
        response = _files.post(
            settings.files_url,
            params={"name": name},
            content=content,
            headers={"Authorization": f"Bearer {caller.token}", "Content-Type": docx_text.MEDIA_TYPE},
        )
        payload = response.json()
    except (httpx.HTTPError, ValueError) as error:
        log.error("Không lưu được bản gốc qua API tệp: %s", error)
        raise Denied(
            503, "Không lưu được bản gốc; báo người vận hành kiểm tra files-api (`make ps`)."
        ) from error
    if response.status_code in (400, 413, 422) and isinstance(payload, dict) and payload.get("error"):
        # Lý do của files-api (mã độc, giới hạn cỡ, tên tệp) viết cho người tải lên.
        raise Denied(422 if response.status_code == 400 else response.status_code, payload["error"])
    if response.status_code != 201 or not isinstance(payload, dict) or "id" not in payload:
        log.error("API tệp trả %s: %s", response.status_code, str(payload)[:500])
        raise Denied(502, "API tệp từ chối lưu bản gốc; báo người vận hành xem log của assistant.")
    return payload["id"]


@router.post("/v1/assistant/documents/delete", status_code=204, responses=_errors(404, 503))
def delete_document(request: DeleteRequest, caller: CallerDep) -> Response:
    """Xóa một văn bản đơn vị đã tải lên, kèm đoạn và véc-tơ. Văn bản của gói không xóa được ở đây (404)."""
    _admin(caller)
    if not unit_store.delete(caller.tenant, caller.sub, request.document_id):
        raise Denied(404, "Không có văn bản này trong các văn bản đơn vị đã tải lên.")
    return Response(status_code=204)


@router.post(
    "/v1/assistant/documents/reindex", status_code=202, response_model=Reindex, responses=_errors(503)
)
def reindex(caller: CallerDep, background: BackgroundTasks) -> Reindex:
    """Tính ở nền véc-tơ cho các đoạn của đơn vị còn thiếu; đoạn đã có véc-tơ còn dùng được thì giữ nguyên."""
    _admin(caller)
    pending = sum(
        row["passages"] - min(row["embedded"], row["passages"]) for row in unit_store.documents(caller.tenant)
    )
    if pending and unit_index.claim(caller.tenant):
        background.add_task(unit_index.run, caller.tenant)
    return Reindex(pending=pending)
