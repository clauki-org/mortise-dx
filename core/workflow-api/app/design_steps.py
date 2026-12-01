# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Luật nối bản thiết kế với phần đã có (ADR 0102): bước đã có giữ trường và nút quyết định của nó, vì khai
# báo bước của gói (biểu mẫu, nút) viết theo đúng các trường đó; bước mới nhận một khai báo bước sinh sẵn.
# Hàm thuần, không gọi mạng; design_routes.py đọc Flowable và CSDL rồi hỏi các hàm ở đây.

from collections.abc import Collection

from .design_model import STEP_ROLES, ProcessDesign, TaskStep, tasks_of
from .login_policy import ORG_ADMIN_ROLE, Unit
from .policy import Caller, Denied

COMMENT = "comment"
NOT_DESIGNER = "Chỉ quản trị org (quản trị của đơn vị gốc, không có đơn vị cấp trên) thiết kế được quy trình."


def check_designer(caller: Caller, org: Collection[Unit] | None) -> None:
    """Gọi hai lần: trước khi đọc CSDL (org None) chỉ kiểm vai trò, để người không phải tenant_admin không
    gây lời
    gọi nào ra ngoài; sau khi đọc các đơn vị của org thì kiểm tenant của người gọi là gốc (không có cha)."""
    if caller.service or ORG_ADMIN_ROLE not in caller.roles:
        raise Denied(403, NOT_DESIGNER)
    if org is not None and not any(unit.id == caller.tenant and unit.parent is None for unit in org):
        raise Denied(403, NOT_DESIGNER)


def roles_for(current: ProcessDesign) -> frozenset[str]:
    """Vai trò chọn được: vai trò của lõi, thêm vai trò quy trình đang dùng (vai trò riêng của gói)."""
    return STEP_ROLES | {task.role for task in tasks_of(current) if task.role and not task.authority}


def check_kept(current: ProcessDesign, design: ProcessDesign) -> None:
    """Bước đã có giữ trường và nút quyết định; muốn khác thì thêm bước mới."""
    before = {task.id: task for task in tasks_of(current)}
    changed = [
        task.name
        for task in tasks_of(design)
        if task.id in before
        and (task.fields != before[task.id].fields or task.decision != before[task.id].decision)
    ]
    if changed:
        raise Denied(
            400,
            "Bước đã có giữ nguyên trường và nút quyết định, vì biểu mẫu của bước viết theo chúng: "
            + ", ".join(changed)
            + ". Muốn khác thì xóa bước và thêm bước mới.",
        )


def template_of(current: ProcessDesign, declared: dict[str, dict]) -> dict:
    """Khai báo của bước đầu tiên đã có khai báo: bước mới mượn tên hồ sơ và thông tin hồ sơ của nó, để người
    làm
    bước mới thấy cùng thông tin như người làm bước cũ."""
    for task in tasks_of(current):
        if task.id in declared:
            return declared[task.id]
    return {}


def declaration(task: TaskStep, template: dict) -> dict:
    """Khai báo bước (contracts/workflow.schema.json) cho một bước mới."""
    config: dict = {key: template[key] for key in ("title", "details") if key in template}
    decided = task.decision.variable if task.decision else None
    fields = [name for name in task.fields if name != decided]
    if fields:
        config["form"] = {
            "type": "object",
            "properties": {
                name: {"type": "string", "title": "Ý kiến" if name == COMMENT else name} for name in fields
            },
        }
        config["ui"] = {name: {"ui:widget": "textarea"} for name in fields}
    if decided:
        config["actions"] = [
            {"id": "approve", "label": "Duyệt", "variables": {decided: True}},
            {"id": "return", "label": "Trả lại", "variables": {decided: False}},
        ]
    else:
        config["actions"] = [{"id": "done", "label": "Hoàn thành", "variables": {}}]
    return config
