# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Luật nối giữa các mục của bản nháp cấu hình gói (ADR 0071), chép phần chỉ cần YAML của gói từ hai bộ kiểm
# gói: scripts/check-record-blocks.py (khối trong chi tiết dòng của danh mục, liên kết record tới chi tiết
# dòng; ADR 0068) và scripts/check-drilldown.py (thẻ số trỏ về điều kiện có tên của danh mục; ADR 0072). Phần
# cần quyền Hasura hay BPMN của gói (cột đọc được, trường của bước, vai trò thấy mọi dòng) không làm ở đây vì
# bản nháp chưa có những phần đó. draft_cross.py gọi hàm này với cấu hình đã qua schema, như check-fast chạy
# script sau schema; tests/test_draft_check.py đối chiếu kết quả với chính hai script, nên sửa một bên thì
# kiểm thử báo.

from .draft_contracts import Contracts

# Thành phần biết thêm điều kiện của dòng đang xem vào truy vấn, như check-record-blocks.py.
ATTACHABLE = ("catalog", "map", "dashboard", "cases")
# Biến do lõi đặt: workflow-api không cho lọc hồ sơ theo chúng, như check-record-blocks.py.
RESERVED = {"initiator", "initiatorName", "tenant", "idempotencyKey"}
RESERVED_PREFIX = "authority_"


def link_problems(
    items: dict[str, str], configs: dict[str, dict], contracts: Contracts
) -> list[tuple[str, str]]:
    """Lỗi (id mục, lời báo) của mọi mục; `items`: id tới thành phần; `configs`: cấu hình đã qua schema."""
    found = []
    for name, config in configs.items():
        component = items[name]
        errors = []
        if component == "catalog":
            errors += catalog_problems(config, items, configs, contracts)
        for where, record in links_of(component, config):
            if record is None:
                errors.append(f"{where}: record chỉ dùng với nguồn graphql")
            elif items.get(record["item"]) != "catalog":
                errors.append(f"{where}: record.item '{record['item']}' không phải mục danh mục của gói")
        if component == "dashboard":
            errors += card_problems(config, items, configs)
        found += [(name, error) for error in errors]
    return found


def catalog_problems(catalog: dict, items: dict, configs: dict, contracts: Contracts) -> list[str]:
    errors = []
    for label, node in _nodes_of(catalog, catalog["title"]):
        for index, block in enumerate(node.get("detail", {}).get("blocks", []), start=1):
            problems = block_problems(block, items, configs, contracts)
            errors += [f"{label}: khối {index}: {problem}" for problem in problems]
    return errors


def block_problems(block: dict, items: dict, configs: dict, contracts: Contracts) -> list[str]:
    name = block["item"]
    component = items.get(name)
    if component is None:
        return [f"không có mục '{name}' trong menu hay blocks của gói"]
    if component == "page":
        return [f"mục '{name}' là một trang; trong chi tiết dòng chỉ đặt thành phần"]
    problems = []
    variant = block.get("variant")
    described = contracts.components.get(component)
    allowed = list((described.properties if described else {}).get("variant", {}).get("enum", []))
    if variant is not None and variant not in allowed:
        choice = ", ".join(allowed) if allowed else "thành phần này chưa có kiểu nào, bỏ variant"
        problems.append(f"{component} không có kiểu '{variant}' ({choice})")
    # Cấu hình của mục bị thiếu hay sai schema thì lỗi đó đã được báo; đọc nguồn từ nó chỉ thêm lỗi giả.
    if "attach" in block and (component not in ATTACHABLE or name in configs):
        problems += _attach_problems(component, configs.get(name, {}), block["attach"])
    return problems


def _attach_problems(component: str, config: dict, attach: dict) -> list[str]:
    if component not in ATTACHABLE:
        return [f"{component} không lọc được theo dòng đang xem, bỏ attach"]
    sources = _sources_of(component, config)
    source, column = attach["source"], attach["column"]
    if source not in sources:
        choice = ", ".join(sorted(sources)) or "khối không có nguồn nào"
        return [f"attach.source '{source}' không phải nguồn của khối ({choice})"]
    if component == "cases" and (column in RESERVED or column.startswith(RESERVED_PREFIX)):
        return [f"attach.column: '{column}' là biến do lõi đặt, người lập không thấy nên không lọc được"]
    return []


def _sources_of(component: str, config: dict) -> set[str]:
    if component == "catalog":
        return {config["source"]}
    if component == "map":
        return {layer["source"] for layer in config.get("layers", [])}
    if component == "dashboard":
        return {panel["graphql"]["field"] for panel in config.get("panels", []) if "graphql" in panel}
    return set(config.get("processes", []))


def _nodes_of(node: dict, label: str):
    yield label, node
    for child in node.get("detail", {}).get("children", []):
        yield from _nodes_of(child, f"{label} > {child['label']}")


def links_of(component: str, config: dict):
    """Liên kết tới chi tiết dòng của một mục: (chỗ khai, record), record None khi nguồn không là graphql."""
    if component == "map":
        for layer in config.get("layers", []):
            if "record" in layer:
                yield f"lớp '{layer['id']}'", layer["record"]
    if component == "dashboard":
        for panel in config.get("panels", []):
            record = (panel.get("chart") or {}).get("record")
            if record is not None:
                yield f"khối '{panel['id']}'", record if "graphql" in panel else None


def card_problems(dashboard: dict, items: dict, configs: dict) -> list[str]:
    errors = []
    for panel in dashboard.get("panels") or []:
        for card in panel.get("cards") or []:
            link = card.get("source")
            if link is None:
                continue
            at = f"khối '{panel['id']}': thẻ '{card['column']}': source"
            if "graphql" not in panel:
                errors.append(f"{at} chỉ dùng với nguồn graphql")
                continue
            errors += [f"{at}: {problem}" for problem in _source_problems(panel, link, items, configs)]
    return errors


def _source_problems(panel: dict, link: dict, items: dict, configs: dict) -> list[str]:
    if items.get(link["item"]) != "catalog":
        return [f"item '{link['item']}' không phải mục danh mục của gói"]
    catalog = configs.get(link["item"])
    if catalog is None:
        return []  # Danh mục thiếu hay sai schema: lỗi đó đã được báo.
    preset = (catalog.get("presets") or {}).get(link["preset"])
    if preset is None:
        return [f"preset '{link['preset']}' không có trong presets của '{link['item']}'"]
    role, own = preset.get("role", "user"), panel.get("role", "user")
    if role != own:
        return [
            f"vai trò của preset '{role}' khác vai trò của khối '{own}'; người thấy số phải mở được danh sách"
        ]
    return []
