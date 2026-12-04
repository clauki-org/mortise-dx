# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đọc BPMN đã deploy thành danh sách bước của trình thiết kế (ADR 0102), hay báo quy trình nằm ngoài tập
# con. Đọc chặt: phần tử, thuộc tính hay điều kiện nào không có chỗ trong design_model.py thì từ chối cả quy
# trình thay vì bỏ qua, vì lưu lại từ một danh sách thiếu phần đó là xóa nó khỏi quy trình. Quy trình ngoài
# tập con (ví dụ có cổng rẽ nhánh với điều kiện tự viết) chỉ xem được. Cùng hàm này kiểm lại BPMN do
# design_bpmn.py vừa sinh.

import re
import xml.etree.ElementTree as ET

from pydantic import ValidationError

from .design_model import BranchStep, Decision, ProcessDesign, TaskStep, WaitStep
from .policy import FOUR_EYES

BPMN = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"
FLOWABLE = "{http://flowable.org/bpmn}"
MORTISE = "{https://mortise-dx/bpmn}"
XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"

# Thuộc tính đọc được của từng loại phần tử; có thuộc tính khác là ngoài tập con.
ALLOWED = {
    "process": {"id", "name", "isExecutable", f"{MORTISE}seal"},
    "startEvent": {"id"},
    "endEvent": {"id", "name", f"{MORTISE}notify"},
    "userTask": {
        "id",
        "name",
        f"{FLOWABLE}candidateGroups",
        f"{FLOWABLE}category",
        f"{FLOWABLE}dueDate",
        f"{MORTISE}notify",
        f"{MORTISE}notify-initiator",
    },
    "exclusiveGateway": {"id", "default"},
    "sequenceFlow": {"id", "sourceRef", "targetRef"},
    "intermediateCatchEvent": {"id", "name"},
}
_APPROVE = re.compile(r'\$\{execution\.getVariable\("([A-Za-z_]\w*)"\) == true\}')
_BRANCH = re.compile(
    r'\$\{execution\.getVariable\("([A-Za-z_]\w*)"\) != null && execution\.getVariable\("\1"\) '
    r"(==|!=|>=|<=|>|<) (true|false|-?\d+(?:\.\d+)?|'[\w ]+')\}"
)
_AUTHORITY = re.compile(r"\$\{authority_([A-Za-z_]\w*)\}")


class OutsideSubset(ValueError):
    """Quy trình có phần trình thiết kế không biểu diễn được; lý do đọc được cho quản trị org."""


def parse(bpmn: bytes, key: str) -> ProcessDesign:
    try:
        # BPMN đọc từ Flowable: do bộ cài hay chính workflow-api deploy (xem decisions.py).
        root = ET.fromstring(bpmn)  # noqa: S314
    except ET.ParseError as error:
        raise OutsideSubset(f"BPMN sai cú pháp: {error}") from error
    if [child.tag for child in root] != [f"{BPMN}process"] or root[0].get("id") != key:
        raise OutsideSubset(f'tệp phải chỉ có một <process id="{key}">, không kèm sơ đồ hay phần tử khác')
    return _Reader(root[0]).design()


