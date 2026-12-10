# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử đơn vị cho scripts/check-personal-data.py (ADR 0094): gói thật qua, và mỗi bản sửa làm lộ số
# điện thoại người liên hệ của gói xã cho vai trò user (quyền đọc, view, danh mục, tìm kiếm chung, lớp ngữ
# nghĩa, cấu hình thành phần khác) bị từ chối. Thiếu các ca sai, một luật bị nới vẫn qua mọi tệp thật mà
# không ai biết. Kèm kiểm computed field của scripts/hasura-metadata.py: thêm trước quyền, quyền nhắc nó so
# khớp không lệch giả.
# make check-fast chạy tệp này từ gốc repo.

import copy
import importlib.util
import os
import tempfile
import unittest

import yaml

HERE = os.path.dirname(__file__)


def module(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


check = module("check_personal_data", "check-personal-data.py")
metadata = module("hasura_metadata", "hasura-metadata.py")

ROOT = os.path.join(HERE, "..", "apps", "facilities-commune")
SOURCE = "app_facilities_commune_facilities"


def read(path: str):
    with open(os.path.join(ROOT, path), encoding="utf-8") as file:
        return yaml.safe_load(file)


APP = read("app.yaml")
TABLES = check.tables_of([os.path.join(ROOT, "hasura", "tables.yaml")])
PROTECTED = check.declarations(APP)
CATALOG = read("catalog/facilities.yaml")
SEMANTICS = read("assistant/semantics.yaml")


def role_rule(tables: dict, role: str) -> dict:
    return next(r for r in tables[SOURCE]["select_permissions"] if r["role"] == role)["permission"]


class RealPackagesTest(unittest.TestCase):
    def test_every_package_passes(self):
        for name in sorted(os.listdir(os.path.join(HERE, "..", "apps"))):
            directory = os.path.join(HERE, "..", "apps", name)
            # apps/ còn có README.md: chỉ thư mục mới là gói.
            if not os.path.isdir(directory):
                continue
            app = check.read_yaml(os.path.join(directory, "app.yaml"))
            self.assertEqual(check.problems(app, directory, directory), [], name)

    def test_facilities_declares_contact_phone(self):
        self.assertEqual([i["column"] for i in PROTECTED[SOURCE]], ["contact_phone"])


class HasuraTest(unittest.TestCase):
    def problems(self, change) -> list[str]:
        tables = copy.deepcopy(TABLES)
        change(tables)
        return check.hasura_problems(SOURCE, PROTECTED[SOURCE], tables)

    def test_raw_column_for_user_is_rejected(self):
        found = self.problems(lambda t: role_rule(t, "user")["columns"].append("contact_phone"))
        self.assertEqual(len(found), 1)
        self.assertIn("vai trò 'user' đọc được cột dữ liệu cá nhân 'contact_phone'", found[0])

    def test_star_columns_for_user_is_rejected(self):
        found = self.problems(lambda t: role_rule(t, "user").update(columns="*"))
        self.assertIn("columns *", found[0])

    def test_role_without_masked_field_is_rejected(self):
        found = self.problems(lambda t: role_rule(t, "manager").pop("computed_fields"))
        self.assertEqual(
            found, [f"{SOURCE}: quyền đọc của vai trò 'manager' thiếu computed_fields [contact_phone_masked]"]
        )

    def test_missing_computed_field_is_rejected(self):
        found = self.problems(lambda t: t[SOURCE].pop("computed_fields"))
        self.assertIn("thiếu computed field 'contact_phone_masked'", found[0])

    def test_undeclared_table_is_rejected(self):
        found = self.problems(lambda t: t.pop(SOURCE))
        self.assertIn("không đăng ký bảng này", found[0])


class CatalogTest(unittest.TestCase):
    def problems(self, change) -> list[str]:
        config = copy.deepcopy(CATALOG)
        change(config)
        return check.node_problems(config, TABLES, PROTECTED, "c")

    def phone(self, config: dict) -> dict:
        return next(f for f in config["fields"] if f["name"] == "contact_phone")

    def test_field_without_masked_is_rejected(self):
        found = self.problems(lambda c: self.phone(c).pop("masked"))
        self.assertIn("trường 'contact_phone' là dữ liệu cá nhân", found[0])

    def test_masked_roles_must_match_app(self):
        found = self.problems(lambda c: self.phone(c)["masked"].update(roles=["manager", "user"]))
        self.assertIn("theo app.yaml", found[0])

    def test_search_filter_sort_title_are_rejected(self):
        changes = [
            lambda c: c["list"]["search"].append("contact_phone"),
            lambda c: c["list"].update(sort={"field": "contact_phone"}),
            lambda c: c["detail"].update(title="contact_phone"),
            lambda c: c["global_search"].update(subtitle="contact_phone"),
            lambda c: c["calendar"].update(title="contact_phone"),
            lambda c: c["detail"]["actions"][0]["variables"].update(phone="contact_phone"),
            lambda c: c["presets"]["missing-address"].update(where={"contact_phone": {"_is_null": True}}),
        ]
        for change in changes:
            found = self.problems(change)
            self.assertEqual(len(found), 1, found)
            self.assertIn("nhắc cột dữ liệu cá nhân 'contact_phone'", found[0])

    def test_edit_form_of_masked_role_is_rejected(self):
        field = {"name": "contact_phone", "label": "SĐT", "type": "string"}
        found = self.problems(lambda c: c["detail"]["edit"]["form"]["fields"].append(field))
        self.assertIn("detail.edit.form.fields", found[0])

    def test_edit_form_of_raw_role_is_fine(self):
        def admin_form(config):
            form = config["detail"]["edit"]["form"]
            form["role"] = "tenant_admin"
            form["fields"].append({"name": "contact_phone", "label": "SĐT", "type": "string"})

        self.assertEqual(self.problems(admin_form), [])

    def test_edit_form_listing_a_masked_role_is_rejected(self):
        # Biểu mẫu chạy bằng bất kỳ vai trò nào trong danh sách: user chỉ đọc bản che nên vẫn ghi đè bản gốc.
        def listed_form(config):
            form = config["detail"]["edit"]["form"]
            form["role"] = ["tenant_admin", "user"]
            form["fields"].append({"name": "contact_phone", "label": "SĐT", "type": "string"})

        found = self.problems(listed_form)
        self.assertIn("detail.edit.form.fields", found[0])

    def test_field_through_relation_is_rejected(self):
        # Tòa nhà đọc cơ sở qua quan hệ facility: cột che không có bản che qua đường đó.
        def through(config):
            config["detail"]["children"][0]["fields"].append(
                {"name": "facility.contact_phone", "label": "SĐT"}
            )

        found = self.problems(through)
        self.assertIn("qua quan hệ", found[0])


class OtherReadersTest(unittest.TestCase):
    def test_semantics_column_for_user_is_rejected(self):
        semantics = copy.deepcopy(SEMANTICS)
        semantics["entities"][0]["columns"].append({"name": "contact_phone", "label": "SĐT"})
        found = check.semantics_problems(semantics, TABLES, PROTECTED)
        self.assertEqual(len(found), 1)
        self.assertIn("['user']", found[0])

    def test_semantics_for_raw_roles_only_is_fine(self):
        semantics = copy.deepcopy(SEMANTICS)
        entity = semantics["entities"][0]
        entity["rowsets"] = {"manager": "whole_unit"}
        entity["columns"].append({"name": "contact_phone", "label": "SĐT"})
        self.assertEqual(check.semantics_problems(semantics, TABLES, PROTECTED), [])

    def test_assistant_config_is_rejected(self):
        config = read("assistant/ask.yaml")
        config["data"]["sources"][1]["columns"].append({"name": "contact_phone", "label": "SĐT"})
        found = check.other_problems(config, PROTECTED)
        self.assertEqual(len(found), 1)

    def test_view_and_search_index_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "1_x.sql")
            with open(path, "w", encoding="utf-8") as file:
                file.write(
                    "-- migrate:up\nCREATE VIEW app_facilities_commune.phones AS\n"
                    "SELECT id, contact_phone FROM app_facilities_commune.facilities;\n"
                    "SELECT platform.search_attach('app_facilities_commune.facilities',"
                    " ARRAY['code', 'contact_phone']);\n"
                    "-- migrate:down\nCREATE VIEW app_facilities_commune.old AS"
                    " SELECT contact_phone FROM x;\n"
                )
            found = check.view_problems([path], "app_facilities_commune", PROTECTED)
        self.assertEqual(len(found), 2, found)
        self.assertIn("view app_facilities_commune.phones", found[0])
        self.assertIn("search_attach", found[1])


