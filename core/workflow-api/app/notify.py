# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Dựng thông báo trong ứng dụng (ADR 0073) cho từng sự việc mà sweep.py thấy ở Flowable: việc mới, việc sắp
# quá hạn, hồ sơ kết thúc. Người nhận là người bảng việc sẽ hiện task cho (policy.py, delegation.py): người
# được giao, hay người giữ vai trò của nhóm ứng viên trong tenant của task, hay trong tenant cha với bước được
# phân cấp (ADR 0029); người lập hồ sơ ở bước bật người lập không tự duyệt không nhận việc mình không được
# làm. Người lập nhận tên bước và kết quả, không nhận ý kiến, quyết định hay người xử lý (ADR 0032). Mỗi
# dòng mang event_key duy nhất, nên ghi lại là không làm gì.

import logging

from . import db, flowable, history, keycloak, mailer, webpush
from .notice import due_title, ended_title, step_title, task_title
from .policy import FOUR_EYES, RESERVED_PREFIX

log = logging.getLogger("workflow-api.notify")

Recipient = tuple[str, str]


def _variables(raw: dict) -> dict[str, object]:
    return {v["name"]: v.get("value") for v in raw.get("variables", [])}


def task_recipients(task: dict) -> set[Recipient]:
    """(tenant, sub) của người được thấy task trên bảng việc lúc này."""
    tenant = task.get("tenantId") or ""
    variables = _variables(task)
    if task.get("assignee"):
        return {(tenant, task["assignee"])}
    found: set[Recipient] = set()
    for group in flowable.candidate_groups(task["id"]):
        target, role = _group_target(group, tenant, task, variables)
        if target is None:
            continue
        subs = keycloak.holders(target, role)
        if subs is None:
            log.warning(
                "Chưa cấu hình WORKFLOW_CLIENT_SECRET: không báo việc %s cho vai trò %s", task["id"], role
            )
            continue
        found |= {(target, sub) for sub in subs}
    # Quy tắc người lập không tự duyệt: người lập không được làm bước này (policy.check_can_complete), nên
    # không báo là việc của họ.
    if task.get("category") == FOUR_EYES:
        found = {(t, sub) for t, sub in found if sub != variables.get("initiator")}
    return found


def _group_target(group: str, tenant: str, task: dict, variables: dict) -> tuple[str | None, str]:
    """Tenant và vai trò của một nhóm ứng viên; tenant None nếu nhóm không cho ai trong bản cài thấy task."""
    if "/" not in group:
        return tenant, group
    parent, role = group.split("/", 1)
    # Như delegation.py: chỉ bước đọc bảng phân cấp, và chỉ khi tenant của hồ sơ còn là con của tenant đó lúc
    # này.
    reads_table = f"{RESERVED_PREFIX}{task.get('taskDefinitionKey')}" in variables
    if not reads_table or tenant not in db.children(parent):
        return None, role
    return parent, role


def _person(tenant: str, sub: object) -> bool:
    """`sub` là người trong `tenant`: tài khoản dịch vụ (iot-bridge) không thuộc group nào nên không nhận
    thông báo. Chưa cấu hình Keycloak thì không kiểm được; dòng gửi cho tài khoản dịch vụ không ai đọc, nên
    vẫn ghi."""
    if not isinstance(sub, str) or not sub:
        return False
    found = keycloak.members(tenant)
    return found is None or sub in found


def _row(tenant: str, sub: str, kind: str, raw: dict, process: str, title: str, key: str) -> dict:
    return {
        "tenant": tenant,
        "recipient": sub,
        "kind": kind,
        "process": process,
        "case": raw["processInstanceId"] if "processInstanceId" in raw else raw["id"],
        "task": raw["id"] if kind in ("task", "due", "step") else None,
        "title": title,
        "key": key,
    }


def new_task(task: dict) -> list[dict]:
    """Dòng cho người làm task vừa tạo, và cho người lập nếu hồ sơ vừa sang bước này từ một bước trước."""
    definition = flowable.definition_of(task["processDefinitionId"])
    process = flowable.process_key(task["processDefinitionId"])
    step, name = task["taskDefinitionKey"], task.get("name") or task["taskDefinitionKey"]
    recipients = task_recipients(task)
    title = task_title(definition.texts, step, name)
    rows = [
        _row(t, sub, "task", task, process, title, f"task:{task['id']}:{sub}")
        for t, sub in sorted(recipients)
    ]
    initiator = _variables(task).get("initiator")
    tenant = task.get("tenantId") or ""
    already = {sub for _, sub in recipients}
    if initiator not in already and _moved(task) and _person(tenant, initiator):
        text = step_title(definition.texts, step, name)
        rows.append(_row(tenant, initiator, "step", task, process, text, f"step:{task['id']}:{initiator}"))
    return rows


def assigned(task: dict, sub: str) -> list[dict]:
    """Dòng cho người vừa được giao task (ADR 0111). Cùng event_key với việc mới: người đã được báo việc này
    lúc nó tạo thì không nhận lần nữa."""
    definition = flowable.definition_of(task["processDefinitionId"])
    process = flowable.process_key(task["processDefinitionId"])
    step, name = task["taskDefinitionKey"], task.get("name") or task["taskDefinitionKey"]
    title = task_title(definition.texts, step, name)
    tenant = task.get("tenantId") or ""
    return [_row(tenant, sub, "task", task, process, title, f"task:{task['id']}:{sub}")]


def _moved(task: dict) -> bool:
    """Hồ sơ đã qua một bước trước task này. Task đầu tiên ngay sau khi lập thì người lập vừa tự gửi, không
    cần báo."""
    instance = task["processInstanceId"]
    earlier = [t for t in history.task_history(instance) if t.get("id") != task["id"]]
    return bool(earlier) or bool(history.wait_history(instance))


def due_task(task: dict) -> list[dict]:
    """Dòng báo task sắp quá hạn cho người đang được thấy nó; hạn đổi thì là sự việc mới."""
    definition = flowable.definition_of(task["processDefinitionId"])
    process = flowable.process_key(task["processDefinitionId"])
    step, name = task["taskDefinitionKey"], task.get("name") or task["taskDefinitionKey"]
    title = due_title(definition.texts, step, name)
    return [
        _row(t, sub, "due", task, process, title, f"due:{task['id']}:{task['dueDate']}:{sub}")
        for t, sub in sorted(task_recipients(task))
    ]


def ended_case(raw: dict) -> list[dict]:
    """Dòng cho người lập khi hồ sơ tới một sự kiện kết thúc. Hồ sơ bị xóa giữa chừng (dọn dữ liệu kiểm thử,
    hủy) không có kết quả để báo."""
    end = raw.get("endActivityId")
    if raw.get("endTime") is None or end is None or raw.get("deleteReason") is not None:
        return []
    tenant = raw.get("tenantId") or ""
    initiator = _variables(raw).get("initiator")
    if not _person(tenant, initiator):
        return []
    definition = flowable.definition_of(raw["processDefinitionId"])
    _, name = definition.nodes.get(end, ("end", end))
    title = ended_title(definition.texts, end, name)
    process = flowable.process_key(raw["processDefinitionId"])
    return [_row(tenant, initiator, "ended", raw, process, title, f"ended:{raw['id']}:{initiator}")]


def save(rows: list[dict]) -> None:
    if rows:
        db.insert_notifications(rows, email=mailer.configured(), push=webpush.configured())
