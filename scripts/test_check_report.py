# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử đơn vị cho scripts/check-report-config.py (ADR 0103): mẫu báo cáo thật của gói xã qua, và
# mỗi bản sửa sai bị từ chối đúng luật: chỗ điền nhắc nguồn chưa khai, cột nguồn không đọc, nguồn
# nhiều dòng; bảng trỏ tới nguồn một dòng; nguồn đọc cột ngoài quyền của vai trò. Thiếu các ca sai,
# một luật bị nới vẫn qua mẫu thật mà không ai biết. make check-fast chạy tệp này từ gốc repo.

import copy
import importlib.util
import os
import unittest

import yaml

HERE = os.path.dirname(__file__)
SPEC = importlib.util.spec_from_file_location("check_report", os.path.join(HERE, "check-report-config.py"))
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)

ROOT = os.path.join(HERE, "..", "apps", "facilities-commune")
with open(os.path.join(ROOT, "reports", "area-review.yaml"), encoding="utf-8") as file:
    REPORT = yaml.safe_load(file)
TABLES = check.tables_of([os.path.join(ROOT, "hasura", "tables.yaml")])


class ReportCheckTest(unittest.TestCase):
    def problems(self, change) -> list[str]:
        report = copy.deepcopy(REPORT)
        change(report)
        return check.report_problems(report, TABLES)

    def test_real_template_passes(self):
        self.assertEqual(check.report_problems(REPORT, TABLES), [])

    def test_placeholder_with_unknown_source(self):
        def change(report):
            report["body"][1]["paragraph"] = "Diện tích {totals.allowed_m2} m²."

        self.assertEqual(
            self.problems(change),
            ["đoạn 2: chỗ điền '{totals.allowed_m2}' nhắc nguồn 'totals' chưa khai ở sources"],
        )

    def test_placeholder_with_unread_column(self):
        def change(report):
            report["body"][1]["paragraph"] = "Phần trăm {summary.in_use_percent}."

        self.assertEqual(
            self.problems(change),
            [
                "đoạn 2: chỗ điền '{summary.in_use_percent}' nhắc cột 'in_use_percent' "
                "mà nguồn 'summary' không đọc"
            ],
        )

    def test_placeholder_on_many_rows_source(self):
        def change(report):
            report["body"][1]["paragraph"] = "Cơ sở {facilities.name}."

        self.assertIn("cần nguồn một dòng", self.problems(change)[0])

    def test_stray_brace(self):
        def change(report):
            report["body"][1]["paragraph"] = "Diện tích {summary.allowed_m2} m² {"

        self.assertEqual(self.problems(change), ["đoạn 2: có dấu ngoặc nhọn ngoài chỗ điền {nguồn.cột}"])

    def test_table_on_one_row_source(self):
        def change(report):
            report["body"][5]["table"]["source"] = "summary"

        self.assertIn("bảng cần nguồn nhiều dòng", self.problems(change)[0])

    def test_column_outside_role(self):
        def change(report):
            report["sources"][1]["fields"].append("contact_phone")

        self.assertEqual(
            self.problems(change),
            [
                "nguồn 'facilities': vai trò 'user' không đọc được cột 'contact_phone' của "
                "'app_facilities_commune_facilities'"
            ],
        )


if __name__ == "__main__":
    unittest.main()