class ComputedFieldMetadataTest(unittest.TestCase):
    KEY = ("app_facilities_commune", "facilities")

    def test_plan_adds_field_before_permissions(self):
        declared = {self.KEY: metadata.load([os.path.join(ROOT, "hasura", "tables.yaml")])[self.KEY]}
        actions, drift = metadata.plan(declared, {self.KEY: {"table": declared[self.KEY]["table"]}})
        types = [a["type"] for a in actions]
        self.assertLess(types.index("pg_add_computed_field"), types.index("pg_create_select_permission"))
        self.assertIn(
            "app_facilities_commune.facilities: computed field contact_phone_masked khác khai báo", drift
        )

    def test_matching_metadata_has_no_drift(self):
        declared = {self.KEY: metadata.load([os.path.join(ROOT, "hasura", "tables.yaml")])[self.KEY]}
        current = copy.deepcopy(declared)
        # Hasura xuất danh sách theo thứ tự của nó và kèm khóa null; không được tính là lệch.
        for rule in current[self.KEY]["select_permissions"]:
            rule["permission"]["computed_fields"] = list(reversed(rule["permission"]["computed_fields"]))
        current[self.KEY]["computed_fields"][0]["comment"] = None
        actions, drift = metadata.plan(declared, current)
        self.assertEqual([d for d in drift if "facilities:" in d], [])

    def test_field_outside_package_schema_is_rejected(self):
        source = os.path.join(ROOT, "hasura", "tables.yaml")
        with open(source, encoding="utf-8") as file:
            text = file.read()
        bad = text.replace("function: { schema: app_facilities_commune,", "function: { schema: platform,")
        # Lược đồ của gói đọc theo đường dẫn tương đối apps/<gói>/, như make check-fast gọi từ gốc repo.
        path = os.path.relpath(os.path.join(ROOT, "hasura", "zz-test-computed.yaml"))
        with open(path, "w", encoding="utf-8") as file:
            file.write(bad)
        try:
            with self.assertRaises(SystemExit) as caught:
                metadata.load([path])
            self.assertIn("ngoài lược đồ của gói", str(caught.exception))
        finally:
            os.remove(path)


if __name__ == "__main__":
    unittest.main(verbosity=1)
