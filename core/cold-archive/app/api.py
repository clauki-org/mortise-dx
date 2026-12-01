# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# lake-api: đường đọc kho dữ liệu qua APISIX tại /v1/lake (ADR 0095). Cùng image với cold-archive nhưng là
# dịch vụ riêng, chạy bằng vai trò CSDL lake_api chỉ đọc danh mục tệp. Chỉ có các đường đọc cố định, không
# nhận câu SQL:
#   catalog                 bảng tổng hợp người gọi đọc được, đơn vị con nếu có rollup_reader
#   aggregates/{tên}        dòng của bảng tổng hợp, của đơn vị mình hay các đơn vị con, trong một khoảng ngày
#   archive/sources, rows   dòng gốc đã lưu trữ của đơn vị mình, từng trang, kèm kết quả tính lại băm;
#                           chỉ tenant_admin
#   archive/files/{id}/check  đọc lại một tệp đã lưu trữ, so SHA-256 và băm từng dòng như make cold-verify

from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import Depends, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from . import api_db, stores
from .api_auth import caller_from_token
from .api_config import settings
from .api_files import Lake
from .api_policy import (
    AGGREGATES,
    MAX_PAGE_SIZE,
    Caller,
    Denied,
    aggregate_of,
    check_admin,
    period,
    readable,
    source_of,
    units,
)
from .api_schemas import AggregateRows, ArchiveRows, ArchiveSource, Catalog, ErrorBody, FileCheck

# openapi_url=None: không phục vụ tài liệu qua cổng; hợp đồng nằm trong contracts/.
app = FastAPI(title="Mortise DX lake API", version="0.1.0", docs_url=None, redoc_url=None, openapi_url=None)

_lake: Lake | None = None


def get_lake() -> Lake:
    # Nối DuckDB với S3 ở lần gọi đầu, không lúc import: make contracts nhập module này mà không có SeaweedFS.
    global _lake
    if _lake is None:
        duck = stores.s3_duck(settings.s3_endpoint, settings.s3_access_key, settings.s3_secret_key)
        _lake = Lake(duck, f"s3://{settings.bucket}")
    return _lake


CallerDep = Annotated[Caller, Depends(caller_from_token)]
LakeDep = Annotated[Lake, Depends(get_lake)]


def _errors(*codes: int) -> dict:
    return {code: {"model": ErrorBody} for code in (401, 422, *codes)}


@app.exception_handler(Denied)
def denied(_: Request, error: Denied) -> JSONResponse:
    return JSONResponse({"error": error.reason}, status_code=error.status)


@app.exception_handler(RequestValidationError)
def invalid_request(_: Request, error: RequestValidationError) -> JSONResponse:
    fields = sorted({str(e["loc"][-1]) for e in error.errors()})
    return JSONResponse({"error": f"Tham số sai hoặc thiếu: {', '.join(fields)}."}, status_code=422)


@app.exception_handler(HTTPException)
def http_error(_: Request, error: HTTPException) -> JSONResponse:
    reasons = {404: "Không có đường này.", 405: "Đường này chỉ cho đọc (GET)."}
    return JSONResponse(
        {"error": reasons.get(error.status_code, error.detail)}, status_code=error.status_code
    )


# Healthcheck của Docker, không đi qua cổng nên không thuộc hợp đồng.
@app.get("/healthz", include_in_schema=False)
def healthz() -> dict:
    return {"status": "ok"}


@app.get("/v1/lake/catalog", response_model=Catalog, responses=_errors(403, 503))
def catalog(caller: CallerDep) -> dict:
    return {
        "tenant": caller.tenant,
        "children": api_db.children(caller.tenant) if caller.rollup else [],
        "aggregates": [
            {**vars(a), "columns": [{"name": n, "label": label} for n, label in a.columns]}
            for a in AGGREGATES.values()
            if readable(caller, a) or (caller.rollup and readable(caller, a, "children"))
        ],
        "archive": caller.admin,
    }


