# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Lời giải thích sau câu trả lời theo ý định (ADR 0100) qua route, với mô hình giả và Hasura giả: mô hình chỉ
# nhận điều câu trả lời đã hiện, không nhận dòng Hasura trả; đoạn trượt luật, mô hình lỗi hay trả sai dạng thì
# câu trả lời giữ câu theo mẫu và chỉ thêm mã; gói giữ dữ liệu cần bảo vệ không gửi gì ra API ngoài.

import json
from dataclasses import replace

import pytest

from app import explain, semantic_layer
from app.errors import Denied
from app.model import TOO_SLOW
from tests.intent_cases import intent
from tests.test_intent_routes import REQUEST, SURPLUS, ask, setup  # noqa: F401

ROWS = [{"tenant_id": "xa-a", "facility_count": 2}]
TEMPLATED = "Phạm vi: Xã Thanh Đông, toàn xã.\nSố cơ sở (Tình trạng: Dôi dư): 2."
GOOD = "Con số 2 đếm mọi cơ sở dôi dư của Xã Thanh Đông."


@pytest.fixture
def explaining(monkeypatch, setup):  # noqa: F811
    monkeypatch.setattr(explain, "settings", replace(explain.settings, explain=True))
    return setup


def test_grounded_explanation_is_attached(explaining):
    fake, _, logged = explaining(SURPLUS, {"text": GOOD}, rows=ROWS)
    result = ask()
    assert result["answer"] == TEMPLATED
    assert result["explanation"] == {"text": GOOD, "numbers": ["2"], "names": ["Xã Thanh Đông"]}
    assert result["decision"]["codes"] == ["A2", "X"]
    assert logged[0]["progress"].codes == ["A2", "X"]
    prompt = json.dumps(fake.calls[1]["messages"], ensure_ascii=False)
    # Dòng Hasura trả có cột phạm vi; mô hình chỉ thấy câu trả lời đã hiện.
    assert "xa-a" not in prompt and "tenant_id" not in prompt and "facility_count" not in prompt
    assert TEMPLATED.splitlines()[1] in prompt
    assert fake.calls[1]["schema"] == explain.SCHEMA


@pytest.mark.parametrize(
    ("reply", "code"),
    [
        ({"text": "Xã có 5 cơ sở dôi dư."}, "X1"),
        ({"text": "Xã Thanh Tây cũng có 2 cơ sở dôi dư."}, "X3"),
        ({"text": "Hãy bấm vào số 2 để xem."}, "X5"),
        ("không phải JSON", "X0"),
        ({"other": GOOD}, "X0"),
        (Denied(504, TOO_SLOW), "X0"),
    ],
)
def test_failed_explanation_is_dropped_and_coded(explaining, reply, code):
    _, _, logged = explaining(SURPLUS, reply, rows=ROWS)
    result = ask()
    assert (result["status"], result["outcome"], result["answer"]) == (200, "data", TEMPLATED)
    assert result["explanation"] is None
    assert result["decision"]["codes"] == ["A2", code]
    assert logged[0]["progress"].codes == ["A2", code]


def test_too_little_time_left_skips_the_call(explaining, monkeypatch):
    monkeypatch.setattr(explain, "MIN_SECONDS", 1e9)
    fake, _, _ = explaining(SURPLUS, rows=ROWS)
    result = ask()
    assert len(fake.calls) == 1 and result["decision"]["codes"] == ["A2", "X0"]


def test_protected_package_sends_nothing_to_external_model(explaining, monkeypatch):
    settings = replace(explain.settings, explain=True, llm_provider="openai-compatible")
    monkeypatch.setattr(explain, "settings", settings)
    fake, _, _ = explaining(SURPLUS, rows=ROWS)
    result = ask()
    assert len(fake.calls) == 1
    assert result["explanation"] is None and result["decision"]["codes"] == ["A2"]


def test_setting_off_skips_explanation(setup):  # noqa: F811
    fake, _, _ = setup(SURPLUS, rows=ROWS)
    result = ask()
    assert len(fake.calls) == 1 and result["explanation"] is None


def test_refusal_gets_no_explanation(explaining):
    fake, _, _ = explaining(intent(entity="facilities", form="list", rowset="whole_unit"), rows=ROWS)
    result = ask({**REQUEST, "question": "Liệt kê tất cả cơ sở của xã"})
    assert result["outcome"] == "refused" and len(fake.calls) == 1 and result["explanation"] is None


def test_protected_flag_is_read_and_missing_flag_counts_as_protected():
    layer = {"entities": []}
    found = semantic_layer.packages(
        [{"app": "a", "layer": layer, "protected_data": False}, {"app": "b", "layer": layer}]
    )
    assert (found["a"].protected_data, found["b"].protected_data) == (False, True)
