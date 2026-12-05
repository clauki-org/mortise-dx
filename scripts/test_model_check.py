# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử ngược của bộ kiểm độc lập (ADR 0088): cố ý làm hỏng từng mẫu của bộ sinh
# (scripts/model-templates.yaml) hay một bước của nó, sinh lại gói mẫu apps/equipment-register vào thư mục
# tạm, rồi đòi scripts/check-model-package.py báo đúng lỗi. Bộ kiểm qua mọi tệp thật mà không bắt được mẫu
# hỏng thì không ai biết nó đã bị nới lỏng. Kèm vài mô hình sai mà bộ sinh phải từ chối, chuỗi migration bị
# sửa mà bộ kiểm phải bắt, và từng loại thay đổi mô hình (sinh, cần kế hoạch, từ chối). make check-fast chạy
# tệp này từ gốc repo.

import copy
import datetime
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import check_model_sql
import model_dashboard
import model_evolve
import model_gen
import model_hasura
import model_snapshot
import model_validate
import yaml

PACKAGE = "apps/equipment-register"
CHECKER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "check-model-package.py")


def read_model() -> dict:
    with open(os.path.join(PACKAGE, "model.yaml"), encoding="utf-8") as file:
        return yaml.safe_load(file)


def check(templates: dict, edit=None) -> str:
    """Sinh gói mẫu bằng mẫu đã cho, áp edit lên các tệp, chạy bộ kiểm; trả lời báo lỗi ('' khi qua)."""
    # Cả chuỗi migration sinh lại từ bản chụp của gói mẫu bằng mẫu đã cho, như make model-check.
    with mock.patch.object(model_gen, "load_templates", lambda: templates):
        files, _ = model_gen.build(PACKAGE, None, checking=True)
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


def yaml_edit(path: str, change):
    """Sửa một tệp YAML sinh ra (bảng điều hành, trợ lý, lớp ngữ nghĩa) như một lỗi của bộ sinh."""

    def edit(files: dict) -> None:
        data = yaml.safe_load(files[path])
        change(data)
        files[path] = yaml.safe_dump(data, sort_keys=False, allow_unicode=True)

    return edit


def panel(data: dict, panel_id: str) -> dict:
    return next(p for p in data["panels"] if p["id"] == panel_id)


class BrokenTemplates(unittest.TestCase):
    def setUp(self):
        self.templates = model_gen.load_templates()
        self.permissions = self.templates["permissions"]
        self.sql = self.templates["sql"]

    def caught(self, expected: str, edit=None) -> None:
        report = check(self.templates, edit)
        self.assertIn(
            expected,
            report,
            f"bộ kiểm phải báo '{expected}'. Đang nhận:\n{report or 'qua'}",
        )

    def test_templates_as_reviewed_pass(self):
        self.assertEqual(check(self.templates), "")

    def test_creator_not_set_from_token(self):
        del self.permissions["set"]["created_by"]
        self.caught("set phải đặt created_by: X-Hasura-User-Id")

    def test_creator_column_writable_by_client(self):
        columns = model_hasura.entity_columns

        def widened(model, entity, role):
            found = columns(model, entity, role)
            return found | {"insert": found["insert"] + ["created_by"]}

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

    def test_user_writes_manager_only_status(self):
        def widen(entries):
            rule = next(r for r in entries["bao_hong"]["update_permissions"] if r["role"] == "user")
            rule["permission"]["columns"].append("trang_thai")

        self.caught("quyền update của user ghi được trang_thai; mô hình chỉ cho manager", hasura_edit(widen))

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
        add = {
            "role": "user",
            "permission": {"columns": ["tenant_id", "month", "value"], "filter": "x"},
        }
        self.caught(
            "bao_hong_theo_thang: user không đọc được mọi dòng",
            hasura_edit(lambda e: e["bao_hong_theo_thang"]["select_permissions"].append(add)),
        )

    def test_delete_by_user(self):
        add = {
            "role": "user",
            "permission": {"filter": {"tenant_id": {"_eq": "X-Hasura-Tenant-Id"}}},
        }
        self.caught(
            "phong: chỉ tenant_admin được xóa",
            hasura_edit(lambda e: e["phong"]["delete_permissions"].append(add)),
        )


