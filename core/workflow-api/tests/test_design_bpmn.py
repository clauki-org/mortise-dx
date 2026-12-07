# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử bộ sinh và bộ đọc BPMN của trình thiết kế quy trình (ADR 0102): mọi quy trình viết tay trong tập
# con đọc thành danh sách bước rồi sinh lại thì mọi phần đọc BPMN của lõi cho cùng kết quả; quy trình ngoài
# tập con chỉ xem; danh sách sai luật hay chứa biểu thức bị từ chối trước khi sinh.

import glob
import os
import xml.etree.ElementTree as ET

import pytest
from pydantic import ValidationError

from app.authority import authority_steps, static_groups
from app.decisions import decision_variables
from app.design_bpmn import generate
from app.design_model import ProcessDesign, canonical, validate
from app.design_parse import OutsideSubset, parse
from app.fields import step_fields
from app.names import node_names
from app.notice import texts_of
from app.policy import Denied
from app.seal import seal_of

REPO = os.path.join(os.path.dirname(__file__), "..", "..", "..")
READERS = (decision_variables, authority_steps, step_fields, node_names, static_groups, seal_of, texts_of)
SETTINGS = {b"{{review_threshold_m2}}": b"100", b"{{publication_period}}": b"P10D"}
ROLES = frozenset({"user", "manager"})


def shipped() -> list[tuple[str, bytes]]:
    found = []
    for path in sorted(
        glob.glob(f"{REPO}/apps/*/bpmn/*.bpmn20.xml") + glob.glob(f"{REPO}/core/workflow/fixtures/*.xml")
    ):
        content = open(path, "rb").read()
        for placeholder, value in SETTINGS.items():
            content = content.replace(placeholder, value)
        found.append((os.path.basename(path).removesuffix(".bpmn20.xml"), content))
    return found


def readings(bpmn: bytes, key: str) -> list:
    return [read(bpmn, key) for read in READERS]


# Quy trình có cổng rẽ theo điều kiện tự viết (không phải Duyệt, Trả lại) nằm ngoài tập con:
# trình thiết kế chỉ xem. Kèm phần đầu tiên bị từ chối: rà soát trụ sở có mortise:record ở bước chờ.
READ_ONLY = {"facilities-review": "record", "incoming-handling": "route"}


@pytest.mark.parametrize(("key", "bpmn"), [p for p in shipped() if p[0] not in READ_ONLY])
def test_hand_written_round_trip(key, bpmn):
    design = parse(bpmn, key)
    generated = generate(key, design)
    assert parse(generated, key) == design
    assert readings(generated, key) == readings(bpmn, key)


@pytest.mark.parametrize(("key", "reason"), sorted(READ_ONLY.items()))
def test_hand_written_with_free_condition_is_read_only(key, reason):
    with pytest.raises(OutsideSubset, match=reason):
        parse(dict(shipped())[key], key)


def design(**changes) -> ProcessDesign:
    base = {
        "name": "Đề nghị",
        "steps": [
            {
                "kind": "branch",
                "id": "route",
                "variable": "amount",
                "op": ">",
                "value": 100,
                "steps": [
                    {
                        "kind": "task",
                        "id": "finance",
                        "name": "Phòng Tài chính xem xét",
                        "authority": True,
                        "role": "manager",
                        "fields": ["comment"],
                    },
                    {"kind": "wait", "id": "hold", "name": "Chờ", "duration": "P2D"},
                ],
            },
            {
                "kind": "task",
                "id": "approve",
                "name": "Duyệt",
                "role": "manager",
                "four_eyes": True,
                "due": "P3D",
                "fields": ["comment", "approved_approve"],
                "notify": "Có đề nghị chờ duyệt",
                "decision": {"variable": "approved_approve", "end_id": "returned", "end_name": "Trả lại"},
            },
        ],
        "end_id": "done",
        "end_name": "Đã duyệt",
    }
    return ProcessDesign.model_validate(base | changes)


