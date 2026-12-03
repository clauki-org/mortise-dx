# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Quy tắc giao một việc cho một người cụ thể (ADR 0111). Hàm thuần như policy.py: assign_routes.py lấy task
# từ Flowable và danh bạ core.users của đơn vị rồi hỏi các hàm ở đây. Người được giao là người được hoàn
# thành task theo check_can_complete, nên ai được nhận việc cũng phải thỏa đúng các điều đó lúc giao: cùng
# đơn vị, có vai trò của bước, không phải người lập hồ sơ ở bước bật người lập không tự duyệt. Giao sai thì
# task rời bảng việc của cả nhóm và nằm lại ở một người không làm được.

from collections.abc import Iterable
from dataclasses import dataclass

from .policy import APPROVER_ROLE, FOUR_EYES, SECOND_FACTOR, Caller, Denied, TaskView


@dataclass(frozen=True)
class Person:
    sub: str
    name: str
    roles: frozenset[str]
    enabled: bool = True


def eligible(people: Iterable[Person], task: TaskView) -> list[Person]:
    """Người trong danh bạ đơn vị nhận được task: tài khoản đang mở, có vai trò của một nhóm ứng viên.

    Người lập không nhận được bước bật người lập không tự duyệt của hồ sơ mình: giao cho họ thì task nằm lại
    mà không ai làm được.
    """
    return sorted(
        (
            person
            for person in people
            if person.enabled
            and person.roles & task.candidate_groups
            and not (task.category == FOUR_EYES and person.sub == task.initiator)
        ),
        key=lambda person: (person.name.casefold(), person.sub),
    )


def check_can_assign(caller: Caller, task: TaskView) -> None:
    """Ném Denied nếu caller không được giao hay trả lại task.

    Được: người đang giữ task (giao tiếp hay trả về nhóm), người có vai trò của bước khi task chưa ai nhận, và
    lãnh đạo (manager) của đơn vị để điều phối lại việc đã giao. Bước của tenant con giao cho tenant cha
    (ADR 0029) chỉ hoàn thành được, không giao được: danh bạ tenant cha không có vai trò trong hồ sơ tenant
    con.
    """
    if task.tenant != caller.tenant:
        raise Denied(404, "Không tìm thấy task.")
    # Như check_can_complete: lãnh đạo và bước theo bảng phân cấp cần OTP, để người chỉ có mật khẩu không chọn
    # được ai quyết định bước đó.
    if (APPROVER_ROLE in caller.roles or task.authority) and SECOND_FACTOR not in caller.methods:
        raise Denied(403, "Người giao việc này phải đăng nhập hai bước (mật khẩu và mã OTP).")
    # Người lập chọn được người làm bước bật người lập không tự duyệt của hồ sơ mình là tự chọn người duyệt
    # cho mình.
    if task.category == FOUR_EYES and task.initiator == caller.sub:
        raise Denied(403, "Người gửi yêu cầu không được tự chọn người duyệt hồ sơ của mình.")
    if task.assignee == caller.sub or APPROVER_ROLE in caller.roles:
        return
    if task.assignee is not None:
        raise Denied(403, "Việc đã giao cho người khác; chỉ người đó hay lãnh đạo đơn vị giao lại được.")
    if not task.candidate_groups & caller.roles:
        raise Denied(403, "Vai trò của bạn không được nhận hay giao việc này.")


def check_target(target: str | None, task: TaskView, people: Iterable[Person]) -> None:
    """Người được giao phải là một người nhận được task (eligible); None là trả task về nhóm."""
    if target is None:
        if task.assignee is None:
            raise Denied(409, "Việc chưa giao cho ai, không có gì để trả lại.")
        return
    if target not in {person.sub for person in eligible(people, task)}:
        raise Denied(
            400,
            "Người được chọn không nhận được việc này: tài khoản phải đang mở, cùng đơn vị, có vai trò của "
            "bước, và không phải người gửi yêu cầu ở bước bật người lập không tự duyệt. Chọn người trong "
            "danh sách.",
        )
