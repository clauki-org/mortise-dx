# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bước kiểm model.yaml của bản nháp (app/draft_model.py) phải nói "hợp lệ" đúng như bộ sinh (`make
# model-gen`): luật chéo chép ở app/draft_model_rules.py cho cùng lời báo như scripts/model_validate.py trên
# một bộ mô hình đã qua schema, mỗi mô hình sai đúng một luật; bản nháp dịch vụ nhận thì scripts/model_gen.py
# chạy thật ghi được gói và app.yaml sinh ra qua contracts/app.schema.json; bản nháp dịch vụ từ chối thì bộ
# sinh cũng từ chối. Lệch ở đây thì trợ lý trả bản nháp "cài được" mà make model-gen từ chối, hay ngược lại.

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from app import draft_contracts, draft_model, draft_model_rules
from app.config import settings

ROOT = Path(settings.contracts_dir).parent
SCRIPTS = ROOT / "scripts"
CONTRACTS = draft_contracts.load()
EXAMPLE = yaml.safe_load((ROOT / "docs/examples/meeting-rooms/model.yaml").read_text(encoding="utf-8"))
# Như MODEL_PY của Makefile: bộ sinh chạy ngoài môi trường của dịch vụ, chỉ với PyYAML đã ghim.
MODEL_PY = ["uv", "run", "--quiet", "--no-project", "--with", "pyyaml==6.0.3", "python"]


def _validator():
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("model_validate", SCRIPTS / "model_validate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SCRIPT = _validator()


def _entity(model: dict, entity_id: str) -> dict:
    return next(e for e in model["entities"] if e["id"] == entity_id)


def _field(model: dict, entity_id: str, field_id: str) -> dict:
    return next(f for f in _entity(model, entity_id)["fields"] if f["id"] == field_id)


def _set(path_value):
    """Biến đổi gán một giá trị theo (thực thể, trường, khóa, giá trị) trên mẫu đặt phòng họp."""
    entity_id, field_id, key, value = path_value

    def change(model):
        target = _entity(model, entity_id) if field_id is None else _field(model, entity_id, field_id)
        target[key] = value

    return change


def _swap_entities(model):
    model["entities"].reverse()


def _two_part_of(model):
    rooms = {"id": "phong_2", "label": "Phòng", "kind": "part_of", "entity": "phong"}
    entity = _entity(model, "luot_dat")
    del entity["access"]
    entity["relations"] = [{**entity["relations"][0], "kind": "part_of"}, rooms]


def _part_of_cycle(model):
    # phong part_of luot_dat (khai sau), luot_dat part_of phong: bộ sinh dừng bằng traceback.
    rooms, bookings = model["entities"]
    del rooms["access"], bookings["access"]
    rooms["relations"] = [{"id": "luot", "label": "Lượt", "kind": "part_of", "entity": "luot_dat"}]
    bookings["relations"][0]["kind"] = "part_of"


def _unreadable_target(model):
    _entity(model, "phong")["access"]["manager"] = {"read": "none", "write": "none"}


def _access(read: str, write: str):
    def change(model):
        _entity(model, "phong")["access"]["user"] = {"read": read, "write": write}

    return change


def _measure(**changes):
    def change(model):
        model["measures"][0] |= changes

    return change


def _measure_on_room_size(model):
    model["measures"].append({"id": "suc_chua_tb", "label": "Sức chứa", "entity": "phong", "kind": "avg"})
    model["measures"][-1]["field"] = "ten"


def _optional_group(model):
    _field(model, "luot_dat", "trang_thai")["required"] = False
    model["measures"][0]["group_by"] = {"field": "trang_thai"}


def _value_group(model):
    _field(model, "luot_dat", "trang_thai")["id"] = "value"
    _entity(model, "luot_dat")["title"] = "noi_dung"
    model["measures"][0]["group_by"] = {"field": "value"}


def _long_identifier(model):
    # Tên chỉ mục <bảng>_<cột> quá 63 ký tự: mỗi mã vẫn trong 40 ký tự của schema.
    model["entities"].append({**copy.deepcopy(model["entities"][0]), "id": "p" * 30})
    model["entities"][-1]["fields"][0]["id"] = "t" * 33


def _attendees(model):
    # Thực thể con part_of lấy quyền của lượt đặt: user ghi phần của mình, manager ghi cả đơn vị.
    child = {
        "id": "nguoi_du",
        "label": "Người dự",
        "fields": [{"id": "ho_ten", "label": "Họ tên", "type": "text"}],
    }
    child["relations"] = [{"id": "luot", "label": "Lượt đặt", "kind": "part_of", "entity": "luot_dat"}]
    model["entities"].append(child)
    return child


def _inherited_writer_cannot_read_target(model):
    # Quyền ghi của manager trên thực thể con đến từ dòng cha; manager không đọc được bảng mà con trỏ tới.
    hidden = {"user": {"read": "unit", "write": "none"}, "manager": {"read": "none", "write": "none"}}
    screen = {"id": "man_hinh", "label": "Màn hình", "access": hidden}
    model["entities"].insert(0, screen | {"fields": [{"id": "ten", "label": "Tên", "type": "text"}]})
    _attendees(model)["relations"].append(
        {"id": "man", "label": "Màn hình", "kind": "belongs_to", "entity": "man_hinh"}
    )


def _duplicate_field(model):
    fields = _entity(model, "phong")["fields"]
    fields.append({**fields[0]})


def _duplicate_choice(model):
    choices = _field(model, "luot_dat", "trang_thai")["choices"]
    choices.append({**choices[0]})


def _restricted_without_default(model):
    # Chỉ manager đặt trạng thái, mà trạng thái bắt buộc không có default: lượt đặt của user không thêm được.
    del _field(model, "luot_dat", "trang_thai")["default"]


MUTATIONS = {
    "valid-example": lambda model: None,
    "valid-part-of-child": _attendees,
    "inherited-writer-cannot-read-target": _inherited_writer_cannot_read_target,
    "reserved-field": _set(("phong", "ten", "id", "user")),
    "duplicate-choice": _duplicate_choice,
    "default-not-a-choice": _set(("luot_dat", "trang_thai", "default", "huy")),
    "relation-declared-later": _swap_entities,
    "relation-unknown": lambda m: _entity(m, "luot_dat")["relations"][0].update(entity="toa_nha"),
    "duplicate-field": _duplicate_field,
    "system-column": _set(("phong", "suc_chua", "id", "created_at")),
    "two-part-of": _two_part_of,
    "part-of-cycle": _part_of_cycle,
    "title-not-text": _set(("luot_dat", None, "title", "ngay")),
    "write-wider-than-read": _access("own", "unit"),
    "user-cannot-read": _access("none", "none"),
    "writer-cannot-read-target": _unreadable_target,
    "measure-unknown-entity": _measure(entity="toa_nha"),
    "measure-text-field": _measure_on_room_size,
    "group-not-choice": _measure(group_by={"field": "noi_dung"}),
    "group-not-required": _optional_group,
    "group-value": _value_group,
    "month-not-date": _measure(group_by={"month": "noi_dung"}),
    "double-underscore": _set(("phong", None, "id", "phong__a")),
    "reserved-menu-id": _measure(id="dashboard"),
    "long-label": _set(("phong", "ten", "label", "Tên " * 30)),
    "long-identifier": _long_identifier,
    "measure-same-as-entity": _measure(id="phong"),
    "write-role-cannot-write": _set(("phong", "ten", "write", ["user"])),
    "write-restricted-without-default": _restricted_without_default,
}


def _mutated(name: str) -> dict:
    model = copy.deepcopy(EXAMPLE)
    MUTATIONS[name](model)
    return model


def _script_problems(model: dict) -> list[str] | None:
    """Lỗi của bộ sinh; None khi bộ sinh dừng bằng traceback, tức cũng từ chối mô hình."""
    try:
        return SCRIPT.problems(copy.deepcopy(model))
    except (StopIteration, RecursionError, KeyError):
        return None


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_cross_rules_say_what_the_generator_says(name):
    model = _mutated(name)
    # Mỗi mô hình qua schema, để chỉ luật chéo được so; mô hình sai schema không tới bước này ở cả hai bên.
    assert list(CONTRACTS.validator.iter_errors(model)) == []
    found = draft_model_rules.problems(model)
    expected = _script_problems(model)
    if expected is None:
        assert found
    else:
        assert found == expected
    assert bool(found) == (not name.startswith("valid-"))


def _text(model: dict) -> str:
    return yaml.safe_dump(model, sort_keys=False, allow_unicode=True)


def _generate(tmp_path: Path, content: str, package: str) -> subprocess.CompletedProcess:
    folder = tmp_path / package
    folder.mkdir()
    (folder / "model.yaml").write_text(content, encoding="utf-8")
    command = [*MODEL_PY, "scripts/model_gen.py", "write", str(folder), "--timestamp", "20261204000000"]
    return subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False, timeout=120)  # noqa: S603


