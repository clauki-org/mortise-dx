# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử đơn vị cho scripts/check-search.py (ADR 0093): tìm toàn văn của hai gói thật qua, và mỗi bản sửa
# sai của danh mục cơ sở hay quyền, hàm, migration của gói xã bị từ chối đúng luật. Thiếu các ca sai, một luật
# bị nới (ví dụ để vai trò tìm trong cột mình không đọc được) vẫn qua mọi tệp thật mà không ai biết. make
# check-fast chạy tệp này từ gốc repo.

import copy
import importlib.util
import os
import tempfile
import unittest

import yaml

HERE = os.path.dirname(__file__)
SPEC = importlib.util.spec_from_file_location("check_search", os.path.join(HERE, "check-search.py"))
check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check)

ROOT = os.path.join(HERE, "..", "apps", "facilities-commune")
SOURCE = "app_facilities_commune_facilities"


def read(path: str):
    with open(os.path.join(ROOT, path), encoding="utf-8") as file:
        return yaml.safe_load(file)


CONFIG = read("catalog/facilities.yaml")
HASURA = [os.path.join(ROOT, "hasura", "tables.yaml")]
CONTEXT = {
    "schema": "app_facilities_commune",
    "tables": check.tables_of(HASURA),
    "functions": check.declared_functions(HASURA),
    "attached": {SOURCE: ["code", "name", "address"]},
}


class SearchTest(unittest.TestCase):
    def problems(self, change_config=None, change_context=None) -> list[str]:
        config, context = copy.deepcopy(CONFIG), copy.deepcopy(CONTEXT)
        if change_config:
            change_config(config)
        if change_context:
            change_context(context)
        return check.config_problems(config, context)

    def test_real_packages_pass(self):
        for name in ("facilities-commune", "bulletin"):
            directory = os.path.join(HERE, "..", "apps", name)
            app = check.read_yaml(os.path.join(directory, "app.yaml"))
            self.assertEqual(check.problems(app, directory, directory), [], name)

    def test_role_without_column_is_rejected(self):
        def hide_address(context):
            table = context["tables"][SOURCE]
            rule = next(r for r in table["select_permissions"] if r["role"] == "manager")
            rule["permission"] = {**rule["permission"], "columns": ["id", "tenant_id", "code", "name"]}

        found = self.problems(change_context=hide_address)
        self.assertEqual(len(found), 1)
        self.assertIn("vai trò 'manager'", found[0])
        self.assertIn("address", found[0])

    def test_columns_must_match_migration(self):
        found = self.problems(lambda c: c["global_search"].update(columns=["code", "name"]))
        self.assertEqual(len(found), 1)
        self.assertIn("khác cột migration", found[0])

    def test_missing_attach_is_rejected(self):
        found = self.problems(change_context=lambda c: c["attached"].clear())
        self.assertIn("platform.search_attach", found[0])

    def test_function_needs_session(self):
        def no_session(context):
            context["functions"][f"{SOURCE}_search"] = {"function": {}, "configuration": {}}

        self.assertIn("session_argument", self.problems(change_context=no_session)[0])
        found = self.problems(change_context=lambda c: c["functions"].clear())
        self.assertIn("chưa đăng ký hàm app_facilities_commune.facilities_search", found[0])

    def test_column_must_be_plain_field(self):
        found = self.problems(lambda c: c["global_search"].update(subtitle="summary"))
        self.assertTrue(any("'summary' không phải cột" in e for e in found))

    def test_source_must_be_package_table(self):
        found = self.problems(lambda c: c.update(source="core_tenants"))
        self.assertEqual(
            found,
            [
                "global_search: source 'core_tenants' không phải bảng của gói trong hasura/ "
                "(lược đồ app_facilities_commune)"
            ],
        )

    def test_no_global_search_is_fine(self):
        self.assertEqual(self.problems(lambda c: c.pop("global_search")), [])

    def test_attached_columns_last_up_wins(self):
        with tempfile.TemporaryDirectory() as folder:
            first, second = os.path.join(folder, "1_a.sql"), os.path.join(folder, "2_b.sql")
            with open(first, "w", encoding="utf-8") as file:
                file.write("-- migrate:up\nSELECT platform.search_attach('s.t', ARRAY['a']);\n")
            with open(second, "w", encoding="utf-8") as file:
                file.write(
                    "-- migrate:up\nSELECT platform.search_attach('s.t'::regclass, ARRAY['a', 'b']);\n"
                    "-- migrate:down\nSELECT platform.search_attach('s.t', ARRAY['a']);\n"
                )
            self.assertEqual(check.attached_columns([second, first]), {"s_t": ["a", "b"]})


if __name__ == "__main__":
    unittest.main(verbosity=1)
