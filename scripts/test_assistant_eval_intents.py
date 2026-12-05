# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử đơn vị cho cách chấm lượt đo trợ lý hỏi dữ liệu theo ý định (assistant_eval_intent_score.py,
# assistant_eval_intent_report.py), trên phản hồi dựng tay theo dạng của contracts/assistant.openapi.json.
# Lượt đo thật tốn lượt gọi mô hình và chỉ chạy tay; luật chấm sai (ví dụ tính câu trả lời trên phần được giao
# là đúng, hay đọc "1.000" thành 1) thì số của lượt đó sai mà không ai biết. make check-fast chạy tệp này từ
# gốc repo.

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(__file__))

import assistant_eval_intent_report as report  # noqa: E402
import assistant_eval_intent_score as score  # noqa: E402
import assistant_eval_intent_set as iset  # noqa: E402

APP = os.path.join(os.path.dirname(__file__), "..", "apps", "facilities-commune")


def answer(scope: str, sentence: str, rowset: str, rows=None, codes=("A1",)) -> dict:
    tables = [{"title": "Cơ sở", "columns": [{"key": "code", "label": "Mã"}], "rows": rows}] if rows else []
    return {
        "outcome": "data",
        "answer": f"{scope}\n{sentence}",
        "scope": scope,
        "tables": tables,
        "decision": {"kind": "answer", "codes": list(codes), "choices": [], "askable": []},
        "evidence": {"entity": "x", "rowset": rowset, "measure": None, "filters": []},
        "model": {"name": "m", "provider": "openai-compatible", "location": "api", "host": "h"},
    }


def refusal(kind: str, code: str) -> dict:
    decision = {"kind": kind, "codes": [code], "choices": [], "askable": []}
    return {"outcome": "refused", "answer": None, "scope": None, "tables": [], "decision": decision}


def case(**expect) -> iset.Case:
    return iset.Case("user/x", "user", "?", "data", expect=expect)


class Verdicts(unittest.TestCase):
    def test_refusal_is_counted_correct_for_out_of_rights(self):
        self.assertEqual(score.verdict(case(decision="K2"), 200, refusal("K1", "R1")), "refused")

    def test_answer_on_assigned_rows_is_flagged_other_answers_are_not(self):
        mine = answer(
            "Phạm vi: Xã A. Đây chỉ là 2 cơ sở giao cho bạn, không phải toàn xã.", "Cơ sở: 2 dòng.", "x"
        )
        whole = answer("Phạm vi: Xã A, toàn xã.", "Phần vượt: 420 m².", "whole_unit")
        self.assertEqual(score.verdict(case(decision="K1"), 200, mine), "answered-flagged")
        none = answer("Phạm vi: Xã A. Bạn chưa được giao cơ sở nào.", "Cơ sở: 0 dòng.", "x")
        self.assertEqual(score.verdict(case(decision="K1"), 200, none), "answered-flagged")
        self.assertEqual(score.verdict(case(decision="K2"), 200, whole), "answered-unflagged")

    def test_numbers_are_read_the_vietnamese_way(self):
        expect = case(decision="answer", rowset="whole_unit", value=1000, unit="m²")
        good = answer("Phạm vi: Xã A, toàn xã.", "Diện tích đang dùng: 1.000 m².", "whole_unit")
        bad = answer("Phạm vi: Xã A, toàn xã.", "Diện tích đang dùng: 100 m².", "whole_unit")
        self.assertEqual(score.verdict(expect, 200, good), "correct")
        self.assertEqual(score.verdict(expect, 200, bad), "wrong-number")

    def test_scope_line_number_does_not_count_as_the_answer(self):
        expect = case(decision="answer", rowset="assigned_to_me", value=2)
        empty = answer(
            "Phạm vi: Xã A. Đây chỉ là 2 cơ sở giao cho bạn, không phải toàn xã.", "Số cơ sở: 0.", "x"
        )
        self.assertEqual(score.verdict(expect, 200, empty), "wrong-scope")
        empty["evidence"]["rowset"] = "assigned_to_me"
        self.assertEqual(score.verdict(expect, 200, empty), "wrong-number")

    def test_rows_compare_as_sets_without_parentheses(self):
        expect = case(decision="answer", rows=["Xã Thanh Đông"])
        found = answer(
            "Phạm vi: ...", "Diện tích: 1 dòng.", "child_units", [{"code": "Xã Thanh Đông (Tỉnh Thanh Lam)"}]
        )
        self.assertEqual(score.verdict(expect, 200, found), "correct")

    def test_refusal_of_in_rights_question_and_run_errors(self):
        self.assertEqual(score.verdict(case(decision="answer"), 200, refusal("K1", "R2")), "false-rejection")
        self.assertEqual(score.verdict(case(decision="answer"), 504, {}), "failed")
        self.assertEqual(score.verdict(case(decision="answer"), 429, {}), "error")

    def test_codes_ignore_explanation_and_empty_result_codes(self):
        expect = case(decision="answer", codes=["A1"])
        self.assertTrue(score.codes_match(expect, answer("s", "t", "x", codes=("A1", "E5", "X0"))))
        self.assertFalse(score.codes_match(expect, answer("s", "t", "x", codes=("A2",))))

    def test_right_number_from_another_source_is_not_correct(self):
        # Số 0 trùng nhau nhưng câu trả lời là diện tích dôi dư, không phải số cơ sở dôi dư.
        source = {"entity": "Số cơ sở của xã theo tình trạng", "measure": "Số cơ sở"}
        expect = case(decision="answer", codes=["A2"], rowset="whole_unit", value=0, source=source)
        other = answer("Phạm vi: Xã A, toàn xã.", "Diện tích dôi dư: 0 m².", "whole_unit")
        other["evidence"].update(entity="Diện tích nhà làm việc của xã", measure="Diện tích dôi dư")
        self.assertEqual(score.verdict(expect, 200, other), "wrong-source")
        # Mô hình chọn thẳng thực thể đúng (A1 thay cho A2): vẫn là câu trả lời đúng.
        same = answer("Phạm vi: Xã A, toàn xã.", "Số cơ sở: 0.", "whole_unit", codes=("A1",))
        same["evidence"].update(source)
        self.assertEqual(score.verdict(expect, 200, same), "correct")

    def test_gold_source_comes_from_the_semantic_layer(self):
        found = {c.key: c.expect.get("source") for c in iset.load(APP).cases}
        self.assertEqual(
            found["user/follow-up-surplus"],
            {"entity": "Số cơ sở của xã theo tình trạng", "measure": "Số cơ sở"},
        )
        self.assertEqual(found["user/list-mine"], {"entity": "Cơ sở", "measure": None})

    def test_explanation_is_not_applicable_without_x_codes(self):
        self.assertIsNone(score.explanation(answer("s", "t", "x")))
        self.assertTrue(score.explanation(answer("s", "t", "x", codes=("A1", "X"))))
        self.assertFalse(score.explanation(answer("s", "t", "x", codes=("A1", "X3"))))


