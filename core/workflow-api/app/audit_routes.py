# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm trên giao diện (ADR 0089): chuỗi băm của nhật ký thay đổi cho quản trị đơn vị, và niêm phong của một
# hồ sơ cho người lập. Cùng cách với `make audit-verify` và `make seal-verify`: chuỗi băm qua
# core.audit_verify (bọc bởi core.audit_verify_tenant, vì workflow_api không đọc được nhật ký), niêm phong qua
# seal_verify.problem và core.case_seals_unlogged (bọc bởi core.case_seal_unlogged). main.py gắn router này.

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from . import db, history, seal_verify
from .auth import caller_from_token
from .case_routes import NOT_FOUND
from .policy import Caller, Denied, check_person
from .schemas import AuditCheck, SealCheck, error_responses

router = APIRouter()
CallerDep = Annotated[Caller, Depends(caller_from_token)]
ADMIN_ROLE = "tenant_admin"
NOT_ADMIN = "Chỉ quản trị đơn vị (tenant_admin) kiểm được chuỗi băm của nhật ký."
# Chỗ hỏng nằm ở dòng của đơn vị khác: báo là có, không nói dòng nào, như quyền đọc nhật ký chỉ trong đơn vị.
ELSEWHERE = (
    "Chuỗi băm chung của bản cài hỏng ở một dòng của đơn vị khác; báo người vận hành chạy make audit-verify."
)

VERIFY = "SELECT row_count, problem_id, problem, problem_own FROM core.audit_verify_tenant(:tenant)"
UNLOGGED = "SELECT core.case_seal_unlogged(:case)"


def _now() -> str:
    return datetime.now(UTC).isoformat()


def audit_result(row: tuple) -> dict:
    """Kết quả trả người gọi từ dòng của core.audit_verify_tenant; mã dòng hỏng chỉ khi dòng đó của đơn vị."""
    count, problem_id, problem, own = row
    if problem is None:
        return {"intact": True, "rows": count, "first": None}
    if own:
        return {"intact": False, "rows": count, "first": {"id": problem_id, "problem": problem, "own": True}}
    return {"intact": False, "rows": count, "first": {"id": None, "problem": ELSEWHERE, "own": False}}


@router.get("/v1/workflow/audit/verify", response_model=AuditCheck, responses=error_responses(403, 503))
def verify_audit(caller: CallerDep) -> dict:
    """Kiểm chuỗi băm của nhật ký như `make audit-verify`, báo số dòng của đơn vị người gọi và dòng hỏng đầu
    tiên. Chỉ quản trị đơn vị."""
    check_person(caller)
    if ADMIN_ROLE not in caller.roles:
        raise Denied(403, NOT_ADMIN)
    rows = db._read(lambda c: c.run(VERIFY, tenant=caller.tenant), "chuỗi băm của nhật ký")
    return audit_result(tuple(rows[0])) | {"checked_at": _now()}


@router.get(
    "/v1/workflow/cases/{instance_id}/seal-check",
    response_model=SealCheck,
    responses=error_responses(403, 404, 409, 502, 503),
)
def check_seal(instance_id: str, caller: CallerDep) -> dict:
    """Kiểm lại niêm phong của một hồ sơ do người gọi lập, như `make seal-verify` cho riêng hồ sơ đó. Không
    niêm phong bù: chỉ kiểm dòng đã có."""
    check_person(caller)
    if history.case(instance_id, caller.tenant, caller.sub) is None:
        raise Denied(404, NOT_FOUND)
    found = db.seal(instance_id)
    if found is None:
        raise Denied(409, "Hồ sơ chưa được niêm phong; mở lại hồ sơ sau khi nó kết thúc.")
    problems = [
        reason
        for reason in (
            seal_verify.problem(instance_id, found["version"], found["hash"]),
            db._read(lambda c: c.run(UNLOGGED, case=instance_id), "nhật ký niêm phong")[0][0],
        )
        if reason is not None
    ]
    return {"intact": not problems, "hash": found["hash"], "problems": problems, "checked_at": _now()}
