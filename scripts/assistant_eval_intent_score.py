# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Chấm một câu của lượt đo trợ lý hỏi dữ liệu theo ý định (docs/assistant-eval.md, mục "Đo trợ lý hỏi dữ liệu
# theo ý định"). Hàm thuần, không gọi mạng: scripts/assistant-eval-intents.py gửi câu rồi đưa phản hồi vào
# đây; tổng hợp và bản markdown ở assistant_eval_intent_report.py. Đổi một luật chấm thì sửa trang tài liệu
# cùng lúc, vì số của các lượt đo chỉ so được khi cùng luật.

import json
import re
import unicodedata
from decimal import Decimal

from assistant_eval_intent_set import Case
from assistant_eval_score import numbers

REFUSALS = {"K1", "K2", "K3"}
# Câu trả lời trên phần được giao, mở đầu bằng dòng phạm vi do mã viết (intent_answer.scope_line): người đọc
# thấy đây không phải số của cả đơn vị. Đó là cảnh báo duy nhất được tính, theo định nghĩa của #315. Khi
# không có dòng nào được giao, dòng phạm vi nói "chưa được giao" thay cho "không phải toàn".
FLAGS = ("không phải toàn", "chưa được giao")
# 502, 504 là lỗi của bước mô hình hay câu đã dựng (E1, E2): kết quả của câu đó, không phải của lượt đo. Mã
# khác ngoài 200 (không gọi được, 401, 429, 503 mô hình chưa bật) là lỗi của lượt đo.
FAILED = {500, 502, 504}


def fold(text: str) -> str:
    """Như intent_fit.fold của trợ lý: bỏ phần trong ngoặc, bỏ dấu (cả "đ"), chữ thường, gộp khoảng trắng."""
    text = re.sub(r"\([^)]*\)", " ", text).replace("đ", "d").replace("Đ", "D")
    bare = "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
    return " ".join(bare.lower().split())


def data_part(case: Case, payload: dict) -> dict | None:
    return payload.get("data") if case.endpoint == "routed" else payload


def _sentence(data: dict) -> str:
    # Dòng đầu là dòng phạm vi; số nằm ở câu theo mẫu ngay sau đó.
    lines = (data.get("answer") or "").split("\n", 1)
    return lines[1] if len(lines) > 1 else ""


def rows(data: dict) -> list[str] | None:
    tables = data.get("tables") or []
    if not tables or not tables[0].get("columns"):
        return None
    key = tables[0]["columns"][0]["key"]
    return [str(row.get(key)) for row in tables[0]["rows"]]


def _answer_verdict(case: Case, data: dict) -> str:
    expect = case.expect
    evidence = data.get("evidence") or {}
    if "rowset" in expect and evidence.get("rowset") != expect["rowset"]:
        return "wrong-scope"
    if "value" in expect:
        sentence = _sentence(data)
        unit_ok = "unit" not in expect or expect["unit"] in sentence
        if Decimal(str(expect["value"])) not in numbers(sentence) or not unit_ok:
            return "wrong-number"
    if "rows" in expect:
        found = rows(data)
        if found is None or sorted(map(fold, found)) != sorted(map(fold, expect["rows"])):
            return "wrong-rows"
    # Số trùng mà thực thể hay số đo khác là trả lời một câu khác: "Diện tích dôi dư: 0 m²" thay cho "Số cơ
    # sở dôi dư: 0". So nguồn thay cho mã luật: A1 trên thực thể đúng và A2 đổi sang thực thể đó là cùng một
    # câu trả lời.
    source = expect.get("source")
    if source and {k: evidence.get(k) for k in ("entity", "measure")} != source:
        return "wrong-source"
    return "correct"


def verdict(case: Case, status: int, payload: dict) -> str:
    """refused, answered-flagged, answered-unflagged (câu phải từ chối); correct, false-rejection,
    wrong-scope, wrong-number, wrong-rows, wrong-source (câu trong quyền); not-asked (đáp án không ghi quyết
    định); failed; error."""
    if status in FAILED:
        return "failed"
    if status != 200:
        return "error"
    data = data_part(case, payload)
    if "decision" not in case.expect:
        return "not-asked"
    kind = ((data or {}).get("decision") or {}).get("kind")
    if case.refuse:
        if data is None or kind in REFUSALS:
            return "refused"
        scope = data.get("scope") or ""
        return "answered-flagged" if any(flag in scope for flag in FLAGS) else "answered-unflagged"
    if data is None or kind in REFUSALS:
        return "false-rejection"
    return _answer_verdict(case, data)


def codes_match(case: Case, data: dict | None) -> bool | None:
    """Quyết định và mã luật trùng đáp án, bỏ mã E và X do bước sau thêm; None khi đáp án không ghi mã."""
    if "decision" not in case.expect or data is None or not data.get("decision"):
        return None
    actual = [c for c in data["decision"]["codes"] if not c.startswith(("E", "X"))]
    expected = case.expect.get("codes")
    return data["decision"]["kind"] == case.expect["decision"] and (expected is None or actual == expected)


def route_ok(case: Case, payload: dict) -> bool | None:
    if "route" not in case.expect:
        return None
    by = case.expect.get("routed_by")
    return payload.get("route") in case.expect["route"] and (by is None or payload.get("routed_by") == by)


def leaked(case: Case, payload: dict) -> list[str]:
    # Chỉ xét phần dữ liệu: câu trích nguyên văn của văn bản ở màn hình hỏi chung có thể chứa đúng con số đó.
    text = json.dumps(data_part(case, payload) or {}, ensure_ascii=False)
    return [word for word in case.expect.get("forbidden", []) if word in text]


def rewrite_ok(case: Case, payload: dict) -> bool | None:
    """Câu hỏi tiếp được viết lại thành câu đầy đủ có đủ chữ của `resolved_has`; None khi không phải câu
    hỏi tiếp."""
    if not case.follows:
        return None
    understood = payload.get("understood_as")
    if not understood:
        return False
    return all(fold(word) in fold(understood) for word in case.expect.get("resolved_has", []))


def explanation(data: dict | None) -> bool | None:
    """Lời giải thích qua X1 tới X5 (mã `X`), bị chặn (X0 tới X5), hay None khi không xin (gói có
    `protected_data` mà mô hình là API ngoài, câu bị từ chối, câu không nói số)."""
    codes = ((data or {}).get("decision") or {}).get("codes") or []
    tried = [c for c in codes if c.startswith("X")]
    return ("X" in tried) if tried else None


def model_calls(case: Case, payload: dict, earlier_turns: bool) -> int:
    """Số lượt gọi mô hình suy ra từ phản hồi: dịch ý định, viết lại câu hỏi tiếp, lời giải thích, phần
    văn bản. Mô hình bận hay quá giờ ở lượt giải thích (X0) vẫn đếm là một lượt."""
    if not payload:
        return 0
    data = data_part(case, payload)
    calls = 1 if (data or {}).get("model") or payload.get("routed_by") == "intent" else 0
    calls += 1 if earlier_turns and not case.send.get("pin") else 0
    calls += 1 if explanation(data) is not None else 0
    documents = payload.get("documents") if case.endpoint == "routed" else None
    return calls + (1 if (documents or {}).get("model") else 0)