class BrokenOutputs(unittest.TestCase):
    """Bảng điều hành, trợ lý, lớp ngữ nghĩa sinh sai: bộ kiểm so với mô hình, không với quyền Hasura."""

    def caught(self, expected: str, edit) -> None:
        report = check(model_gen.load_templates(), edit)
        self.assertIn(
            expected,
            report,
            f"bộ kiểm phải báo '{expected}'. Đang nhận:\n{report or 'qua'}",
        )

    def test_dashboard_panel_for_own_reader(self):
        self.caught(
            "vai trò user không đọc được app_equipment_register_bao_hong_theo_thang theo mô hình",
            yaml_edit(
                "dashboards/overview.yaml",
                lambda d: panel(d, "bao-hong-theo-thang").pop("role"),
            ),
        )

    def test_dashboard_menu_without_user_panel(self):
        def keep_manager(data):
            data["panels"] = [p for p in data["panels"] if "role" in p]

        self.caught(
            "mục hiện cho user mà không khối nào user đọc được",
            yaml_edit("dashboards/overview.yaml", keep_manager),
        )

    def test_dashboard_column_outside_view(self):
        def widen(data):
            panel(data, "thiet-bi-theo-tinh-trang")["chart"]["details"] = [
                {"column": "gia_tri", "label": "x"}
            ]

        self.caught("cột gia_tri không có trong", yaml_edit("dashboards/overview.yaml", widen))

    def test_assistant_reads_manager_view(self):
        source = {
            "field": "app_equipment_register_bao_hong_theo_thang",
            "label": "x",
            "description": "x",
            "columns": [{"name": "value", "label": "x", "description": "x"}],
        }
        self.caught(
            "nguồn app_equipment_register_bao_hong_theo_thang mà vai trò user không đọc được",
            yaml_edit("assistant/ask.yaml", lambda d: d["data"]["sources"].append(source)),
        )

    def test_semantics_own_as_whole_unit(self):
        def widen(data):
            next(e for e in data["entities"] if e["id"] == "bao-hong")["rowsets"]["user"] = "whole_unit"

        self.caught(
            "user khai whole_unit, mô hình cho app_equipment_register_bao_hong mức đọc own",
            yaml_edit("assistant/semantics.yaml", widen),
        )

    def test_semantics_view_for_own_reader(self):
        def widen(data):
            next(e for e in data["entities"] if e["id"] == "bao-hong-theo-thang")["rowsets"]["user"] = (
                "whole_unit"
            )

        self.caught(
            "user khai whole_unit, mô hình cho",
            yaml_edit("assistant/semantics.yaml", widen),
        )


class RejectedModels(unittest.TestCase):
    def rejected(self, change, expected: str) -> None:
        model = copy.deepcopy(read_model())
        change(model)
        found = model_validate.problems(model)
        self.assertTrue(
            any(expected in p for p in found),
            f"phải từ chối '{expected}'. Đang nhận: {found}",
        )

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

    def test_group_by_optional_choice(self):
        def change(model):
            next(f for f in model["entities"][1]["fields"] if f["id"] == "tinh_trang")["required"] = False

        self.rejected(change, "group_by.field phải là trường bắt buộc")

    def test_write_role_that_cannot_write_entity(self):
        # Cán bộ không ghi được phòng, nên không thể là người duy nhất đặt tên phòng.
        self.rejected(
            lambda m: m["entities"][0]["fields"][1].update(write=["user"]),
            "write có user nhưng user không ghi được 'phong'",
        )

    def test_restricted_required_field_needs_default(self):
        def change(model):
            del next(f for f in model["entities"][2]["fields"] if f["id"] == "trang_thai")["default"]

        self.rejected(change, "user thêm được 'bao_hong' mà không ghi được trường bắt buộc này; thêm default")

    def test_code_reserved_for_menu(self):
        self.rejected(
            lambda m: m["entities"][0].update(id="dashboard"),
            "trùng mục menu bộ sinh dành riêng",
        )