class _Reader:
    def __init__(self, process: ET.Element):
        self.process = process
        _check_attributes(process, "process")
        self.nodes: dict[str, ET.Element] = {}
        self.outgoing: dict[str, list[ET.Element]] = {}
        for element in process:
            tag = element.tag.removeprefix(BPMN)
            if tag not in ALLOWED or tag == "process":
                raise OutsideSubset(f"có phần tử <{tag}> mà trình thiết kế không sửa được")
            _check_attributes(element, tag)
            if tag == "sequenceFlow":
                self.outgoing.setdefault(element.get("sourceRef", ""), []).append(element)
            else:
                self.nodes[element.get("id", "")] = element
        self.seen: set[str] = set()
        stray = sorted(set(self.outgoing) - set(self.nodes))
        if stray:
            raise OutsideSubset(f"có luồng đi ra từ nút không có: {', '.join(stray)}")

    def design(self) -> ProcessDesign:
        starts = [n for n in self.nodes.values() if n.tag == f"{BPMN}startEvent"]
        if len(starts) != 1 or len(starts[0]):
            raise OutsideSubset("phải có đúng một điểm bắt đầu đơn giản")
        self.seen.add(starts[0].get("id", ""))
        steps, end = self.walk(self.follow(starts[0].get("id", "")), None)
        if end is None:
            raise OutsideSubset("quy trình không kết thúc ở một điểm kết thúc")
        unvisited = sorted(set(self.nodes) - self.seen)
        if unvisited:
            raise OutsideSubset(f"có nút nằm ngoài đường đi nối tiếp: {', '.join(unvisited)}")
        try:
            return ProcessDesign(
                name=self.process.get("name") or self.process.get("id", ""),
                seal=self.process.get(f"{MORTISE}seal") == "true",
                steps=tuple(steps),
                end_id=end.get("id", ""),
                end_name=end.get("name") or end.get("id", ""),
                end_notify=end.get(f"{MORTISE}notify"),
            )
        except ValidationError as error:
            raise OutsideSubset(_first(error)) from error

    def follow(self, node: str) -> str:
        """Nút sau `node` khi nó có đúng một luồng ra, không điều kiện."""
        flows = self.outgoing.get(node, [])
        if len(flows) != 1 or len(flows[0]):
            raise OutsideSubset(f"nút '{node}' phải có đúng một luồng ra không điều kiện")
        return flows[0].get("targetRef", "")

    def walk(self, node: str, join: str | None) -> tuple[list, ET.Element | None]:
        steps: list = []
        while node != join:
            if node in self.seen or node not in self.nodes:
                raise OutsideSubset(f"đường đi quay lại hay trỏ tới nút không có: '{node}'")
            self.seen.add(node)
            element = self.nodes[node]
            tag = element.tag.removeprefix(BPMN)
            if tag == "endEvent":
                if join is not None or len(element):
                    raise OutsideSubset(f"nhánh rẽ kết thúc riêng ở '{node}'")
                return steps, element
            if tag == "userTask":
                task, node = self.task(element)
                steps.append(task)
            elif tag == "intermediateCatchEvent":
                steps.append(_wait(element))
                node = self.follow(node)
            elif tag == "exclusiveGateway" and join is None:
                branch, node = self.branch(element)
                steps.append(branch)
            else:
                raise OutsideSubset(f"nút '{node}' ({tag}) không đứng được ở chỗ này")
        return steps, None

    def task(self, element: ET.Element) -> tuple[TaskStep, str]:
        node = element.get("id", "")
        after = self.follow(node)
        decision = None
        target = self.nodes.get(after)
        if target is not None and target.tag == f"{BPMN}exclusiveGateway":
            decision, after = self.decision(target)
        return _task(element, decision), after

    def decision(self, gateway: ET.Element) -> tuple[Decision, str]:
        conditional, default = self.split(gateway)
        match = _APPROVE.fullmatch(_condition(conditional))
        end = self.nodes.get(default.get("targetRef", ""))
        if match is None or end is None or end.tag != f"{BPMN}endEvent" or len(end):
            raise OutsideSubset(f"cổng '{gateway.get('id')}' không phải cổng Duyệt, Trả lại")
        self.seen.update({gateway.get("id", ""), end.get("id", "")})
        decision = Decision(
            variable=match.group(1),
            end_id=end.get("id", ""),
            end_name=end.get("name") or end.get("id", ""),
            end_notify=end.get(f"{MORTISE}notify"),
        )
        return decision, conditional.get("targetRef", "")

    def branch(self, gateway: ET.Element) -> tuple[BranchStep, str]:
        conditional, default = self.split(gateway)
        match = _BRANCH.fullmatch(_condition(conditional))
        if match is None:
            raise OutsideSubset(
                f"điều kiện của cổng '{gateway.get('id')}' không phải dạng so một biến đơn giản"
            )
        join = default.get("targetRef", "")
        inner, _ = self.walk(conditional.get("targetRef", ""), join)
        variable, op, literal = match.groups()
        try:
            branch = BranchStep(
                id=gateway.get("id", ""),
                variable=variable,
                op=op,
                value=_literal(literal),
                steps=tuple(inner),
            )
        except ValidationError as error:
            raise OutsideSubset(_first(error)) from error
        return branch, join

    def split(self, gateway: ET.Element) -> tuple[ET.Element, ET.Element]:
        flows = self.outgoing.get(gateway.get("id", ""), [])
        defaults = [f for f in flows if f.get("id") == gateway.get("default")]
        others = [f for f in flows if f.get("id") != gateway.get("default")]
        if len(flows) != 2 or len(defaults) != 1 or len(defaults[0]):
            raise OutsideSubset(
                f"cổng '{gateway.get('id')}' phải có một nhánh điều kiện và một nhánh mặc định"
            )
        return others[0], defaults[0]


