# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Route giao một việc cho một người cụ thể trong đơn vị (ADR 0111): đọc danh sách người nhận được việc,
# giao hay trả việc về nhóm. Quy tắc ở assignment.py, danh bạ ở user_store.py (core.users), lệnh giao ở
# flowable.py. Người được giao thấy việc ở "Việc của tôi" (truy vấn theo assignee của main.py) và nhận
# thông báo ngay, vì lần quét thông báo chỉ báo task mới tạo (ADR 0073). main.py gắn router này vào ứng dụng.

import logging
from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from . import flowable, notify, user_store
from .assignment import check_can_assign, check_target, eligible
from .auth import caller_from_token
from .policy import Caller, Denied, TaskView, check_person
from .schemas import AssigneeBody, TaskPeople, error_responses

log = logging.getLogger("workflow-api.assign")

router = APIRouter()

CallerDep = Annotated[Caller, Depends(caller_from_token)]


def _task(task_id: str, caller: Caller) -> tuple[dict, TaskView]:
    check_person(caller)
    raw = flowable.task(task_id)
    if raw is None:
        raise Denied(404, "Không tìm thấy task.")
    task = flowable.task_view(raw)
    check_can_assign(caller, task)
    return raw, task


@router.get(
    "/v1/workflow/tasks/{task_id}/people",
    response_model=TaskPeople,
    responses=error_responses(403, 404, 502, 503),
)
def task_people(task_id: str, caller: CallerDep) -> dict:
    """Người nhận được việc; 403 với người không được giao việc này, nên giao diện chỉ hiện ô chọn khi 200."""
    _, task = _task(task_id, caller)
    people = eligible(user_store.members(task.tenant), task)
    return {"assignee": task.assignee, "people": [{"sub": p.sub, "name": p.name} for p in people]}


@router.put(
    "/v1/workflow/tasks/{task_id}/assignee",
    status_code=204,
    response_class=Response,
    responses=error_responses(403, 404, 409, 502, 503),
)
def assign_task(task_id: str, caller: CallerDep, body: AssigneeBody) -> Response:
    raw, task = _task(task_id, caller)
    check_target(body.assignee, task, user_store.members(task.tenant) if body.assignee else [])
    flowable.assign(task_id, body.assignee, task.assignee)
    if body.assignee is not None and body.assignee != caller.sub:
        _notify(raw, body.assignee)
    return Response(status_code=204)


def _notify(raw: dict, sub: str) -> None:
    """Báo người vừa được giao. Lỗi chỉ ghi log: việc đã giao xong và hiện ở bảng việc của họ."""
    try:
        notify.save(notify.assigned(raw, sub))
    except Denied as error:
        log.error("Không ghi được thông báo giao việc %s: %s", raw.get("id"), error.reason)
