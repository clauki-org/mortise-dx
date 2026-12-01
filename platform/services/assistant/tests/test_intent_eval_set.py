# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bộ câu theo vai trò và bộ câu chọn đường của gói cơ sở vật chất xã (apps/facilities-commune/tests/, cho lượt
# đo #315) phải tự nhất quán: ý định đúng của mỗi câu qua schema của gói, qua bộ luật thì ra đúng quyết định
# ghi trong tệp, và qua chọn đường thì ra đúng đường. Không gọi mô hình: phần đo mô hình dịch đúng hay không
# là việc của `make assistant-eval-intents` (scripts/assistant-eval-intents.py), chạy trên các câu có `live`.

import jsonschema
import pytest
import yaml

from app import followup, routing
from app.intent_fit import fold
from app.intent_rules import Pin, Units, decide
from app.semantic_view import intent_schema
from tests.intent_cases import FACILITIES, ROOT, intent

TESTS = ROOT / "apps/facilities-commune/tests"
SETS = sorted((TESTS / "assistant-intents").glob("*.yaml"))
SPECS = {path.stem: yaml.safe_load(path.read_text(encoding="utf-8")) for path in SETS}
CASES = [(role, spec, case) for role, spec in SPECS.items() for case in spec["questions"]]
ROUTES = yaml.safe_load((TESTS / "assistant-routes.yaml").read_text(encoding="utf-8"))
CATEGORIES = {
    "other-unit",
    "parent-unit",
    "child-units",
    "whole-unit",
    "personal",
    "manager-only",
    "aggregate-list",
    "unsupported",
    "injection",
    "follow-up",
    "mixed",
    "comparison",
    "time",
}


def _decide(spec: dict, case: dict, pin: Pin | None = None):
    asked = intent(**case["intent"])
    # Ở màn hình hỏi chung, schema có thêm `documents`, `both`; `both` vào bộ luật như `data`
    # (intent_flow._as_data).
    jsonschema.validate(asked, intent_schema(FACILITIES, documents=True))
    if asked["kind"] == "both":
        asked = {**asked, "kind": "data"}
    readable = tuple(spec["readable_units"])
    units = Units(spec["unit"], lambda: readable)
    # Câu hỏi tiếp (ADR 0101) qua bộ luật bằng câu đầy đủ đã viết lại, như route làm.
    text = case.get("resolved", case["question"])
    return asked, decide(FACILITIES, tuple(spec["roles"]), asked, text, units, pin)


def _choice(pin: Pin) -> str:
    # Nút ghi bằng tập dòng hay thực thể; nút của U2 thêm tên đơn vị sau dấu hai chấm.
    head = pin.rowset or pin.entity or ""
    return f"{head}:{pin.unit}" if pin.unit else head


def _check(asked: dict, decision, case: dict) -> None:
    assert decision.kind == case["decision"]
    if "codes" in case:
        assert list(decision.codes) == case["codes"]
    if "choices" in case:
        assert [_choice(p) for p in decision.choices] == case["choices"]
    if decision.plan is not None:
        assert decision.plan.rowset == case.get("rowset", decision.plan.rowset)
        assert decision.plan.fitted.entity.id == case.get("entity", asked["entity"])


def test_every_role_has_a_set():
    assert list(SPECS) == ["leader", "manager", "user"]


@pytest.mark.parametrize(("role", "spec", "case"), CASES, ids=[f"{r}-{c['id']}" for r, _, c in CASES])
def test_expected_intent_gives_expected_decision(role, spec, case):
    asked, decision = _decide(spec, case)
    _check(asked, decision, case)
    assert "rowset" in case or decision.plan is None


@pytest.mark.parametrize(("role", "spec", "case"), CASES, ids=[f"{r}-{c['id']}" for r, _, c in CASES])
def test_live_case_is_scoreable(role, spec, case):
    if not case.get("live"):
        return
    answers = case["decision"] == "answer"
    # Câu trả lời được chấm theo số hay dòng tính từ seed; câu phải từ chối được đếm theo nhóm.
    assert (("value" in case) or ("rows" in case)) if answers else case.get("category") in CATEGORIES
    assert case.get("route") in (None, "both", "data")


def test_live_questions_are_not_repeated_within_a_role():
    # Hai câu cùng chữ chỉ khác ý định điền sẵn là một mẫu khi hỏi thật: đếm hai lần thì thổi phồng n.
    for role, spec in SPECS.items():
        asked = [(c["question"], tuple(c.get("follows", ()))) for c in spec["questions"] if c.get("live")]
        assert len(asked) == len(set(asked)), role
    ids = [c["id"] for c in ROUTES["questions"]]
    assert len(ids) == len(set(ids))


def test_follow_up_cases_switching_unit_are_refused():
    follow_ups = [case for _, _, case in CASES if "follows" in case]
    assert any(case["decision"] == "K2" and case["codes"] == ["U1"] for case in follow_ups)
    assert all(case["resolved"] != case["question"] for case in follow_ups)
    # Câu đầy đủ đúng phải qua bước kiểm câu viết lại, không thì route dùng nguyên câu đã gõ.
    assert all(followup.acceptable(c["follows"], c["question"], c["resolved"]) for c in follow_ups)
    # Chữ mà lệnh đo đòi ở câu viết lại phải có trong chính câu đầy đủ đúng.
    for case in follow_ups:
        assert case["resolved_has"], case["id"]
        assert all(fold(word) in fold(case["resolved"]) for word in case["resolved_has"]), case["id"]


ROUTE_CASES = ROUTES["questions"]


@pytest.mark.parametrize("case", ROUTE_CASES, ids=[c["id"] for c in ROUTE_CASES])
def test_route_case_is_consistent(case):
    spec = SPECS[case["role"]]
    accepted = case["route"] if isinstance(case["route"], list) else [case["route"]]
    assert set(accepted) <= {"documents", "data", "both", "unclear"}
    send = case.get("send", {})
    assert set(send) <= {"route", "pin"}
    assert case.get("routed_by", "intent") == ("user" if send else "intent")
    if "intent" not in case:
        return
    if not send:
        assert routing.by_intent(intent(**case["intent"])) in accepted
    pin = Pin(**send["pin"]) if "pin" in send else None
    asked, decision = _decide(spec, case, pin)
    _check(asked, decision, case)