def _app_schema() -> Draft202012Validator:
    return Draft202012Validator(json.loads((ROOT / "contracts/app.schema.json").read_text(encoding="utf-8")))


@pytest.mark.parametrize(
    "name", ["valid-example", "valid-part-of-child", "inherited-writer-cannot-read-target", "part-of-cycle"]
)
def test_service_accepts_exactly_what_the_real_generator_writes(tmp_path, name):
    model = {**_mutated(name), "id": "ban-nhap-thu"}
    checked = draft_model.check(_text(model), CONTRACTS)
    content = draft_model.document(_text(model), checked.package)
    run = _generate(tmp_path, content, "ban-nhap-thu")
    assert (run.returncode == 0) == (checked.problems == []), run.stderr
    if run.returncode == 0:
        assert checked.package == "ban-nhap-thu"
        app = yaml.safe_load((tmp_path / "ban-nhap-thu/app.yaml").read_text(encoding="utf-8"))
        assert list(_app_schema().iter_errors(app)) == []
        assert (tmp_path / "ban-nhap-thu/hasura/tables.yaml").is_file()


def test_schema_runs_before_the_cross_rules_and_bad_shapes_do_not_crash():
    for content in ["- 1\n", "id: x\n", "id: x\nname: X\nmodel_version: 1\nentities: [{}]\n"]:
        checked = draft_model.check(content, CONTRACTS)
        assert checked.problems and checked.package is None
        assert all(problem.startswith("$") for problem in checked.problems)