class NoMeasures(unittest.TestCase):
    def test_no_dashboard_without_measures(self):
        model = read_model()
        del model["measures"]
        files = model_gen.model_files(model, model_gen.load_templates())
        self.assertNotIn("dashboards/overview.yaml", files)
        self.assertNotIn("component: dashboard", files["app.yaml"])


class GeneratedRoles(unittest.TestCase):
    """Biểu mẫu, mục menu và khối khai mọi vai trò được ghi hay đọc, từ thấp lên: tenant_admin không gộp
    manager trong Keycloak, nên chỉ khai manager thì quản trị đơn vị không thấy nút Thêm, Sửa và khối số."""

    MANAGER_UP = ["manager", "tenant_admin"]

    def files(self, model: dict | None = None) -> dict:
        found = model_gen.model_files(model or read_model(), model_gen.load_templates())
        return {path: yaml.safe_load(text) for path, text in found.items() if path.endswith(".yaml")}

    def item(self, files: dict, item_id: str) -> dict:
        return next(i for i in files["app.yaml"]["menu"] if i["id"] == item_id)

    def test_forms_written_by_manager_list_tenant_admin(self):
        files = self.files()
        self.assertEqual(files["forms/phong.yaml"]["role"], self.MANAGER_UP)
        self.assertEqual(self.item(files, "phong-new")["roles"], self.MANAGER_UP)
        detail = files["catalog/phong.yaml"]["detail"]
        self.assertEqual(detail["edit"]["form"]["role"], self.MANAGER_UP)
        child = next(c for c in detail["children"] if c["id"] == "thiet-bi")
        self.assertEqual(child["add"]["form"]["role"], self.MANAGER_UP)

    def test_forms_written_by_user_declare_no_role(self):
        files = self.files()
        self.assertNotIn("role", files["forms/bao_hong.yaml"])
        self.assertNotIn("roles", self.item(files, "bao-hong-new"))

    def test_catalog_and_edit_run_as_the_widest_role_held(self):
        # Người duyệt, quản trị đơn vị đọc và sửa mọi phiếu của đơn vị; cán bộ chạy bằng user, chỉ phiếu mình.
        catalog = self.files()["catalog/bao_hong.yaml"]
        self.assertEqual(catalog["role"], ["manager", "tenant_admin", "user"])
        self.assertEqual(catalog["detail"]["edit"]["form"]["role"], ["manager", "tenant_admin", "user"])

    def test_status_written_only_by_manager(self):
        # trang_thai khai write: [manager]: cán bộ không thấy ô và Hasura không cho user ghi cột.
        files = self.files()
        names = [f["name"] for f in files["forms/bao_hong.yaml"]["fields"]]
        self.assertNotIn("trang_thai", names)
        edit = files["catalog/bao_hong.yaml"]["detail"]["edit"]["form"]["fields"]
        self.assertEqual(next(f for f in edit if f["name"] == "trang_thai")["roles"], self.MANAGER_UP)
        tables = files["hasura/tables.yaml"]
        entry = next(t for t in tables if t["table"]["name"] == "bao_hong")
        for kind in ("insert_permissions", "update_permissions"):
            columns = {r["role"]: r["permission"]["columns"] for r in entry[kind]}
            self.assertNotIn("trang_thai", columns["user"])
            self.assertIn("trang_thai", columns["manager"])
            self.assertIn("trang_thai", columns["tenant_admin"])

    def test_icon_of_another_package_is_refused(self):
        model = read_model() | {"icon": "box"}
        found = model_gen.icon_problems("apps/equipment-register", model)
        self.assertEqual(len(found), 1)
        self.assertIn("icon 'box' đã là biểu tượng của gói supplies-commune", found[0])
        self.assertEqual(model_gen.icon_problems("apps/equipment-register", read_model()), [])

    def test_dashboard_without_user_panel_lists_every_reader(self):
        model = read_model()
        readers = {m["id"]: model_dashboard.roles_of(model, m) for m in model["measures"]}
        model["measures"] = [m for m in model["measures"] if "user" not in readers[m["id"]]]
        self.assertTrue(model["measures"], "gói mẫu cần ít nhất một số đo user không đọc được")
        files = self.files(model)
        self.assertEqual(self.item(files, "dashboard")["roles"], self.MANAGER_UP)
        for item in files["dashboards/overview.yaml"]["panels"]:
            self.assertEqual(item["role"], self.MANAGER_UP)


