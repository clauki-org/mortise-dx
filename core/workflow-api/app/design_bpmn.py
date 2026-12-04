# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Sinh BPMN từ danh sách bước của trình thiết kế quy trình (ADR 0102). Chỉ sinh đúng những dạng các gói đã
# viết tay và Flowable đã chạy: userTask có candidateGroups, category four-eyes, dueDate, formProperty; cổng
# quyết định `approved == true` với nhánh mặc định là trả lại; bước chờ hẹn giờ; một cổng rẽ nhánh trước mọi
# bước người làm. Mọi chữ đã qua mẫu đóng của design_model.py và ElementTree tự thoát ký tự XML, nên tệp
# sinh ra không chứa gì ngoài những phần tử ở đây. Hàm thuần, không gọi mạng; design_parse.py đọc ngược tệp
# này để kiểm.

import xml.etree.ElementTree as ET

from .design_model import BranchStep, ProcessDesign, TaskStep, WaitStep
from .policy import FOUR_EYES

BPMN_NS = "http://www.omg.org/spec/BPMN/20100524/MODEL"
FLOWABLE_NS = "http://flowable.org/bpmn"
MORTISE_NS = "https://mortise-dx/bpmn"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"
for _prefix, _uri in (("", BPMN_NS), ("flowable", FLOWABLE_NS), ("mortise", MORTISE_NS), ("xsi", XSI_NS)):
    ET.register_namespace(_prefix, _uri)

B = f"{{{BPMN_NS}}}"
F = f"{{{FLOWABLE_NS}}}"
M = f"{{{MORTISE_NS}}}"
# Mã nút và luồng do bộ sinh tự đặt có dấu gạch ngang, mã của người thiết kế thì không (design_model.Id).
START = "start-event"
# Nhánh mặc định của một cổng: không có điều kiện, ghi vào thuộc tính default của cổng.
DEFAULT = object()


def approve_condition(variable: str) -> str:
    return f'${{execution.getVariable("{variable}") == true}}'


def branch_condition(branch: BranchStep) -> str:
    read = f'execution.getVariable("{branch.variable}")'
    value = branch.value
    if isinstance(value, bool):
        literal = "true" if value else "false"
    elif isinstance(value, float):
        # Số in theo máy chủ, không theo chữ người gửi: 1e3 hay 1_000 không vào được biểu thức.
        literal = str(int(value)) if value.is_integer() else f"{value:.6f}".rstrip("0")
    else:
        literal = f"'{value}'"
    # Thiếu biến thì đi nhánh mặc định (bỏ qua các bước trong nhánh), không để Flowable báo lỗi so null.
    return f"${{{read} != null && {read} {branch.op} {literal}}}"


class _Builder:
    def __init__(self, key: str, design: ProcessDesign):
        self.root = ET.Element(f"{B}definitions", {"targetNamespace": "https://mortise-dx/designer"})
        attributes = {"id": key, "name": design.name, "isExecutable": "true"}
        if design.seal:
            attributes[f"{M}seal"] = "true"
        self.process = ET.SubElement(self.root, f"{B}process", attributes)
        self.flows = 0

    def node(self, tag: str, attributes: dict[str, str]) -> ET.Element:
        return ET.SubElement(self.process, f"{B}{tag}", attributes)

    def link(self, sources: list[tuple[str, object]], target: str) -> None:
        for source, condition in sources:
            self.flows += 1
            flow_id = f"flow-{self.flows}"
            flow = self.node("sequenceFlow", {"id": flow_id, "sourceRef": source, "targetRef": target})
            if condition is DEFAULT:
                self.gateway(source).set("default", flow_id)
            elif condition is not None:
                expression = ET.SubElement(
                    flow, f"{B}conditionExpression", {f"{{{XSI_NS}}}type": "tFormalExpression"}
                )
                expression.text = str(condition)

    def gateway(self, gateway_id: str) -> ET.Element:
        return next(g for g in self.process.iter(f"{B}exclusiveGateway") if g.get("id") == gateway_id)

    def end(self, end_id: str, name: str, notify: str | None) -> None:
        attributes = {"id": end_id, "name": name}
        if notify:
            attributes[f"{M}notify"] = notify
        self.node("endEvent", attributes)

    def step(self, step: TaskStep | WaitStep | BranchStep, sources: list[tuple[str, object]]):
        if isinstance(step, TaskStep):
            return self.task(step, sources)
        if isinstance(step, WaitStep):
            event = self.node("intermediateCatchEvent", {"id": step.id, "name": step.name})
            timer = ET.SubElement(event, f"{B}timerEventDefinition")
            ET.SubElement(timer, f"{B}timeDuration").text = step.duration
            self.link(sources, step.id)
            return [(step.id, None)]
        self.node("exclusiveGateway", {"id": step.id})
        self.link(sources, step.id)
        inner: list[tuple[str, object]] = [(step.id, branch_condition(step))]
        for nested in step.steps:
            inner = self.step(nested, inner)
        return [*inner, (step.id, DEFAULT)]

    def task(self, task: TaskStep, sources: list[tuple[str, object]]) -> list[tuple[str, object]]:
        groups = f"${{authority_{task.id}}}" if task.authority else str(task.role)
        attributes = {"id": task.id, "name": task.name, f"{F}candidateGroups": groups}
        if task.four_eyes:
            attributes[f"{F}category"] = FOUR_EYES
        if task.due:
            attributes[f"{F}dueDate"] = task.due
        if task.notify:
            attributes[f"{M}notify"] = task.notify
        if task.notify_initiator:
            attributes[f"{M}notify-initiator"] = task.notify_initiator
        element = self.node("userTask", attributes)
        if task.fields:
            extensions = ET.SubElement(element, f"{B}extensionElements")
            for name in task.fields:
                ET.SubElement(extensions, f"{F}formProperty", {"id": name})
        self.link(sources, task.id)
        if task.decision is None:
            return [(task.id, None)]
        gateway = f"decide-{task.id}"
        self.node("exclusiveGateway", {"id": gateway})
        self.link([(task.id, None)], gateway)
        decision = task.decision
        self.end(decision.end_id, decision.end_name, decision.end_notify)
        self.link([(gateway, DEFAULT)], decision.end_id)
        return [(gateway, approve_condition(decision.variable))]


def generate(key: str, design: ProcessDesign) -> bytes:
    """BPMN của quy trình `key` theo danh sách bước; người gọi đã kiểm `design` bằng design_model.validate."""
    builder = _Builder(key, design)
    builder.node("startEvent", {"id": START})
    sources: list[tuple[str, object]] = [(START, None)]
    for step in design.steps:
        sources = builder.step(step, sources)
    builder.end(design.end_id, design.end_name, design.end_notify)
    builder.link(sources, design.end_id)
    ET.indent(builder.root)
    return ET.tostring(builder.root, encoding="utf-8", xml_declaration=True)