def test_generated_has_expected_nodes_and_checks():
    bpmn = generate("demo-request", design())
    # Vai trò của bước theo bảng phân cấp chỉ dùng cho dòng gốc thêm vào bảng, không nằm trong BPMN.
    assert parse(bpmn, "demo-request") == canonical(design())
    assert node_names(bpmn, "demo-request") == {
        "finance": ("task", "Phòng Tài chính xem xét"),
        "approve": ("task", "Duyệt"),
        "hold": ("wait", "Chờ"),
        "returned": ("end", "Trả lại"),
        "done": ("end", "Đã duyệt"),
    }
    assert authority_steps(bpmn, "demo-request") == {"finance"}
    assert step_fields(bpmn, "demo-request") == {
        "finance": {"comment"},
        "approve": {"comment", "approved_approve"},
    }
    # Biến của nhánh rẽ đặt trước mọi bước nên người lập gửi được; biến quyết định thì không.
    assert "approved_approve" in decision_variables(bpmn, "demo-request")
    assert "amount" not in decision_variables(bpmn, "demo-request")
    root = ET.fromstring(bpmn)  # noqa: S314
    categories = [
        t.get("{http://flowable.org/bpmn}category") for t in root.iter() if t.tag.endswith("userTask")
    ]
    assert categories == [None, "four-eyes"]


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "${execution.getVariable('x')}"},
        {"name": "#{bean.run()}"},
        {"end_name": "A\nB"},
        {"end_name": "Đã duyệt\n"},
        {"end_id": "done\n"},
        {"steps": [{"kind": "task", "id": "a", "name": "A", "role": "manager\n"}]},
        {"extra": "x"},
        {"steps": [{"kind": "task", "id": "a", "name": "A", "role": "manager", "due": "${due}"}]},
        {"steps": [{"kind": "task", "id": "a", "name": "A", "role": "${role}"}]},
        {"steps": [{"kind": "task", "id": "a-b", "name": "A", "role": "manager"}]},
        {"steps": [{"kind": "wait", "id": "w", "name": "W", "duration": "1 day"}]},
        {
            "steps": [
                {
                    "kind": "branch",
                    "id": "b",
                    "variable": "x",
                    "op": "==",
                    "value": "a'b",
                    "steps": [{"kind": "task", "id": "a", "name": "A", "role": "manager"}],
                }
            ]
        },
        {"steps": [{"kind": "script", "id": "s"}]},
    ],
)
def test_shape_refused(bad):
    with pytest.raises(ValidationError):
        design(**bad)


def task(**extra) -> dict:
    return {"kind": "task", "id": "a", "name": "A", "role": "manager"} | extra


@pytest.mark.parametrize(
    ("steps", "reason"),
    [
        ([task(role="tenant_admin")], "không chọn được"),
        ([task(role=None)], "chưa chọn vai trò"),
        ([task(fields=["ok"], decision={"variable": "ok", "end_id": "no"})], "Người lập không tự duyệt"),
        ([task(four_eyes=True, decision={"variable": "ok", "end_id": "no"})], "biến quyết định"),
        ([task(fields=["initiator"])], "dành cho lõi"),
        ([task(), task()], "dùng hai lần"),
        ([task(id="done")], "dùng hai lần"),
        ([{"kind": "wait", "id": "w", "name": "W", "duration": "P1D"}], "ít nhất một bước"),
        (
            [
                task(),
                {
                    "kind": "branch",
                    "id": "b",
                    "variable": "x",
                    "op": "==",
                    "value": True,
                    "steps": [task(id="c")],
                },
            ],
            "trước mọi bước",
        ),
        (
            [
                {
                    "kind": "branch",
                    "id": "b",
                    "variable": "comment",
                    "op": "==",
                    "value": True,
                    "steps": [task(fields=["comment"])],
                }
            ],
            "là trường của một bước",
        ),
        (
            [{"kind": "branch", "id": "b", "variable": "x", "op": ">", "value": "a", "steps": [task()]}],
            "chỉ dùng với số",
        ),
        (
            [{"kind": "branch", "id": "b", "variable": "x", "op": ">", "value": 1e-7, "steps": [task()]}],
            "sáu chữ số lẻ",
        ),
    ],
)
def test_rules_refused(steps, reason):
    with pytest.raises(Denied, match=reason):
        validate(design(steps=steps), ROLES)


def test_two_branches_refused():
    branch = {"kind": "branch", "id": "b", "variable": "x", "op": "==", "value": True, "steps": [task()]}
    with pytest.raises(Denied, match="một nhánh"):
        validate(design(steps=[branch, branch | {"id": "c", "steps": [task(id="d")]}]), ROLES)


def test_branch_condition_guards_missing_variable():
    bpmn = generate("demo-request", design()).decode()
    assert (
        'execution.getVariable("amount") != null &amp;&amp; execution.getVariable("amount") &gt; 100' in bpmn
    )


def test_decimal_branch_value_round_trips():
    branch = {"kind": "branch", "id": "b", "variable": "x", "op": ">=", "value": 0.25, "steps": [task()]}
    designed = design(steps=[branch])
    validate(designed, ROLES)
    assert parse(generate("demo-request", designed), "demo-request") == designed
