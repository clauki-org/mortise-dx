# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Tiến độ hồ sơ của nhiều dòng cùng lúc, cho cột trạng thái trên danh sách của thành phần danh mục
# (ADR 0110): với mỗi giá trị của một biến (thường là khóa của dòng mà nút trên chi tiết đã chép vào hồ sơ),
# hồ sơ mới nhất của quy trình đang ở bước nào, hay đã kết thúc ở sự kiện nào. Mọi người trong tenant xem
# được, như trạng thái của một quy trình theo mã (GET /v1/workflow/instances/{id}); chỉ trả mã bước và mã sự
# kiện kết thúc của BPMN, không trả biến, mã hồ sơ hay người xử lý. main.py gắn router này vào ứng dụng.
#
# Flowable bỏ qua im lặng khóa lọc nó không biết (history.py), nên dòng trả về được kiểm lại theo tenant,
# quy trình và biến; dòng sai thì trả 502 thay vì hiện hồ sơ của dòng khác như của dòng này.

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, StringConstraints

from . import flowable
from .auth import caller_from_token
from .case_routes import ProcessKey, VariableName, _variable_filter
from .policy import Caller, Denied, check_person
from .schemas import error_responses

router = APIRouter()

CallerDep = Annotated[Caller, Depends(caller_from_token)]
Value = Annotated[str, StringConstraints(min_length=1, max_length=200)]
# Một trang của danh sách danh mục có tối đa 100 dòng (contracts/catalog.schema.json, list.page_size).
MAX_VALUES = 100


class RecordStatus(BaseModel):
    value: str = Field(description="Giá trị của biến, như đã gửi")
    state: Literal["open", "ended", "stopped"] = Field(
        description="open: hồ sơ còn mở; ended: đã tới một sự kiện kết thúc; stopped: bị dừng giữa chừng"
    )
    steps: list[str] = Field(
        description="Mã các bước người làm đang chờ (id của userTask); rỗng khi không còn mở"
    )
    outcome: str | None = Field(description="Mã sự kiện kết thúc (id của endEvent) khi state là ended")


class RecordStatusList(BaseModel):
    items: list[RecordStatus] = Field(
        description="Một mục cho mỗi giá trị có hồ sơ; giá trị chưa có hồ sơ thì không có mục"
    )


@router.get(
    "/v1/workflow/processes/{key}/record-status",
    response_model=RecordStatusList,
    responses=error_responses(400, 403, 404, 502, 503),
)
def record_status(
    key: ProcessKey,
    caller: CallerDep,
    variable: Annotated[VariableName, Query(description="Biến của quy trình chứa khóa của dòng")],
    value: Annotated[
        list[Value], Query(max_length=MAX_VALUES, description="Các giá trị cần xem, tối đa 100")
    ],
) -> dict:
    """Tiến độ của hồ sơ mới nhất có biến `variable` bằng từng giá trị, trong tenant của người gọi."""
    check_person(caller)
    flowable.definition(key, caller.tenant)
    # Lọc theo trường của bước (quyết định, ý kiến) thì có hồ sơ hay không cho đoán được giá trị người xem
    # không được biết; cùng luật với lọc hồ sơ theo biến của người lập.
    _variable_filter(caller, [key], variable, value[0] if value else None)
    items = []
    for wanted in dict.fromkeys(value):
        raw = _latest(key, caller.tenant, variable, wanted)
        if raw is not None:
            items.append(_status(raw, wanted, caller.tenant))
    return {"items": items}


def _latest(key: str, tenant: str, variable: str, value: str) -> dict | None:
    query = {
        "processDefinitionKey": key,
        "tenantId": tenant,
        "variables": [{"name": variable, "value": value, "operation": "equals", "type": "string"}],
        "includeProcessVariables": True,
        "sort": "startTime",
        "order": "desc",
        "start": 0,
        "size": 1,
    }
    response = flowable._call("POST", "/query/historic-process-instances", json=query)
    flowable._ensure_ok(response, "đọc tiến độ hồ sơ")
    rows = response.json()["data"]
    if not rows:
        return None
    raw = rows[0]
    variables = {v["name"]: v.get("value") for v in raw.get("variables", [])}
    if (
        raw.get("tenantId") != tenant
        or flowable.process_key(raw["processDefinitionId"]) != key
        or str(variables.get(variable)) != value
    ):
        raise Denied(
            502,
            f"Flowable trả hồ sơ ngoài điều kiện khi đọc tiến độ của '{key}'; "
            "báo người vận hành kiểm phiên bản Flowable.",
        )
    return raw


def _status(raw: dict, value: str, tenant: str) -> dict:
    if raw.get("endTime") is not None:
        stopped = raw.get("deleteReason") is not None or raw.get("endActivityId") is None
        state = "stopped" if stopped else "ended"
        return {
            "value": value,
            "state": state,
            "steps": [],
            "outcome": None if stopped else raw["endActivityId"],
        }
    query = {"processInstanceId": raw["id"], "tenantId": tenant, "sort": "id"}
    tasks = flowable.read_all("/query/tasks", query, "đọc bước đang chờ", raw["id"])
    steps = sorted(
        {
            t["taskDefinitionKey"]
            for t in tasks
            if t.get("processInstanceId") == raw["id"] and t.get("tenantId") == tenant
        }
    )
    return {"value": value, "state": "open", "steps": steps, "outcome": None}
