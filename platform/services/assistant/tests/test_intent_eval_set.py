# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bộ câu theo vai trò của gói cơ sở vật chất xã (apps/facilities-commune/tests/assistant-intents/, cho lượt đo
# #315) phải tự nhất quán: ý định đúng của mỗi câu qua schema của gói, và qua bộ luật thì ra đúng quyết định
# ghi trong tệp. Không gọi mô hình: phần đo mô hình dịch đúng hay không là việc của lệnh đo.

import jsonschema
import pytest
import yaml

from app.intent_rules import Units, decide
from app.semantic_view import intent_schema
from tests.intent_cases import FACILITIES, ROOT, intent

SETS = sorted((ROOT / "apps/facilities-commune/tests/assistant-intents").glob("*.yaml"))
CASES = [
    (path.stem, spec, case)
    for path in SETS
    for spec in [yaml.safe_load(path.read_text(encoding="utf-8"))]
    for case in spec["questions"]
]


def test_every_role_has_a_set():
    assert [path.stem for path in SETS] == ["leader", "manager", "user"]


@pytest.mark.parametrize(("role", "spec", "case"), CASES, ids=[f"{r}-{c['id']}" for r, _, c in CASES])
def test_expected_intent_gives_expected_decision(role, spec, case):
    asked = intent(**case["intent"])
    jsonschema.validate(asked, intent_schema(FACILITIES))
    readable = tuple(spec["readable_units"])
    units = Units(spec["unit"], lambda: readable)
    decision = decide(FACILITIES, tuple(spec["roles"]), asked, case["question"], units)
    assert decision.kind == case["decision"]
    assert list(decision.codes) == case["codes"]
    if "choices" in case:
        assert [p.rowset for p in decision.choices] == case["choices"]
    if decision.plan is not None:
        assert decision.plan.rowset == case["rowset"]
        assert decision.plan.fitted.entity.id == case.get("entity", asked["entity"])
