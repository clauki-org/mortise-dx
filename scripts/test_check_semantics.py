# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử đơn vị cho scripts/check-semantics.py (ADR 0084): lớp ngữ nghĩa của hai gói thật qua, và mỗi bản
# sửa sai của lớp ngữ nghĩa gói xã bị từ chối đúng luật, đối chiếu với quyền Hasura thật của gói. Thiếu các ca
# sai, một luật bị nới vẫn qua mọi tệp thật mà không ai biết. make check-fast chạy tệp này từ gốc repo.

import copy
import importlib.util
import os
import unittest

import yaml

HERE = os.path.dirname(__file__)
SPEC = importlib.util.spec_from_file_location("check_semantics", os.path.join(HERE, "check-semantics.py"))
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)


def package(name: str) -> tuple[dict, dict]:
    root = os.path.join(HERE, "..", "apps", name)
    with open(os.path.join(root, "assistant", "semantics.yaml"), encoding="utf-8") as file:
        layer = yaml.safe_load(file)
    return layer, check.tables_of([os.path.join(root, "hasura", "tables.yaml")])


LAYER, TABLES = package("facilities-commune")


def entity(layer: dict, entity_id: str) -> dict:
    return next(e for e in layer["entities"] if e["id"] == entity_id)


class SemanticsTest(unittest.TestCase):
    def problems(self, change) -> list[str]:
        layer = copy.deepcopy(LAYER)
        change(layer)
        return check.problems(layer, TABLES)

    def assert_one(self, change, expected: str) -> None:
        found = self.problems(change)
        self.assertEqual(len(found), 1, found)
        self.assertIn(expected, found[0])

    def test_real_packages_pass(self):
        for name in ("facilities-commune", "supplies-commune"):
            self.assertEqual(check.problems(*package(name)), [], name)

    def test_whole_unit_for_role_reading_assigned_rows(self):
        # Ví dụ của issue: user chỉ đọc cơ sở được giao, nên không được khai "cả đơn vị".
        def change(layer):
            entity(layer, "facilities")["rowsets"]["user"] = "whole_unit"

        self.assert_one(change, "vai trò 'user' khai 'whole_unit' trên 'app_facilities_commune_facilities'")

    def test_assigned_for_role_reading_whole_unit(self):
        def change(layer):
            entity(layer, "facilities")["rowsets"]["manager"] = "assigned_to_me"

        self.assert_one(change, "quyền cho đọc mọi dòng của đơn vị; khai whole_unit")

    def test_whole_unit_on_rollup_view(self):
        # View tổng hợp của tỉnh lọc parent_tenant_id: dòng của xã con, không phải của đơn vị người hỏi.
        def change(layer):
            entity(layer, "child-units-area")["rowsets"]["rollup_reader"] = "whole_unit"

        self.assert_one(
            change, "tập dòng 'whole_unit' cần scope_column 'tenant_id', không phải 'parent_tenant_id'"
        )

    def test_tenant_only_on_another_column(self):
        # Quyền chỉ lọc theo tenant nhưng trên reader_tenant_id: dòng đơn vị khác chia sẻ, không phải của đơn
        # vị mình.
        def change(layer):
            layer["entities"].append(
                {
                    "id": "board",
                    "label": "Tin",
                    "source": "app_facilities_commune_notice_board",
                    "scope_column": "tenant_id",
                    "rowsets": {"user": "whole_unit"},
                    "measures": [{"id": "notice-count", "label": "Số tin", "kind": "rows"}],
                }
            )

        self.assert_one(change, "cần quyền chỉ lọc cột 'tenant_id' theo tenant trong token")

    def test_role_without_permission(self):
        def change(layer):
            entity(layer, "facilities")["rowsets"]["rollup_reader"] = "child_units"

        found = self.problems(change)
        self.assertIn("vai trò 'rollup_reader' không đọc được 'app_facilities_commune_facilities'", found[0])

    def test_unreadable_column(self):
        def change(layer):
            entity(layer, "facilities")["columns"].append({"name": "secret", "label": "Bí mật"})

        found = self.problems(change)
        self.assertEqual(len(found), 3, found)
        self.assertIn("vai trò 'user' không đọc được cột 'secret'", found[0])

    def test_join_to_table_with_assigned_rows(self):
        # Tòa nhà chỉ đọc theo cơ sở được giao với user: ghép qua quan hệ sẽ đổi nghĩa (ADR 0072).
        def change(layer):
            layer["entities"].append(
                {
                    "id": "buildings",
                    "label": "Tòa nhà",
                    "source": "app_facilities_commune_buildings",
                    "scope_column": "tenant_id",
                    "rowsets": {"manager": "whole_unit"},
                    "measures": [{"id": "building-count", "label": "Số tòa", "kind": "rows"}],
                }
            )
            entity(layer, "facilities")["joins"].append({"relation": "buildings", "entity": "buildings"})

        self.assert_one(change, "joins 'buildings': vai trò 'user' không thấy mọi dòng của đơn vị")

    def test_join_relation_missing(self):
        def change(layer):
            entity(layer, "facilities")["joins"][0]["relation"] = "nowhere"

        self.assert_one(change, "quan hệ 'nowhere' không có trong quyền Hasura")

    def test_dimension_via_unknown_join(self):
        def change(layer):
            entity(layer, "facilities")["dimensions"].append(
                {"id": "excess", "label": "Vượt", "column": "excess_m2", "via": "nowhere"}
            )

        self.assert_one(change, "via 'nowhere' không phải quan hệ hợp lệ trong joins")

    def test_shared_measure_with_other_label(self):
        def change(layer):
            entity(layer, "child-units-area")["measures"][0]["unit"] = "ha"

        self.assert_one(change, "số đo 'allowed' khác nhãn hay đơn vị")

    def test_min_group_size_without_count_column(self):
        def change(layer):
            entity(layer, "facility-status")["min_group_size"] = 3

        self.assert_one(change, "min_group_size cần ít nhất một số đo có count_column")

    def test_duplicate_entity(self):
        def change(layer):
            layer["entities"].append(copy.deepcopy(entity(layer, "area")))

        found = self.problems(change)
        self.assertIn("mã thực thể 'area' bị trùng", found[0])

    def test_or_in_filter_is_unclassifiable(self):
        tables = copy.deepcopy(TABLES)
        rule = tables["app_facilities_commune_facilities"]["select_permissions"][0]["permission"]
        rule["filter"] = {"_or": [rule["filter"], {"status": {"_eq": "in_use"}}]}
        found = check.problems(copy.deepcopy(LAYER), tables)
        self.assertEqual(len(found), 1, found)
        self.assertIn("quyền có _or hay _not", found[0])

    def test_user_condition_must_be_equality(self):
        tables = copy.deepcopy(TABLES)
        rule = tables["app_facilities_commune_facilities"]["select_permissions"][0]["permission"]
        rule["filter"]["_and"][1] = {"assignments": {"user_id": {"_neq": "X-Hasura-User-Id"}}}
        found = check.problems(copy.deepcopy(LAYER), tables)
        self.assertEqual(len(found), 1, found)
        self.assertIn("có điều kiện theo người dùng trong token", found[0])


if __name__ == "__main__":
    unittest.main(verbosity=1)