def _check_attributes(element: ET.Element, tag: str) -> None:
    extra = sorted(set(element.attrib) - ALLOWED[tag])
    if extra:
        raise OutsideSubset(f'<{tag} id="{element.get("id")}"> có thuộc tính {", ".join(extra)}')


def _condition(flow: ET.Element) -> str:
    children = list(flow)
    if len(children) != 1 or children[0].tag != f"{BPMN}conditionExpression" or len(children[0]):
        raise OutsideSubset(f"luồng '{flow.get('id')}' không có điều kiện đơn giản")
    if set(children[0].attrib) - {XSI_TYPE}:
        raise OutsideSubset(f"điều kiện của luồng '{flow.get('id')}' có thuộc tính lạ")
    return (children[0].text or "").strip()


def _literal(text: str) -> bool | float | str:
    if text in ("true", "false"):
        return text == "true"
    if text.startswith("'"):
        return text[1:-1]
    return float(text)


def _task(element: ET.Element, decision: Decision | None) -> TaskStep:
    node = element.get("id", "")
    groups = element.get(f"{FLOWABLE}candidateGroups", "")
    authority = _AUTHORITY.fullmatch(groups)
    if authority is not None and authority.group(1) != node:
        raise OutsideSubset(f"bước '{node}' đọc bảng phân cấp của bước khác")
    category = element.get(f"{FLOWABLE}category")
    if category not in (None, FOUR_EYES):
        raise OutsideSubset(f"bước '{node}' có category '{category}'")
    try:
        return TaskStep(
            id=node,
            name=element.get("name") or node,
            role=None if authority else groups,
            authority=authority is not None,
            four_eyes=category == FOUR_EYES,
            due=element.get(f"{FLOWABLE}dueDate"),
            fields=tuple(_fields(element)),
            notify=element.get(f"{MORTISE}notify"),
            notify_initiator=element.get(f"{MORTISE}notify-initiator"),
            decision=decision,
        )
    except ValidationError as error:
        raise OutsideSubset(f"bước '{node}': {_first(error)}") from error


def _fields(element: ET.Element) -> list[str]:
    children = list(element)
    if not children:
        return []
    if len(children) != 1 or children[0].tag != f"{BPMN}extensionElements":
        raise OutsideSubset(f"bước '{element.get('id')}' có phần tử con lạ")
    found = []
    for prop in children[0]:
        if prop.tag != f"{FLOWABLE}formProperty" or set(prop.attrib) != {"id"} or len(prop):
            raise OutsideSubset(f"bước '{element.get('id')}' có phần mở rộng ngoài formProperty id")
        found.append(prop.get("id", ""))
    return found


def _wait(element: ET.Element) -> WaitStep:
    timers = list(element)
    durations = list(timers[0]) if len(timers) == 1 and timers[0].tag == f"{BPMN}timerEventDefinition" else []
    if len(durations) != 1 or durations[0].tag != f"{BPMN}timeDuration" or durations[0].attrib:
        raise OutsideSubset(f"bước chờ '{element.get('id')}' không phải hẹn giờ theo thời hạn")
    try:
        return WaitStep(
            id=element.get("id", ""),
            name=element.get("name") or element.get("id", ""),
            duration=(durations[0].text or "").strip(),
        )
    except ValidationError as error:
        raise OutsideSubset(f"bước chờ '{element.get('id')}': {_first(error)}") from error


def _first(error: ValidationError) -> str:
    detail = error.errors()[0]
    where = ".".join(str(part) for part in detail["loc"])
    return f"{where}: {detail['msg']}"
