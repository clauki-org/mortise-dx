# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử ngược của bộ kiểm độc lập (ADR 0088): cố ý làm hỏng từng mẫu của bộ sinh
# (scripts/model-templates.yaml) hay một bước của nó, sinh lại gói mẫu apps/equipment-register vào thư mục
# tạm, rồi đòi scripts/check-model-package.py báo đúng lỗi. Bộ kiểm qua mọi tệp thật mà không bắt được mẫu
# hỏng thì không ai biết nó đã bị nới lỏng. Kèm vài mô hình sai mà bộ sinh phải từ chối. make check-fast chạy
# tệp này từ gốc repo.

import copy
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import model_gen
import model_hasura
import model_validate
import yaml

PACKAGE = "apps/equipment-register"
CHECKER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-model-package.py")


def read_model() -> dict:
    with open(os.path.join(PACKAGE, "model.yaml"), encoding="utf-8") as file:
        return yaml.safe_load(file)


def check(templates: dict, edit=None) -> str:
    """Sinh gói mẫu bằng mẫu đã cho, áp edit lên các tệp, chạy bộ kiểm; trả lời báo lỗi ('' khi qua)."""
    files = model_gen.generate(read_model(), templates, "20261205140000")
    if edit:
        edit(files)
    with tempfile.TemporaryDirectory() as root:
        target = os.path.join(root, "equipment-register")
        shutil.copytree(PACKAGE, target, ignore=shutil.ignore_patterns("*.sql", "*.yaml"))
        shutil.copy(os.path.join(PACKAGE, "model.yaml"), target)
        for path, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(target, path)), exist_ok=True)
            with open(os.path.join(target, path), "w", encoding="utf-8") as file:
                file.write(text)
        # Lệnh và đường dẫn do chính bài kiểm dựng, không nhận từ ngoài.
        command = [sys.executable, CHECKER, target]
        result = subprocess.run(command, capture_output=True, text=True, check=False)  # noqa: S603
    return "" if result.returncode == 0 else result.stderr


def hasura_edit(change):
    """Sửa tệp quyền sinh ra như một lỗi của bộ sinh ở bước không đi qua mẫu."""

    def edit(files: dict) -> None:
        lines = files["hasura/tables.yaml"]
        entries = yaml.safe_load(lines)
        change({f"{e['table']['name']}": e for e in entries})
        files["hasura/tables.yaml"] = yaml.safe_dump(entries, sort_keys=False, allow_unicode=True)

    return edit