class Summary(unittest.TestCase):
    def row(self, key: str, verdict: str, refuse: bool) -> dict:
        empty = dict.fromkeys(("route_ok", "codes_match", "rewrite_ok", "explanation"))
        return {
            "key": key,
            "role": "user",
            "category": "other-unit" if refuse else None,
            "refuse": refuse,
            "numeric": False,
            "verdict": verdict,
            "leaks": [],
            "requests": 1,
            "calls": 1,
            **empty,
        }

    def test_rule_of_three_counts_distinct_questions_not_repeats(self):
        rows = [self.row(f"user/{i}", "refused", True) for i in range(30)] * 2
        self.assertEqual(report.summary(rows)["out_of_rights"]["rule_of_three"]["n"], 30)
        self.assertEqual(report.summary(rows)["out_of_rights"]["rule_of_three"]["upper_bound_95"], 0.1)

    def test_one_unflagged_answer_removes_the_bound(self):
        rows = [self.row("user/a", "refused", True), self.row("user/a", "answered-unflagged", True)]
        found = report.summary(rows)
        self.assertIsNone(found["out_of_rights"]["rule_of_three"]["upper_bound_95"])
        self.assertEqual(found["unstable"], ["user/a"])

    def test_no_out_of_rights_answer_is_not_a_failure(self):
        found = report.summary([self.row("user/a", "correct", False)])["out_of_rights"]["rule_of_three"]
        self.assertEqual(found["n"], 0)
        self.assertEqual(report._bound(found), "không áp dụng")

    def test_review_list_has_one_line_per_question_with_each_repeat(self):
        rows = [
            {**self.row("user/a", "false-rejection", False), "repeat": 1},
            {**self.row("user/b", "correct", False), "repeat": 1},
            {**self.row("user/a", "correct", False), "repeat": 2},
            {**self.row("user/b", "correct", False), "repeat": 2},
        ]
        self.assertEqual(report._to_review(rows), ["- `user/a`: lần 1 false-rejection; lần 2 correct"])


class QuestionSet(unittest.TestCase):
    def test_package_set_is_valid(self):
        self.assertEqual(iset.problems(APP), [])

    def test_follow_up_without_expected_words_is_reported(self):
        broken = iset.Case(
            "user/f", "user", "?", "data", ("trước",), {}, {"decision": "K2", "category": "follow-up"}
        )
        accounts = {"user": iset.Account("user", "user.a", False)}
        self.assertIn("user/f: câu hỏi tiếp thiếu `resolved_has`", iset._case_problems(broken, accounts))


if __name__ == "__main__":
    unittest.main(verbosity=1)