def run_checker(target: str) -> str:
    # Lệnh và đường dẫn do chính bài kiểm dựng, không nhận từ ngoài.
    result = subprocess.run([sys.executable, CHECKER, target], capture_output=True, text=True, check=False)  # noqa: S603
    return "" if result.returncode == 0 else result.stderr


def copy_package(root: str) -> str:
    target = os.path.join(root, "equipment-register")
    shutil.copytree(PACKAGE, target, ignore=shutil.ignore_patterns("tests"))
    return target


def edit_text(path: str, old: str, new: str) -> None:
    with open(path, encoding="utf-8") as file:
        text = file.read()
    assert old in text, old
    with open(path, "w", encoding="utf-8") as file:
        file.write(text.replace(old, new, 1))


def by_id(items: list[dict], code: str) -> dict:
    return next(item for item in items if item["id"] == code)


def entity(model: dict, code: str) -> dict:
    return by_id(model["entities"], code)


def field(model: dict, entity_id: str, code: str) -> dict:
    return by_id(entity(model, entity_id)["fields"], code)


def choice(model: dict, entity_id: str, field_id: str, code: str) -> dict:
    return by_id(field(model, entity_id, field_id)["choices"], code)


def drop(items: list[dict], code: str) -> None:
    items.remove(by_id(items, code))


def chain_tip(package: str) -> tuple[int, str]:
    """Phiên bản mô hình cuối và một dấu thời gian sau migration cuối của gói. Bài kiểm không gắn với mô hình
    2, nên gói mẫu có thêm mô hình mới thì bài vẫn đúng."""
    snaps = model_snapshot.load(package)
    stamp = max(s["migration"][:14] for s in snaps if s["migration"])
    after = datetime.datetime.strptime(stamp, "%Y%m%d%H%M%S") + datetime.timedelta(hours=1)
    return snaps[-1]["model"]["model_version"], after.strftime("%Y%m%d%H%M%S")


V1 = "schema/migrations/20261205140000_model_v1.sql"
GROUPED = {
    "id": "bao_hong_theo_trang_thai",
    "label": "Phiếu báo hỏng theo trạng thái",
    "entity": "bao_hong",
    "kind": "count",
    "group_by": {"field": "trang_thai"},
}
V2 = "schema/migrations/20261205150000_model_v2.sql"
ADDED = "ALTER TABLE app_equipment_register.thiet_bi ADD COLUMN han_bao_hanh date;\n"


