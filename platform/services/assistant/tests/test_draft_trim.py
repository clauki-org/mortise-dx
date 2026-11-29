# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Tách phần dùng được của bản nháp còn lỗi (app/draft_trim.py, ADR 0071): phần trả về phải qua chính bước kiểm
# của bản nháp, nên mỗi ca kiểm lại `files` bằng draft_check.check và đòi không còn lỗi; mục lỗi, mục trỏ tới
# mục lỗi và tệp thừa được tách ra kèm lý do; lỗi ở phần chung của app.yaml thì không tách được.

from pathlib import Path

import yaml

from app import draft_check, draft_contracts, draft_trim
from app.config import settings

CONTRACTS = draft_contracts.load()
EXAMPLES = Path(settings.contracts_dir) / "examples"
# Bản đồ mẫu liên kết tới danh mục `items` của gói mẫu; gói thử ở đây không có danh mục đó, nên bỏ liên kết.
MAP = (
    (EXAMPLES / "map.example.yaml")
    .read_text(encoding="utf-8")
    .replace("    record: { item: items, column: item_id }\n", "")
)
HEAD = (
    "id: draft\nname: Bản nháp\nversion: 0.1.0\n"
    "database:\n  schema: app_draft\n  migrations: schema/migrations\n"
)


def item(name: str, component: str, config: str) -> str:
    return f"  - id: {name}\n    label: Mục {name}\n    component: {component}\n    config: {config}\n"


def run(app: str, *configs: tuple[str, str]) -> draft_trim.Trimmed | None:
    files = [("app.yaml", app), *configs]
    return draft_trim.trim(files, draft_check.check(files, CONTRACTS), CONTRACTS)


def usable(trimmed: draft_trim.Trimmed) -> None:
    assert draft_check.check(trimmed.files, CONTRACTS).problems == []
    assert trimmed.checked.problems == []


def test_wrong_item_is_set_aside_and_the_rest_passes_the_check():
    app = HEAD + "menu:\n" + item("where", "map", "a.yaml") + item("other", "map", "b.yaml")
    trimmed = run(app, ("a.yaml", MAP), ("b.yaml", MAP + "no_such_key: 1\n"))
    usable(trimmed)
    assert [path for path, _ in trimmed.files] == ["app.yaml", "a.yaml"]
    assert [entry["id"] for entry in yaml.safe_load(trimmed.files[0][1])["menu"]] == ["where"]
    [part] = trimmed.set_aside
    assert (part.item, part.component, part.files) == ("other", "map", [("b.yaml", MAP + "no_such_key: 1\n")])
    assert part.reasons == ["b.yaml: sai 1 chỗ so với dạng mà cấu hình của map nhận."]
    assert [p.path for p in trimmed.problems] == ["b.yaml"]
    assert (trimmed.total, trimmed.nothing_left) == (2, False)


def test_item_pointing_at_a_set_aside_item_follows_it():
    page = "title: Trang\nblocks:\n  - item: other\n"
    app = (
        HEAD
        + "menu:\n"
        + item("where", "map", "a.yaml")
        + item("home", "page", "home.yaml")
        + "blocks:\n"
        + item("other", "map", "b.yaml")
    )
    trimmed = run(app, ("a.yaml", MAP), ("home.yaml", page), ("b.yaml", "title: 1\n"))
    usable(trimmed)
    assert [part.item for part in trimmed.set_aside] == ["other", "home"]
    assert trimmed.set_aside[1].reasons[-1] == draft_trim.FOLLOWS
    # blocks rỗng sai schema: khóa bị bỏ hẳn.
    assert "blocks" not in yaml.safe_load(trimmed.files[0][1])


def test_wrong_declaration_in_app_yaml_sets_aside_that_item_only():
    app = HEAD + "menu:\n" + item("where", "map", "a.yaml") + item("Sai", "map", "b.yaml")
    trimmed = run(app, ("a.yaml", MAP), ("b.yaml", MAP))
    usable(trimmed)
    assert [part.item for part in trimmed.set_aside] == ["Sai"]
    assert trimmed.set_aside[0].reasons == ["app.yaml: sai 1 chỗ so với dạng mà app.yaml nhận."]


def test_repeated_ids_set_aside_every_item_with_that_id():
    app = HEAD + "menu:\n" + item("where", "map", "a.yaml") + item("dup", "map", "b.yaml")
    app += item("dup", "map", "c.yaml")
    trimmed = run(app, ("a.yaml", MAP), ("b.yaml", MAP), ("c.yaml", MAP))
    usable(trimmed)
    assert [part.item for part in trimmed.set_aside] == ["dup", "dup"]


def test_extra_file_is_set_aside_and_app_yaml_stays_as_written():
    app = HEAD + "menu:\n" + item("where", "map", "a.yaml")
    trimmed = run(app, ("a.yaml", MAP), ("notes.yaml", "x: 1\n"))
    usable(trimmed)
    assert trimmed.files == [("app.yaml", app), ("a.yaml", MAP)]
    assert [(part.item, part.files) for part in trimmed.set_aside] == [(None, [("notes.yaml", "x: 1\n")])]


def test_every_item_wrong_leaves_nothing_usable():
    app = HEAD + "menu:\n" + item("where", "map", "a.yaml")
    trimmed = run(app, ("a.yaml", "title: 1\n"))
    assert trimmed.nothing_left
    assert [part.item for part in trimmed.set_aside] == ["where"]


def test_problem_in_the_common_part_of_app_yaml_cannot_be_trimmed():
    app = HEAD.replace("name: Bản nháp\n", "") + "menu:\n" + item("where", "map", "a.yaml")
    assert run(app, ("a.yaml", MAP)) is None
    assert run("menu: [\n", ("a.yaml", MAP)) is None


def test_malformed_sections_and_ids_do_not_break_trimming():
    # Mô hình viết sai dạng ở menu hay blocks: phần chung sai thì không tách được (None), id sai kiểu thì mục
    # đó bị tách; không ca nào được làm cả yêu cầu lỗi 500.
    where = item("where", "map", "a.yaml")
    assert run(HEAD + "menu:\n" + where + "blocks: 3\n", ("a.yaml", MAP)) is None
    assert run(HEAD + "menu: true\n", ("a.yaml", MAP)) is None
    app = HEAD + "menu:\n" + where + item("where", "map", "b.yaml") + item("[x]", "map", "c.yaml")
    trimmed = run(app, ("a.yaml", MAP), ("b.yaml", MAP), ("c.yaml", MAP))
    # Hai mục trùng id và mục có id sai kiểu: cả ba bị tách, không còn gì dùng được.
    assert trimmed.nothing_left
    assert [part.item for part in trimmed.set_aside] == ["where", "where", None]
    trimmed = run(HEAD + "menu:\n" + where + "  - text\n", ("a.yaml", MAP))
    usable(trimmed)
    assert [part.item for part in trimmed.set_aside] == [None]
