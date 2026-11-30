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


if __name__ == "__main__":
    unittest.main(verbosity=1)