class TamperedChain(unittest.TestCase):
    """Sửa migration hay bản chụp đã sinh thì bộ kiểm độc lập phải báo."""

    def caught(self, expected: str, edit) -> None:
        with tempfile.TemporaryDirectory() as root:
            target = copy_package(root)
            edit(target)
            report = run_checker(target)
        self.assertIn(
            expected,
            report,
            f"bộ kiểm phải báo '{expected}'. Đang nhận:\n{report or 'qua'}",
        )

    def snapshot(self, change):
        def edit(target):
            path = os.path.join(target, "schema/model/v2.yaml")
            with open(path, encoding="utf-8") as file:
                snap = yaml.safe_load(file)
            change(snap["model"])
            with open(path, "w", encoding="utf-8") as file:
                yaml.safe_dump(snap, file, sort_keys=False, allow_unicode=True)

        return edit

    def test_committed_chain_passes(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(run_checker(copy_package(root)), "")

    def test_applied_migration_edited(self):
        self.caught(
            "băm khác bản chụp",
            lambda t: edit_text(os.path.join(t, V1), "tang bigint", "tang integer"),
        )

    def test_follow_on_extra_statement(self):
        extra = ADDED + "ALTER TABLE app_equipment_register.phong ADD COLUMN ghi_chu_2 text;\n"
        self.caught(
            "câu không ứng với hiệu",
            lambda t: edit_text(os.path.join(t, V2), ADDED, extra),
        )

    def test_follow_on_missing_statement(self):
        self.caught(
            "thiếu câu cho column thiet_bi han_bao_hanh",
            lambda t: edit_text(os.path.join(t, V2), ADDED, ""),
        )

    def test_follow_on_not_null_differs(self):
        edit = lambda t: edit_text(os.path.join(t, V2), "han_bao_hanh date;", "han_bao_hanh date NOT NULL;")  # noqa: E731
        self.caught("phải không NOT NULL", edit)

    def test_follow_on_grant(self):
        grant = ADDED + "GRANT ALL ON app_equipment_register.thiet_bi TO PUBLIC;\n"
        self.caught("phần up có 'GRANT'", lambda t: edit_text(os.path.join(t, V2), ADDED, grant))

    def test_follow_on_drop(self):
        drop = ADDED + "DROP TABLE app_equipment_register.sua_chua;\n"
        self.caught("phần up có 'DROP'", lambda t: edit_text(os.path.join(t, V2), ADDED, drop))

    def test_orphan_migration(self):
        version, stamp = chain_tip(PACKAGE)

        def edit(target):
            shutil.copy(
                os.path.join(target, V2),
                os.path.join(
                    target,
                    "schema/migrations",
                    model_snapshot.migration_name(stamp, version + 1),
                ),
            )

        self.caught("không có bản chụp nào trỏ tới", edit)

    def test_refused_in_snapshot(self):
        cases = {
            "bỏ hay đổi mã thực thể sua_chua": lambda m: entity(m, "sua_chua").update(id="sua"),
            "bỏ hay đổi mã trường phong.ghi_chu": lambda m: drop(entity(m, "phong")["fields"], "ghi_chu"),
            "bỏ hay đổi mã quan hệ thiet_bi.phong": lambda m: drop(
                entity(m, "thiet_bi")["relations"], "phong"
            ),
            "đổi kiểu trường phong.tang": lambda m: field(m, "phong", "tang").update(type="decimal"),
            "thêm part_of thiet_bi.cha": lambda m: entity(m, "thiet_bi")["relations"].append(
                {"id": "cha", "label": "x", "kind": "part_of", "entity": "phong"}
            ),
            "bỏ hay đổi mã số đo chi_phi_sua_trung_binh": lambda m: drop(
                m["measures"], "chi_phi_sua_trung_binh"
            ),
            "đổi cách tính số đo": lambda m: by_id(m["measures"], "tong_gia_tri_thiet_bi").update(kind="avg"),
        }
        for expected, change in cases.items():
            with self.subTest(expected):
                self.caught(expected, self.snapshot(change))

    def test_choice_code_changed(self):
        # Bản chụp đổi mã lựa chọn và migration thay CHECK theo danh sách khác: CHECK phải khớp mô hình. Bộ
        # sinh thì từ chối đổi mã ngay từ đầu (RefusedChanges).
        def edit(target):
            self.snapshot(lambda m: choice(m, "thiet_bi", "tinh_trang", "thanh_ly").update(id="tl"))(target)
            bad = ADDED + (
                "ALTER TABLE app_equipment_register.thiet_bi DROP CONSTRAINT thiet_bi_tinh_trang_check, "
                "ADD CONSTRAINT thiet_bi_tinh_trang_check CHECK (tinh_trang IN ('dang_dung', 'hong'));\n"
            )
            edit_text(os.path.join(target, V2), ADDED, bad)

        self.caught("ràng buộc lựa chọn của thiet_bi.tinh_trang khác mô hình", edit)

    def grouped_choice_added(self, view: str):
        # Bản chụp thêm lựa chọn cho trường nhóm của một số đo; migration thay CHECK đúng, view thì theo view.
        def edit(target):
            self.snapshot(
                lambda m: m["entities"][1]["fields"][6]["choices"].append({"id": "mat", "label": "x"})
            )(target)
            check = (
                "ALTER TABLE app_equipment_register.thiet_bi DROP CONSTRAINT thiet_bi_tinh_trang_check, ADD "
                "CONSTRAINT thiet_bi_tinh_trang_check CHECK "
                "(tinh_trang IN ('dang_dung', 'hong', 'thanh_ly', 'mat'));\n"
            )
            edit_text(os.path.join(target, V2), ADDED, ADDED + check + view)

        return edit

    def test_grouped_view_not_replaced(self):
        self.caught(
            "thiếu câu cho view_replace thiet_bi_theo_tinh_trang",
            self.grouped_choice_added(""),
        )

    def test_grouped_view_wrong_choices(self):
        view = (
            "CREATE OR REPLACE VIEW app_equipment_register.thiet_bi_theo_tinh_trang AS SELECT n.id AS "
            "tenant_id, g.tinh_trang, count(t.id) AS value FROM core.tenants n CROSS JOIN "
            "(VALUES ('dang_dung'), ('hong')) "
            "AS g (tinh_trang) LEFT JOIN app_equipment_register.thiet_bi t ON t.tenant_id = n.id "
            "GROUP BY n.id, g.tinh_trang;\n"
        )
        self.caught(
            "không liệt kê đúng các lựa chọn của mô hình",
            self.grouped_choice_added(view),
        )


class RefusedChanges(unittest.TestCase):
    """Bộ sinh xếp đúng loại từng thay đổi giữa bản chụp và model.yaml."""

    def kinds(self, change) -> dict[str, str]:
        old = read_model()
        new = copy.deepcopy(old)
        change(new)
        return {c["text"]: c["kind"] for c in model_evolve.changes(old, new, model_gen.load_templates())}

    def assert_kind(self, change, kind: str, words: str) -> None:
        found = self.kinds(change)
        self.assertTrue(
            any(k == kind and words in t for t, k in found.items()),
            f"phải {kind} '{words}': {found}",
        )

    def test_refused(self):
        cases = [
            (lambda m: entity(m, "sua_chua").update(id="sua"), "Đổi mã thực thể"),
            (lambda m: field(m, "phong", "ghi_chu").update(id="note"), "Đổi mã trường"),
            (
                lambda m: choice(m, "thiet_bi", "tinh_trang", "thanh_ly").update(id="tl"),
                "Đổi mã lựa chọn",
            ),
            (
                lambda m: field(m, "phong", "tang").update(type="decimal"),
                "Đổi kiểu trường",
            ),
            (lambda m: drop(m["entities"], "sua_chua"), "Bỏ thực thể"),
            (lambda m: drop(entity(m, "phong")["fields"], "ghi_chu"), "Bỏ trường"),
            (lambda m: drop(entity(m, "thiet_bi")["relations"], "phong"), "Bỏ quan hệ"),
            (lambda m: drop(m["measures"], "chi_phi_sua_trung_binh"), "Bỏ số đo"),
            (
                lambda m: next(x for x in m["measures"] if x["id"] == "thiet_bi_theo_tinh_trang").update(
                    group_by={"month": "ngay_mua"}
                ),
                "Đổi cách tính số đo",
            ),
        ]
        for change, words in cases:
            with self.subTest(words):
                self.assert_kind(change, model_evolve.REFUSE, words)

    def test_needs_plan(self):
        thiet_bi = lambda m: entity(m, "thiet_bi")  # noqa: E731
        cases = [
            (
                lambda m: thiet_bi(m)["fields"].append(
                    {"id": "so", "label": "Số", "type": "text", "required": True}
                ),
                "Thêm trường bắt buộc",
            ),
            (
                lambda m: drop(field(m, "thiet_bi", "tinh_trang")["choices"], "thanh_ly"),
                "bỏ lựa chọn",
            ),
            (
                lambda m: field(m, "phong", "tang").update(required=True),
                "đổi sang bắt buộc",
            ),
            (
                lambda m: field(m, "phong", "ghi_chu").update(type="text"),
                "đổi long_text sang text",
            ),
        ]
        for change, words in cases:
            with self.subTest(words):
                self.assert_kind(change, model_evolve.PLAN, words)

    def test_generated(self):
        thiet_bi = lambda m: entity(m, "thiet_bi")  # noqa: E731
        cases = [
            (
                lambda m: thiet_bi(m)["fields"].append({"id": "so", "label": "Số", "type": "text"}),
                "Thêm trường",
            ),
            (
                lambda m: field(m, "thiet_bi", "tinh_trang")["choices"].append({"id": "mat", "label": "Mất"}),
                "thêm lựa chọn",
            ),
            (lambda m: field(m, "phong", "ten").update(required=False), "bỏ bắt buộc"),
            (
                lambda m: field(m, "phong", "ten").update(type="long_text"),
                "đổi text sang long_text",
            ),
            (
                lambda m: m["measures"].append(GROUPED),
                "Thêm số đo 'bao_hong_theo_trang_thai'",
            ),
            (
                lambda m: field(m, "thiet_bi", "tinh_trang")["choices"].append({"id": "mat", "label": "Mất"}),
                "sinh lại view theo lựa chọn mới",
            ),
        ]
        for change, words in cases:
            with self.subTest(words):
                self.assert_kind(change, model_evolve.ADD, words)


class FollowOnRoundTrip(unittest.TestCase):
    """Bộ sinh ghi migration nối tiếp vào bản sao của gói mẫu; bộ kiểm độc lập phải nhận nó."""

    def write(self, change, plan=False, confirm=False):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        target = copy_package(root)
        path = os.path.join(target, "model.yaml")
        with open(path, encoding="utf-8") as file:
            model = yaml.safe_load(file)
        change(model)
        model["model_version"] += 1
        with open(path, "w", encoding="utf-8") as file:
            yaml.safe_dump(model, file, sort_keys=False, allow_unicode=True)
        with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            code = model_gen.write(target, chain_tip(PACKAGE)[1], plan, confirm)
        return target, code

    def new_migration(self, target: str) -> str:
        version, stamp = chain_tip(PACKAGE)
        return os.path.join(
            target,
            "schema/migrations",
            model_snapshot.migration_name(stamp, version + 1),
        )

    def test_generated_changes_pass_checker(self):
        thiet_bi = lambda m: entity(m, "thiet_bi")  # noqa: E731
        kho = {
            "id": "kho",
            "label": "Kho",
            "access": {"user": {"read": "unit", "write": "none"}},
            "relations": [
                {
                    "id": "phong",
                    "label": "Phòng",
                    "kind": "belongs_to",
                    "entity": "phong",
                }
            ],
            "fields": [{"id": "ten", "label": "Tên", "type": "text", "required": True}],
        }
        cases = {
            "thêm lựa chọn": lambda m: field(m, "thiet_bi", "tinh_trang")["choices"].append(
                {"id": "mat", "label": "Mất"}
            ),
            "nới": lambda m: field(m, "phong", "ten").update(required=False, type="long_text"),
            "quan hệ": lambda m: thiet_bi(m)["relations"].append(
                {
                    "id": "kho_cu",
                    "label": "Phòng cũ",
                    "kind": "belongs_to",
                    "entity": "phong",
                }
            ),
            "thực thể": lambda m: m["entities"].append(kho),
            "số đo": lambda m: m["measures"].append(
                {
                    "id": "dem_phong",
                    "label": "Số phòng",
                    "entity": "phong",
                    "kind": "count",
                }
            ),
            "mặc định": lambda m: field(m, "thiet_bi", "tinh_trang").update(default="hong"),
            "số đo nhóm": lambda m: m["measures"].append(GROUPED),
        }
        for name, change in cases.items():
            with self.subTest(name):
                target, code = self.write(change)
                self.assertEqual(code, 0)
                self.assertTrue(os.path.exists(self.new_migration(target)))
                self.assertEqual(run_checker(target), "")

    def test_plan_needs_preview_then_confirm(self):
        def change(model):
            drop(field(model, "thiet_bi", "tinh_trang")["choices"], "thanh_ly")

        target, code = self.write(change)
        self.assertEqual((code, os.path.exists(self.new_migration(target))), (1, False))
        target, code = self.write(change, plan=True)
        self.assertEqual((code, os.path.exists(self.new_migration(target))), (0, False))
        target, code = self.write(change, plan=True, confirm=True)
        with open(self.new_migration(target), encoding="utf-8") as file:
            self.assertIn("Cần kế hoạch, đã xác nhận", file.read())
        self.assertEqual(run_checker(target), "")

    def test_label_only_writes_snapshot_without_migration(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        target = copy_package(root)
        path = os.path.join(target, "model.yaml")
        edit_text(path, "label: Phòng\n", "label: Phòng làm việc\n")
        version = chain_tip(PACKAGE)[0]
        edit_text(path, f"model_version: {version}", f"model_version: {version + 1}")
        migrations = os.path.join(target, "schema/migrations")
        before = len(os.listdir(migrations))
        with mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            self.assertEqual(model_gen.write(target, None), 0)
        with open(os.path.join(target, f"schema/model/v{version + 1}.yaml"), encoding="utf-8") as file:
            self.assertIsNone(yaml.safe_load(file)["migration"])
        self.assertEqual(len(os.listdir(migrations)), before)
        self.assertEqual(run_checker(target), "")

    def test_refused_writes_nothing(self):
        target, code = self.write(lambda m: drop(entity(m, "phong")["fields"], "ghi_chu"))
        self.assertEqual((code, os.path.exists(self.new_migration(target))), (1, False))


class ViewDrop(unittest.TestCase):
    """Câu bỏ view được nhận khi chỉ bỏ đúng một view; câu kéo theo đối tượng khác vẫn bị chặn."""

    def forbidden(self, sql: str) -> bool:
        return bool(check_model_sql.FORBIDDEN.search(check_model_sql.ALLOWED_VIEW_DROP.sub(" ", sql)))

    def test_plain_view_drop_passes(self):
        sql = "DROP VIEW app_x.item_list;\nALTER TABLE app_x.items ADD COLUMN y int;"
        self.assertFalse(self.forbidden(sql))

    def test_cascade_if_exists_and_lists_blocked(self):
        for sql in (
            "DROP VIEW app_x.item_list CASCADE;",
            "DROP VIEW IF EXISTS app_x.item_list;",
            "DROP VIEW app_x.a, app_x.b;",
            "DROP MATERIALIZED VIEW app_x.item_list;",
            "DROP TABLE app_x.items;",
        ):
            self.assertTrue(self.forbidden(sql), sql)


if __name__ == "__main__":
    unittest.main(verbosity=1)
