# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Tập con BPMN mà trình thiết kế quy trình sửa được (ADR 0102), dưới dạng danh sách bước. Trình duyệt chỉ
# gửi danh sách này, không bao giờ gửi XML: design_bpmn.py sinh BPMN từ nó, design_parse.py đọc ngược BPMN
# đã deploy thành nó. Khóa lạ bị từ chối (extra="forbid"), mọi chữ đi qua mẫu đóng, nên không có đường nào
# để biểu thức `${...}` của Flowable lọt vào tên bước, vai trò hay thời hạn. validate() kiểm các luật cần
# nhìn cả danh sách.

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .policy import RESERVED_PREFIX, RESERVED_VARIABLES, Denied

# Mã bước, mã kết thúc: không có dấu gạch ngang, nên không trùng mã cổng và luồng design_bpmn.py tự đặt (có
# gạch ngang). Bước theo bảng phân cấp dùng mã bước trong tên biến `authority_<mã>`, nên mã phải là định
# danh.
Id = Annotated[str, StringConstraints(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}\Z")]
Variable = Annotated[str, StringConstraints(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}\Z")]
# Chữ hiện cho người dùng. Không nhận `${` hay `#{`: Flowable tính biểu thức trong tên bước và trong vài
# thuộc tính khác; một tên chứa biểu thức thành mã chạy trên máy chủ.
Text = Annotated[
    str, StringConstraints(min_length=1, max_length=200, pattern=r"^(?![\s\S]*[$#]\{)[^\x00-\x1f]+\Z")
]
Notice = Annotated[
    str, StringConstraints(min_length=1, max_length=300, pattern=r"^(?![\s\S]*[$#]\{)[^\x00-\x1f]+\Z")
]
Role = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*\Z")]
# Thời hạn ISO 8601 dạng ngày, giờ, phút, giây (P3D, PT4H, P1DT12H); số tối đa ba chữ số.
Duration = Annotated[
    str, StringConstraints(pattern=r"^P(?=\d|T\d)(\d{1,3}D)?(T(?=\d)(\d{1,3}H)?(\d{1,3}M)?(\d{1,3}S)?)?\Z")
]
# Giá trị chữ đem so ở nhánh rẽ: chỉ chữ, số, khoảng trắng, vì nó được viết vào biểu thức của điều kiện.
Word = Annotated[str, StringConstraints(min_length=1, max_length=50, pattern=r"^[\w ]+\Z")]

# Vai trò chọn được cho bước người làm. Vai trò khác của realm (tenant_admin, rollup_reader) không làm bước
# nào.
STEP_ROLES = frozenset({"user", "manager"})


class Closed(BaseModel):
    # Mẫu dùng lookahead, nên dùng bộ regex của Python thay cho bộ mặc định của pydantic. Mẫu kết thúc
    # bằng \Z, không bằng $: với bộ regex của Python, $ nhận cả một dấu xuống dòng ở cuối chuỗi.
    model_config = ConfigDict(extra="forbid", frozen=True, regex_engine="python-re")


class Decision(Closed):
    variable: Variable = Field(description="Biến nút Duyệt đặt true, nút Trả lại đặt false")
    end_id: Id = Field(description="Mã điểm kết thúc khi trả lại")
    end_name: Text = "Trả lại"
    end_notify: Notice | None = None


class TaskStep(Closed):
    kind: Literal["task"] = "task"
    id: Id
    name: Text
    role: Role | None = Field(
        default=None,
        description="Vai trò làm bước; bước theo bảng phân cấp: vai trò của dòng gốc thêm cho đơn vị chưa có",
    )
    authority: bool = Field(default=False, description="Vai trò lấy từ bảng phân cấp thẩm quyền (ADR 0028)")
    four_eyes: bool = Field(default=False, description="Người lập hồ sơ không tự làm bước này")
    due: Duration | None = None
    fields: tuple[Variable, ...] = Field(default=(), description="Trường bước này ghi (ADR 0031)")
    notify: Notice | None = None
    notify_initiator: Notice | None = None
    decision: Decision | None = None


class WaitStep(Closed):
    kind: Literal["wait"] = "wait"
    id: Id
    name: Text
    duration: Duration


Inner = Annotated[TaskStep | WaitStep, Field(discriminator="kind")]


class BranchStep(Closed):
    kind: Literal["branch"] = "branch"
    id: Id
    variable: Variable
    op: Literal["==", "!=", ">", ">=", "<", "<="]
    value: bool | Annotated[float, Field(allow_inf_nan=False)] | Word
    steps: tuple[Inner, ...] = Field(min_length=1, description="Các bước chỉ chạy khi điều kiện đúng")


Step = Annotated[TaskStep | WaitStep | BranchStep, Field(discriminator="kind")]


class ProcessDesign(Closed):
    name: Text
    seal: bool = Field(
        default=False, description="Niêm phong hồ sơ khi kết thúc (ADR 0053); giữ như bản đang chạy"
    )
    steps: tuple[Step, ...] = Field(min_length=1, max_length=40)
    end_id: Id
    end_name: Text
    end_notify: Notice | None = None


def tasks_of(design: ProcessDesign) -> list[TaskStep]:
    return [step for step in flat(design) if isinstance(step, TaskStep)]


def flat(design: ProcessDesign) -> list[TaskStep | WaitStep | BranchStep]:
    """Mọi bước theo thứ tự, bước trong nhánh đứng ngay sau nhánh."""
    found: list[TaskStep | WaitStep | BranchStep] = []
    for step in design.steps:
        found.append(step)
        if isinstance(step, BranchStep):
            found.extend(step.steps)
    return found


def validate(design: ProcessDesign, roles: frozenset[str]) -> None:
    """Luật cần nhìn cả danh sách; ném Denied(400) với lý do đọc được. `roles`: vai trò chọn được."""
    problems = _problems(design, roles)
    if problems:
        raise Denied(400, "Quy trình chưa lưu được: " + "; ".join(problems) + ".")


def _problems(design: ProcessDesign, roles: frozenset[str]) -> list[str]:
    steps = flat(design)
    tasks = tasks_of(design)
    ids = [step.id for step in steps] + [design.end_id] + [t.decision.end_id for t in tasks if t.decision]
    problems = [f"mã '{i}' dùng hai lần" for i in sorted({i for i in ids if ids.count(i) > 1})]
    if not tasks:
        problems.append("cần ít nhất một bước người làm")
    for task in tasks:
        problems += _task_problems(task, roles)
    branches = [step for step in design.steps if isinstance(step, BranchStep)]
    if len(branches) > 1:
        problems.append("chỉ có một nhánh rẽ")
    for branch in branches:
        problems += _branch_problems(design, branch, tasks)
    return problems


def _task_problems(task: TaskStep, roles: frozenset[str]) -> list[str]:
    problems = []
    if task.role is None and not task.authority:
        problems.append(f"bước '{task.name}' chưa chọn vai trò")
    if task.role is not None and task.role not in roles:
        problems.append(
            f"bước '{task.name}': vai trò '{task.role}' không chọn được (chọn {', '.join(sorted(roles))})"
        )
    # Bước quyết định luôn bật người lập không tự duyệt: người lập tự duyệt hồ sơ của mình chính là điều quy
    # tắc này có để chặn.
    if task.decision is not None and not task.four_eyes:
        problems.append(f"bước '{task.name}' có nút quyết định nên phải bật \"Người lập không tự duyệt\"")
    # Biến quyết định là trường của bước (ADR 0031): thiếu thì người lập hay người làm bước khác gửi được nó.
    if task.decision is not None and task.decision.variable not in task.fields:
        problems.append(f"bước '{task.name}': biến quyết định phải nằm trong trường của bước")
    for name in sorted(set(task.fields)):
        if name in RESERVED_VARIABLES or name.startswith(RESERVED_PREFIX):
            problems.append(f"bước '{task.name}': tên trường '{name}' dành cho lõi")
    return problems


def _branch_problems(design: ProcessDesign, branch: BranchStep, tasks: list[TaskStep]) -> list[str]:
    problems = []
    before = design.steps[: design.steps.index(branch)]
    # Điều kiện đứng sau một bước người làm thì decisions.py coi biến của nó là quyết định, người lập không
    # đặt được, và hồ sơ không bao giờ đi vào nhánh. Đặt nhánh trước mọi bước người làm thì biến do người
    # lập gửi.
    if any(isinstance(step, TaskStep) for step in before):
        problems.append("nhánh rẽ phải đứng trước mọi bước người làm")
    if any(branch.variable in task.fields for task in tasks):
        problems.append(
            f"biến '{branch.variable}' của nhánh rẽ là trường của một bước, người lập không gửi được"
        )
    if branch.variable in RESERVED_VARIABLES or branch.variable.startswith(RESERVED_PREFIX):
        problems.append(f"biến '{branch.variable}' dành cho lõi")
    if not isinstance(branch.value, float) and branch.op not in ("==", "!="):
        problems.append("so lớn, nhỏ chỉ dùng với số")
    # Số viết vào điều kiện dạng thập phân thường; số quá lớn hay quá nhiều chữ số lẻ không viết lại đúng.
    if isinstance(branch.value, float) and (
        abs(branch.value) >= 1e12 or round(branch.value, 6) != branch.value
    ):
        problems.append("giá trị so của nhánh rẽ nhỏ hơn 1000 tỷ, tối đa sáu chữ số lẻ")
    return problems


def canonical(design: ProcessDesign) -> ProcessDesign:
    """Bản thiết kế như đọc lại từ BPMN: vai trò của bước theo bảng phân cấp chỉ dùng để thêm dòng gốc,
    không nằm trong BPMN, nên bỏ đi khi so hai bản."""
    data = design.model_dump()
    for step in data["steps"]:
        for item in [step, *step.get("steps", [])]:
            if item.get("authority"):
                item["role"] = None
    return ProcessDesign.model_validate(data)
