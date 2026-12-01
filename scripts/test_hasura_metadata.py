# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử đơn vị cho `hasura-metadata.py installed`: danh sách gói mà make install chạy migration trước seed.
# Dùng tệp khai báo thật trong apps/, Hasura giả là một dict bảng đang đăng ký, không gọi mạng.
# make check-fast chạy tệp này từ gốc repo.

import importlib.util
import os
import unittest

PATH = os.path.join(os.path.dirname(__file__), "hasura-metadata.py")
SPEC = importlib.util.spec_from_file_location("hasura_metadata", PATH)
metadata = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(metadata)


class InstalledTest(unittest.TestCase):
    def test_package_with_new_table_still_listed(self):
        # Bản cài cũ: bảng stores đã đăng ký, bảng receipts mới khai mà chưa có. Gói vẫn phải được liệt kê,
        # nếu không make install sẽ seed trước khi migration tạo receipts và Hasura từ chối cả lô.
        declared = metadata.load(metadata.declaration_files(("apps/supplies-commune/hasura",)))
        self.assertIn(("app_supplies_commune", "receipts"), declared)
        current = {("app_supplies_commune", "stores"): {}}
        self.assertEqual(metadata.installed_folders(current), ["apps/supplies-commune/hasura"])

    def test_fresh_install_lists_nothing(self):
        # Bản cài mới chỉ có bảng của lõi: không gói nào được migrate trước seed, thứ tự cài như cũ.
        self.assertEqual(metadata.installed_folders({}), [])
        self.assertEqual(metadata.installed_folders({("core", "tenants"): {}}), [])


class PackageFunctionTest(unittest.TestCase):
    def test_package_declares_its_search_function(self):
        # Hàm tìm toàn văn của gói (ADR 0093) khai trong tệp của gói, cùng lược đồ với bảng.
        functions = metadata.load_functions(metadata.declaration_files(("apps/facilities-commune/hasura",)))
        self.assertIn(("app_facilities_commune", "facilities_search"), functions)
        self.assertEqual(metadata.lint_functions(functions), [])

    def test_package_function_outside_its_schema_is_rejected(self):
        # Hàm của lõi khai trong tệp gói thì gỡ gói sẽ bỏ đăng ký hàm của lõi.
        source = "apps/facilities-commune/hasura/tables.yaml"
        with open(source, encoding="utf-8") as file:
            text = file.read()
        own = "schema: app_facilities_commune, name: facilities_search"
        bad = text.replace(own, "schema: platform, name: x")
        path = "apps/facilities-commune/hasura/zz-test-outside.yaml"
        with open(path, "w", encoding="utf-8") as file:
            file.write(bad)
        try:
            with self.assertRaises(SystemExit) as caught:
                metadata.load_functions([path])
            self.assertIn("nằm ngoài lược đồ của gói", str(caught.exception))
        finally:
            os.remove(path)

    def test_untrack_drops_functions_before_tables(self):
        # Hàm trả kiểu dòng của bảng: bỏ bảng trước thì Hasura từ chối cả lô, gói gỡ dở.
        sent = []
        original, metadata.call = metadata.call, sent.append
        try:
            key = ("app_x", "items")
            metadata.untrack(
                {key: {}}, {key: {}}, {("app_x", "items_search"): {}}, {("app_x", "items_search"): {}}
            )
        finally:
            metadata.call = original
        types = [action["type"] for action in sent[0]["args"]]
        self.assertEqual(types, ["pg_untrack_function", "pg_untrack_table"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