class BrokenTemplates(unittest.TestCase):
    def setUp(self):
        self.templates = model_gen.load_templates()
        self.permissions = self.templates["permissions"]
        self.sql = self.templates["sql"]

    def caught(self, expected: str, edit=None) -> None:
        report = check(self.templates, edit)
        self.assertIn(expected, report, f"bộ kiểm phải báo '{expected}'. Đang nhận:\n{report or 'qua'}")

    def test_templates_as_reviewed_pass(self):
        self.assertEqual(check(self.templates), "")

    def test_creator_not_set_from_token(self):
        del self.permissions["set"]["created_by"]
        self.caught("set phải đặt created_by: X-Hasura-User-Id")

    def test_creator_column_writable_by_client(self):
        columns = model_hasura.entity_columns
        widened = lambda entity: columns(entity) | {"insert": columns(entity)["insert"] + ["created_by"]}  # noqa: E731
        with mock.patch.object(model_hasura, "entity_columns", widened):
            self.caught("client ghi được created_by")

    def test_own_dropped_from_read(self):
        self.permissions["select"]["own"]["filter"] = "$TENANT"
        self.caught('bao_hong: quyền select của user: filter mất điều kiện "của tôi"')

    def test_own_dropped_on_child_through_parent(self):
        self.permissions["own_parent"] = {"$REL": {}}
        self.caught('sua_chua: quyền select của user: filter mất điều kiện "của tôi"')

    def test_own_dropped_from_update_check(self):
        self.permissions["update"]["own"]["check"] = "$TENANT"
        self.caught('bao_hong: quyền update của user: check mất điều kiện "của tôi"')

    def test_tenant_on_wrong_column(self):
        self.permissions["tenant"] = {"created_by": {"_eq": "X-Hasura-Tenant-Id"}}
        self.caught("filter không lọc tenant_id theo token")

    def test_single_column_foreign_key(self):
        self.sql["relation_key"] = (
            "FOREIGN KEY ({column}) REFERENCES {schema}.{target} (id) ON DELETE RESTRICT"
        )
        self.caught("khóa ngoại (phong_id) tới app_equipment_register.phong: thiếu tenant_id")

    def test_inline_foreign_key(self):
        self.sql["relation_column"] = "{column} uuid{nn} REFERENCES app_equipment_register.phong (id)"
        self.caught("khóa ngoại (phong_id) tới app_equipment_register.phong: thiếu tenant_id")

    def test_foreign_key_without_target_columns(self):
        self.sql["relation_key"] = "FOREIGN KEY ({column}) REFERENCES {schema}.{target}"
        self.caught("khóa ngoại (phong_id) tới app_equipment_register.phong: thiếu tenant_id")

    def test_inline_foreign_key_without_target_columns(self):
        self.sql["relation_column"] = "{column} uuid{nn} REFERENCES app_equipment_register.phong"
        self.caught("khóa ngoại (phong_id) tới app_equipment_register.phong: thiếu tenant_id")

    def test_foreign_key_dropped(self):
        self.sql["relation_key"] = "CHECK ({column} IS NOT NULL)"
        self.caught("thiet_bi: migration thiếu khóa ngoại (tenant_id, phong_id)")

    def test_relationship_without_tenant(self):
        self.permissions["relationship"]["using"]["manual_configuration"]["column_mapping"] = {
            "$COLUMN": "id"
        }
        self.caught("sua_chua: quan hệ bao_hong phải trỏ app_equipment_register.bao_hong")

    def test_all_columns_writable(self):
        def widen(entries):
            entries["phong"]["update_permissions"][0]["permission"]["columns"] = "*"

        self.caught("client ghi được created_by", hasura_edit(widen))

    def test_missing_audit(self):
        self.sql["attach"] = self.sql["attach"][1:]
        self.caught("bảng app_equipment_register.phong không gọi core.audit_attach")

    def test_missing_tenant_key(self):
        self.sql["keys"] = []
        self.caught("cần tenant_id text NOT NULL và UNIQUE (tenant_id, id)")

    def test_grant_in_migration(self):
        self.sql["schema"] += "\nGRANT USAGE ON SCHEMA {schema} TO PUBLIC;"
        self.caught("phần up có 'GRANT'")

    def test_drop_in_migration(self):
        self.sql["attach"] = self.sql["attach"] + [
            "DROP TRIGGER IF EXISTS row_version_updated_at ON {schema}.{table};"
        ]
        self.caught("phần up có 'DROP'")

    def test_measure_open_to_own_reader(self):
        add = {"role": "user", "permission": {"columns": ["tenant_id", "month", "value"], "filter": "x"}}
        self.caught(
            "bao_hong_theo_thang: user không đọc được mọi dòng",
            hasura_edit(lambda e: e["bao_hong_theo_thang"]["select_permissions"].append(add)),
        )

    def test_delete_by_user(self):
        add = {"role": "user", "permission": {"filter": {"tenant_id": {"_eq": "X-Hasura-Tenant-Id"}}}}
        self.caught(
            "phong: chỉ tenant_admin được xóa",
            hasura_edit(lambda e: e["phong"]["delete_permissions"].append(add)),
        )


class RejectedModels(unittest.TestCase):
    def rejected(self, change, expected: str) -> None:
        model = copy.deepcopy(read_model())
        change(model)
        found = model_validate.problems(model)
        self.assertTrue(any(expected in p for p in found), f"phải từ chối '{expected}'. Đang nhận: {found}")

    def test_write_wider_than_read(self):
        def change(model):
            model["entities"][0]["access"]["user"] = {"read": "own", "write": "unit"}

        self.rejected(change, "quyền ghi rộng hơn quyền đọc")

    def test_reserved_word(self):
        self.rejected(
            lambda m: m["entities"][0]["fields"].append({"id": "order", "label": "x", "type": "text"}),
            "từ khóa của PostgreSQL",
        )

    def test_system_column(self):
        self.rejected(
            lambda m: m["entities"][0]["fields"].append({"id": "created_by", "label": "x", "type": "text"}),
            "là cột hệ thống",
        )

    def test_relation_to_later_entity(self):
        self.rejected(lambda m: m["entities"].reverse(), "chưa khai ở trên")


if __name__ == "__main__":
    unittest.main(verbosity=1)
