# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bước kiểm bản nháp (app/draft_check.py) phải nói "hợp lệ" đúng như bộ kiểm gói (`scripts/contracts.sh
# package`) với những luật áp được cho bản nháp: ví dụ đúng của contracts/ qua, ví dụ sai bị từ chối ở đúng vị
# trí với đúng thông điệp mà contracts/examples/expected-errors.txt ghi cho check-jsonschema; gói mẫu sai của
# luật nhiều tệp bị từ chối; luật trang cho cùng lỗi như scripts/check-page-config.py, luật nối cho cùng lỗi
# như phần không cần quyền của scripts/check-record-blocks.py và scripts/check-drilldown.py. Lệch ở đây thì
# trợ lý trả bản nháp "hợp lệ" mà check-fast từ chối, hay ngược lại.

import importlib.util
import json
import sys
from pathlib import Path

import pytest
import yaml

from app import draft_check, draft_contracts, draft_links, draft_pages
from app.config import settings

EXAMPLES = Path(settings.contracts_dir) / "examples"
CONTRACTS = draft_contracts.load()
SCRIPTS = Path(settings.contracts_dir).parent / "scripts"


def _expected() -> dict[str, tuple[str, str]]:
    # Tệp viết như bộ lọc @tsv của jq in ra: dấu \ trong thông điệp được nhân đôi.
    expected = {}
    for line in (EXAMPLES / "expected-errors.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            name, path, message = line.split("\t")
            expected[name] = (path, message.replace("\\\\", "\\"))
    return expected


EXPECTED = _expected()


def _invalid(prefix: str) -> list[Path]:
    return sorted((EXAMPLES / "invalid").glob(f"{prefix}.*.yaml"))


def test_components_are_those_described_and_allowed_in_the_menu():
    app_schema = json.loads((Path(settings.contracts_dir) / "app.schema.json").read_text(encoding="utf-8"))
    allowed = app_schema["properties"]["menu"]["items"]["properties"]["component"]["enum"]
    described = {path.name.split(".")[0] for path in Path(settings.contracts_dir).glob("*.component.yaml")}
    assert set(CONTRACTS.components) == set(allowed) & described
    # documents có bản mô tả nhưng không là mục menu (ADR 0041).
    assert "documents" not in CONTRACTS.components


@pytest.mark.parametrize("name", sorted(CONTRACTS.components))
def test_component_example_is_valid(name):
    document = yaml.safe_load((EXAMPLES / f"{name}.example.yaml").read_text(encoding="utf-8"))
    assert list(CONTRACTS.components[name].validator.iter_errors(document)) == []


@pytest.mark.parametrize(
    "path",
    _invalid("app") + [path for name in sorted(CONTRACTS.components) for path in _invalid(name)],
    ids=lambda path: path.name,
)
def test_invalid_example_fails_exactly_like_check_jsonschema(path):
    name = path.name.split(".")[0]
    validator = CONTRACTS.app_validator if name == "app" else CONTRACTS.components[name].validator
    result = draft_check.Checked()
    document = draft_check._parse(path.name, path.read_text(encoding="utf-8"), result)
    errors = list(validator.iter_errors(document))
    assert [(e.json_path, e.message) for e in errors] == [EXPECTED[path.name]]


def _app(menu: str) -> str:
    return (
        "id: draft\nname: Bản nháp\nversion: 0.1.0\n"
        "database:\n  schema: app_draft\n  migrations: schema/migrations\n"
        f"menu:\n{menu}"
    )


MAP_ITEM = "  - id: where\n    label: Bản đồ\n    component: map\n    config: map-layers/where.yaml\n"
# Bản đồ mẫu liên kết tới danh mục `items` của gói mẫu; gói thử ở đây chỉ có bản đồ, nên bỏ liên kết đó.
MAP_EXAMPLE = (
    (EXAMPLES / "map.example.yaml")
    .read_text(encoding="utf-8")
    .replace("    record: { item: items, column: item_id }\n", "")
)
PAGE_ITEM = "  - id: home\n    label: Trang\n    component: page\n    config: pages/home.yaml\n"


def test_complete_draft_has_no_problems_and_files_get_their_menu_component():
    checked = draft_check.check(
        [("app.yaml", _app(MAP_ITEM)), ("map-layers/where.yaml", MAP_EXAMPLE)], CONTRACTS
    )
    assert checked.problems == []
    assert checked.components == {"app.yaml": None, "map-layers/where.yaml": "map"}
    assert checked.owners == {"map-layers/where.yaml": "where"}


def test_config_is_checked_against_the_schema_its_menu_item_names():
    # Nội dung là cấu hình bản đồ, nhưng mục menu khai catalog: kiểm theo catalog, không theo tên thư mục.
    item = MAP_ITEM.replace("component: map", "component: catalog")
    checked = draft_check.check([("app.yaml", _app(item)), ("map-layers/where.yaml", MAP_EXAMPLE)], CONTRACTS)
    assert checked.components["map-layers/where.yaml"] == "catalog"
    assert checked.problems and all(p.path == "map-layers/where.yaml" for p in checked.problems)


def test_missing_extra_and_outside_files_are_problems():
    files = [
        ("app.yaml", _app(MAP_ITEM)),
        ("notes.yaml", "title: x\n"),
        ("../core/keycloak/realm.yaml", "x: 1\n"),
    ]
    checked = draft_check.check(files, CONTRACTS)
    messages = {(p.path, p.message.split(" ")[0]) for p in checked.problems}
    assert ("map-layers/where.yaml", "Mục") in messages
    assert ("notes.yaml", "Bản") in messages
    assert ("../core/keycloak/realm.yaml", "Đường") in messages


def test_component_without_description_is_a_problem():
    item = MAP_ITEM.replace("component: map", "component: tasks")
    checked = draft_check.check([("app.yaml", _app(item)), ("map-layers/where.yaml", "x: 1\n")], CONTRACTS)
    assert any("'tasks'" in p.message for p in checked.problems)
    assert [p.path for p in checked.problems] == ["app.yaml"]
    assert checked.components["map-layers/where.yaml"] is None


def test_duplicate_yaml_key_is_rejected_like_check_fast():
    content = MAP_EXAMPLE + "title: lần hai\n"
    checked = draft_check.check([("app.yaml", _app(MAP_ITEM)), ("map-layers/where.yaml", content)], CONTRACTS)
    assert [p.path for p in checked.problems] == ["map-layers/where.yaml"]
    assert "hai lần" in checked.problems[0].message


def test_yaml_merge_keys_are_read_like_check_fast():
    # check-jsonschema đọc khóa gộp `<<: *neo`; khóa khai cạnh nó đè giá trị gộp vào, không phải khóa trùng.
    merged = "base: &b {x: 1, y: 2}\nuse:\n  <<: *b\n  y: 3\n"
    result = draft_check.Checked()
    assert draft_check._parse("a.yaml", merged, result) == {"base": {"x": 1, "y": 2}, "use": {"x": 1, "y": 3}}
    assert result.problems == []
    assert draft_check._parse("a.yaml", "use:\n  y: 1\n  y: 2\n", result) is None
    assert "hai lần" in result.problems[0].message


def test_only_repeated_ids_are_named_and_missing_ids_are_not_repeats():
    item = "  - id: {id}\n    label: x\n    component: map\n    config: {id}.yaml\n"
    no_id = "  - label: x\n    component: map\n    config: none.yaml\n"
    menu = "".join(item.format(id=i) for i in ("a", "b", "a")) + no_id + no_id
    files = [("app.yaml", _app(menu))] + [(f"{i}.yaml", MAP_EXAMPLE) for i in ("a", "b", "none")]
    messages = [p.message for p in draft_check.check(files, CONTRACTS).problems if "trùng" in p.message]
    assert messages == ["id trong menu và blocks bị trùng: a."]


@pytest.mark.parametrize("item_id", ["[where]", "{x: 1}", "1"], ids=["list", "mapping", "number"])
def test_id_that_is_not_text_is_a_schema_problem_not_a_crash(item_id):
    app = _app(MAP_ITEM.replace("id: where", f"id: {item_id}") + PAGE_ITEM)
    page = "title: Trang\nblocks:\n  - item: where\n"
    files = [("app.yaml", app), ("map-layers/where.yaml", MAP_EXAMPLE), ("pages/home.yaml", page)]
    checked = draft_check.check(files, CONTRACTS)
    assert [p.path for p in checked.problems] == ["app.yaml", "pages/home.yaml"]
    assert checked.problems[0].message.startswith("$.menu[0].id:")


def test_component_that_is_not_text_is_a_schema_problem_not_a_crash():
    app = _app(MAP_ITEM.replace("component: map", "component: [map]") + PAGE_ITEM)
    page = "title: Trang\nblocks:\n  - item: where\n"
    files = [("app.yaml", app), ("map-layers/where.yaml", MAP_EXAMPLE), ("pages/home.yaml", page)]
    checked = draft_check.check(files, CONTRACTS)
    assert any(
        p.path == "app.yaml" and p.message.startswith("$.menu[0].component:") for p in checked.problems
    )


@pytest.mark.parametrize(
    "blocks",
    ["3", "true", "[x, [1], {item: [where]}, {item: where, variant: [list]}]"],
    ids=["number", "boolean", "malformed-blocks"],
)
def test_malformed_page_blocks_are_schema_problems_not_a_crash(blocks):
    files = [
        ("app.yaml", _app(MAP_ITEM + PAGE_ITEM)),
        ("map-layers/where.yaml", MAP_EXAMPLE),
        ("pages/home.yaml", f"title: Trang\nblocks: {blocks}\n"),
    ]
    checked = draft_check.check(files, CONTRACTS)
    assert checked.problems and {p.path for p in checked.problems} == {"pages/home.yaml"}
    assert all(p.message.startswith("$.blocks") for p in checked.problems)


def test_draft_without_app_yaml_stops_early():
    checked = draft_check.check([("map-layers/where.yaml", MAP_EXAMPLE)], CONTRACTS)
    assert [(p.path, p.message) for p in checked.problems] == [("app.yaml", "Bản nháp không có app.yaml.")]


def test_blocks_are_checked_like_menu_items_and_ids_do_not_repeat():
    app = _app(MAP_ITEM) + "blocks:\n" + MAP_ITEM.replace("config: map-layers/where.yaml", "config: b.yaml")
    checked = draft_check.check(
        [("app.yaml", app), ("map-layers/where.yaml", MAP_EXAMPLE), ("b.yaml", "title: x\n")], CONTRACTS
    )
    assert checked.components["b.yaml"] == "map"
    messages = [(p.path, p.message) for p in checked.problems]
    assert ("app.yaml", "id trong menu và blocks bị trùng: where.") in messages
    assert any(path == "b.yaml" for path, _ in messages)


def test_declared_workflow_is_a_file_to_write_not_a_problem():
    app = _app(MAP_ITEM).replace("menu:\n", "workflows:\n  - bpmn/a.bpmn20.xml\nmenu:\n")
    checked = draft_check.check([("app.yaml", app), ("map-layers/where.yaml", MAP_EXAMPLE)], CONTRACTS)
    assert checked.problems == []
    assert [p.path for p in checked.to_write] == ["bpmn/a.bpmn20.xml"]


@pytest.mark.parametrize("name", ["duplicate-menu-id", "missing-config-file"])
def test_invalid_package_of_the_shared_validator_is_rejected(name):
    # Gói mẫu sai của scripts/check-app-manifest.py mà luật áp được cho bản nháp; các gói khác sai ở văn bản
    # cho trợ lý, bản nháp không viết văn bản.
    directory = EXAMPLES / "invalid-packages" / name
    files = [
        (str(p.relative_to(directory)), p.read_text(encoding="utf-8")) for p in directory.rglob("*.yaml")
    ]
    assert draft_check.check(files, CONTRACTS).problems


def _page_script():
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("check_page_config", SCRIPTS / "check-page-config.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PAGE_CASES = [
    {"title": "T", "blocks": [{"item": "nope"}]},
    {"title": "T", "blocks": [{"item": "overview"}]},
    {"title": "T", "blocks": [{"item": "items", "variant": "timeline"}]},
    {"title": "T", "blocks": [{"item": "items", "variant": "kanban"}]},
    {
        "title": "T",
        "blocks": [{"item": "sites", "variant": "list"}, {"item": "reports", "variant": "compact"}],
    },
]


@pytest.mark.parametrize("page", PAGE_CASES)
def test_page_rules_match_check_page_config(page):
    app = yaml.safe_load((EXAMPLES / "app.example.yaml").read_text(encoding="utf-8"))
    entries = app["menu"] + app["blocks"]
    items = {entry["id"]: entry["component"] for entry in entries}
    configs = {
        e["id"]: yaml.safe_load((EXAMPLES / f"{e['component']}.example.yaml").read_text(encoding="utf-8"))
        for e in entries
        if e["component"] in CONTRACTS.components
    }
    script = _page_script()
    expected = script.page_problems(
        page, items, {k: v for k, v in configs.items() if script.variants_of(items[k])}
    )
    assert draft_pages.page_problems(page, items, configs, CONTRACTS) == expected


def _script(name: str):
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _AnyRole:
    def __eq__(self, other):
        return True

    __hash__ = None


class _EveryTable(dict):
    """Quyền Hasura mà ở mọi bảng, mọi vai trò đọc được mọi cột và mọi dòng của đơn vị: với bảng quyền
    này, hai script chỉ còn báo những luật không cần quyền, đúng phần bản nháp chép."""

    def __contains__(self, key):
        return True

    def __getitem__(self, key):
        allowed = {"columns": "*", "filter": {"tenant_id": {"_eq": "X-Hasura-Tenant-Id"}}}
        return {"select_permissions": [{"role": _AnyRole(), "permission": allowed}]}


def _example_package() -> tuple[dict, dict]:
    """Mục (id tới mục) và cấu hình của gói mẫu trong contracts/examples/, thêm một mục theo dõi hồ sơ."""
    app = yaml.safe_load((EXAMPLES / "app.example.yaml").read_text(encoding="utf-8"))
    entries = app["menu"] + app["blocks"] + [{"id": "track", "component": "cases"}]
    configs = {
        e["id"]: yaml.safe_load((EXAMPLES / f"{e['component']}.example.yaml").read_text(encoding="utf-8"))
        for e in entries
    }
    return {e["id"]: e for e in entries}, configs


def _script_links(entries: dict, configs: dict) -> list[tuple[str, str]]:
    # Cùng vòng lặp như main() của hai script, bỏ phần đọc tệp và preset_problems (luật đó chỉ cần quyền).
    record, drill = _script("check-record-blocks"), _script("check-drilldown")
    context = {"tables": _EveryTable(), "fields": {}}
    found = []
    for name, config in configs.items():
        component = entries[name]["component"]
        errors = []
        if component == "catalog":
            errors += record.catalog_problems(config, entries, configs, context)
        for where, link, roles, source in record.links_of(component, config):
            if link is None:
                errors.append(f"{where}: record chỉ dùng với nguồn graphql")
            else:
                errors += [
                    f"{where}: {e}" for e in record.link_problems(link, roles, source, entries, _EveryTable())
                ]
        if component == "dashboard":
            errors += drill.card_problems(config, entries, configs, _EveryTable())
        found += [(name, error) for error in errors]
    return found


def _with_block(block: dict) -> tuple[str, dict]:
    catalog = yaml.safe_load((EXAMPLES / "catalog.example.yaml").read_text(encoding="utf-8"))
    catalog["detail"]["blocks"] = [block]
    return "items", catalog


def _with_card(source: dict, role: str = "user") -> tuple[str, dict]:
    panel = {
        "id": "t",
        "title": "Tổng",
        "description": "Số.",
        "role": role,
        "graphql": {"field": "app_example_totals"},
    }
    panel["cards"] = [{"column": "n", "label": "Số", "description": "Đếm.", "source": source}]
    return "reports", {"title": "Tổng quan", "panels": [panel]}


WORKFLOW_PANEL = {
    "id": "cases",
    "title": "Hồ sơ",
    "description": "Số hồ sơ theo bước.",
    "workflow": {"process": "approval", "counts": "tenant"},
    "chart": {
        "type": "bar",
        "x": {"column": "step", "label": "Bước"},
        "y": [{"column": "open", "label": "Mở"}],
    },
}
MAP_LAYER = {
    "id": "sites",
    "label": "Điểm",
    "source": "app_example_sites",
    "latitude": "lat",
    "longitude": "lon",
}

LINK_CASES = {
    "examples": (None, None),
    "missing-item": _with_block({"item": "nope"}),
    "page-in-detail": _with_block({"item": "overview"}),
    "wrong-variant": _with_block({"item": "sites", "variant": "kanban"}),
    "attach-not-filtering": _with_block(
        {"item": "ask", "attach": {"source": "app_example_items", "column": "id"}}
    ),
    "attach-other-source": _with_block(
        {"item": "sites", "attach": {"source": "app_example_parts", "column": "id"}}
    ),
    "attach-core-variable": _with_block(
        {"item": "track", "attach": {"source": "core-approval", "column": "initiator"}}
    ),
    "record-not-catalog": (
        "sites",
        {"title": "Bản đồ", "layers": [{**MAP_LAYER, "record": {"item": "reports"}}]},
    ),
    "record-on-workflow": (
        "reports",
        {
            "title": "T",
            "panels": [{**WORKFLOW_PANEL, "chart": {**WORKFLOW_PANEL["chart"], "record": {"item": "items"}}}],
        },
    ),
    "card-not-catalog": _with_card({"item": "reports", "preset": "retired"}),
    "card-missing-preset": _with_card({"item": "items", "preset": "gone"}),
    "card-other-role": _with_card({"item": "items", "preset": "retired"}, role="clerk"),
    "card-on-workflow": (
        "reports",
        {
            "title": "T",
            "panels": [{**WORKFLOW_PANEL, "cards": [{"column": "n", "source": {"item": "items"}}]}],
        },
    ),
}


@pytest.mark.parametrize("case", sorted(LINK_CASES))
def test_link_rules_match_check_record_blocks_and_check_drilldown(case):
    entries, configs = _example_package()
    name, config = LINK_CASES[case]
    if name is not None:
        configs[name] = config
    items = {name: entry["component"] for name, entry in entries.items()}
    expected = _script_links(entries, configs)
    assert (case == "examples") == (expected == [])
    assert draft_links.link_problems(items, configs, CONTRACTS) == expected


def test_detail_block_to_a_missing_item_is_a_problem_of_the_catalog_file():
    catalog = yaml.safe_load((EXAMPLES / "catalog.example.yaml").read_text(encoding="utf-8"))
    catalog["detail"]["blocks"] = [{"item": "khong-co"}]
    item = "  - id: items\n    label: Danh mục\n    component: catalog\n    config: catalogs/items.yaml\n"
    files = [("app.yaml", _app(item)), ("catalogs/items.yaml", yaml.safe_dump(catalog, allow_unicode=True))]
    checked = draft_check.check(files, CONTRACTS)
    title = catalog["title"]
    assert [(p.path, p.message) for p in checked.problems] == [
        ("catalogs/items.yaml", f"{title}: khối 1: không có mục 'khong-co' trong menu hay blocks của gói")
    ]