@app.get("/v1/lake/aggregates/{name}", response_model=AggregateRows, responses=_errors(400, 403, 404, 503))
def aggregate(
    name: str,
    caller: CallerDep,
    lake: LakeDep,
    scope: Annotated[
        str, Query(description="own: đơn vị mình; children: các đơn vị con (rollup_reader)")
    ] = "own",
    start: Annotated[
        date | None, Query(alias="from", description="Ngày đầu, mặc định 365 ngày trước to")
    ] = None,
    end: Annotated[date | None, Query(alias="to", description="Ngày cuối, mặc định hôm nay")] = None,
) -> dict:
    """Dòng của một bảng tổng hợp; tenant lấy từ token, không nhận tenant từ yêu cầu."""
    found = aggregate_of(name)
    if not readable(caller, found, scope):
        raise Denied(403, "Bảng này chỉ quản trị đơn vị và đơn vị cấp trên đọc được.")
    tenants = units(caller, scope, api_db.children(caller.tenant) if scope == "children" else [])
    files = api_db.latest_files(name, tenants) if tenants else []
    first, last = period(start, end, datetime.now(UTC).date(), found.period)
    rows, truncated = lake.aggregate_rows(
        found.period, [f["object_key"] for f in files], tenants, first, last
    )
    return {"name": name, "rows": rows, "truncated": truncated, "files": files}


@app.get("/v1/lake/archive/sources", response_model=list[ArchiveSource], responses=_errors(403, 503))
def archive_sources(caller: CallerDep) -> list[dict]:
    check_admin(caller)
    readings = len(api_db.export_files("readings", caller.tenant, "", ""))
    closed = [
        {"source": f"closed:{s['app']}/{s['relation']}", "files": s["files"], "hidden": s["hidden"]}
        for s in api_db.closed_sources()
    ]
    return [{"source": "readings", "files": readings, "hidden": False}, *closed]


@app.get("/v1/lake/archive/rows", response_model=ArchiveRows, responses=_errors(400, 403, 503))
def archive_rows(
    caller: CallerDep,
    lake: LakeDep,
    source: Annotated[str, Query(description="readings hay closed:<gói>/<bảng>")],
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
) -> dict:
    """Dòng gốc đã lưu trữ của đơn vị mình, mới nhất trước, mỗi dòng kèm kết quả tính lại băm."""
    check_admin(caller)
    kind, app_name, relation = source_of(source)
    files = api_db.export_files(kind, caller.tenant, app_name, relation)
    rows, more = lake.archive_rows(kind, [f["object_key"] for f in files], caller.tenant, page, size)
    hidden = kind == "closed" and any(
        s["hidden"] for s in api_db.closed_sources() if (s["app"], s["relation"]) == (app_name, relation)
    )
    if hidden:
        # Bảng có dòng riêng của từng người (ADR 0089): quản trị đơn vị thấy có dòng, băm và kết quả kiểm,
        # không thấy nội dung.
        rows = [{**row, "row": None} for row in rows]
    if kind == "closed":
        # Tệp dữ liệu đã đóng là tệp chung của mọi đơn vị: chỉ liệt kê tệp có dòng của đơn vị, để "Kiểm tệp"
        # không gặp tệp mà đơn vị không được kiểm (404).
        files = [f for f in files if lake.has_rows(f["object_key"], caller.tenant)]
    return {"source": source, "page": page, "more": more, "rows": rows, "files": files}


@app.get("/v1/lake/archive/files/{file_id}/check", response_model=FileCheck, responses=_errors(403, 404, 503))
def check_file(file_id: int, caller: CallerDep, lake: LakeDep) -> dict:
    """Đọc lại một tệp đã lưu trữ có dòng của đơn vị mình; tệp không có dòng của đơn vị thì 404."""
    check_admin(caller)
    export = api_db.export_file(file_id)
    own = export is not None and (
        export["tenant"] == caller.tenant
        if export["kind"] == "readings"
        else lake.has_rows(export["object_key"], caller.tenant)
    )
    if not own:
        raise Denied(404, "Không có tệp này trong kho lạnh của đơn vị.")
    problem = lake.verify(export)
    return {
        "id": file_id,
        "object_key": export["object_key"],
        "sha256": bytes(export["file_sha256"]).hex(),
        "ok": problem is None,
        "problem": problem,
        "checked_at": datetime.now(UTC),
    }
