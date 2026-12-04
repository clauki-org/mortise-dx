# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần của bộ kiểm độc lập (scripts/check-model-package.py, ADR 0088) cho bảng điều hành, trợ lý hỏi dữ liệu
# và lớp ngữ nghĩa của gói sinh từ mô hình. Không dùng mã của bộ sinh: ai đọc được bảng hay view nào suy thẳng
# từ model.yaml, rồi đòi mọi mục của app.yaml không đưa bảng, view hay cột tới vai trò mà mô hình không cho
# đọc. Kiểm theo quyền Hasura đã có ở scripts/check-dashboard-config.py, check-assistant-data.py,
# check-semantics.py; ở đây so với mô hình, để bộ sinh mở quyền ở cả hai phía cùng lúc vẫn bị bắt.

import os

import yaml

SYSTEM = ["id", "tenant_id", "created_by", "created_by_name", "created_at", "updated_at"]
# Tập dòng của lớp ngữ nghĩa ứng với mức đọc của mô hình; "của tôi" không bao giờ là cả đơn vị.
ROWSET = {"own": "assigned_to_me", "unit": "whole_unit"}


def _read(path: str):
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


def objects(model: dict, schema: str, levels: dict) -> dict[str, tuple[dict, set[str]]]:
    """Trường gốc GraphQL của mỗi bảng, view của mô hình: mức đọc theo vai trò và cột có trong nó."""
    prefix = schema + "_"
    found = {}
    for entity in model["entities"]:
        access = {role: level["read"] for role, level in levels[entity["id"]][0].items()}
        columns = {f["id"] for f in entity["fields"]} | {r["id"] + "_id" for r in entity.get("relations", [])}
        found[prefix + entity["id"]] = (access | {"tenant_admin": "unit"}, columns | set(SYSTEM) | {"custom"})
    for measure in model.get("measures", []):
        access = {role: level["read"] for role, level in levels[measure["entity"]][0].items()}
        # View số đo là số của cả đơn vị: vai trò chỉ đọc dòng "của tôi" không đọc được nó.
        access = {role: "unit" for role, level in access.items() if level == "unit"} | {
            "tenant_admin": "unit"
        }
        group = measure.get("group_by", {})
        middle = {group["field"]} if "field" in group else {"month"} if "month" in group else set()
        found[prefix + measure["id"]] = (access, {"tenant_id", "value"} | middle)
    return found


def _reads(known: dict, field: str, role: str) -> str:
    return known[field][0].get(role, "none") if field in known else "none"


def _panel_columns(panel: dict) -> set[str]:
    source, chart = panel.get("graphql") or {}, panel.get("chart") or {}
    names = {c["column"] for c in panel.get("cards", [])}
    names |= {(panel.get("gauge") or {}).get(k) for k in ("value", "limit", "percent")} - {None}
    if chart:
        names |= {chart["x"]["column"]} | {y["column"] for y in chart["y"]}
        names |= {d["column"] for d in chart.get("details", [])}
    names |= {o["column"] for o in source.get("order_by", [])}
    return names | ({source["where"]["field"]} if source.get("where") else set())


def _roles(panel: dict) -> list[str]:
    """role của khối: một tên hay danh sách theo thứ tự ưu tiên (contracts/dashboard.schema.json), bỏ
    trống là user."""
    role = panel.get("role", "user")
    return [role] if isinstance(role, str) else list(role)


def dashboard_problems(item: dict, config: dict, known: dict) -> list[str]:
    problems, readable = [], set()
    for panel in config.get("panels", []):
        field = (panel.get("graphql") or {}).get("field")
        if field is None:
            continue
        where = f"bảng điều hành '{item['id']}', khối '{panel['id']}'"
        # Khối chạy bằng bất kỳ vai trò nào trong danh sách, nên từng vai trò phải đọc được view theo mô hình.
        roles = _roles(panel)
        denied = [role for role in roles if _reads(known, field, role) == "none"]
        problems += [f"{where}: vai trò {role} không đọc được {field} theo mô hình" for role in denied]
        if denied:
            continue
        readable.update(roles)
        if extra := sorted(_panel_columns(panel) - known[field][1]):
            problems.append(f"{where}: cột {', '.join(extra)} không có trong {field}")
    # Mục không khai roles hiện cho mọi người (vai trò user).
    for role in item.get("roles") or ["user"]:
        if role not in readable:
            problems.append(
                f"bảng điều hành '{item['id']}': mục hiện cho {role} mà không khối nào {role} đọc được"
            )
    return problems


def assistant_problems(item: dict, config: dict, known: dict) -> list[str]:
    # Mục `data` chạy bằng vai trò user (ADR 0027).
    problems = []
    for source in (config.get("data") or {}).get("sources", []):
        field, where = source["field"], f"trợ lý '{item['id']}'"
        if _reads(known, field, "user") == "none":
            problems.append(f"{where}: nguồn {field} mà vai trò user không đọc được theo mô hình")
            continue
        if extra := sorted({c["name"] for c in source["columns"]} - known[field][1]):
            problems.append(f"{where}: cột {', '.join(extra)} không có trong {field}")
    return problems


def semantics_problems(layer: dict, known: dict) -> list[str]:
    problems = []
    for entity in layer.get("entities", []):
        field, where = entity["source"], f"lớp ngữ nghĩa, thực thể '{entity['id']}'"
        for role, rowset in entity["rowsets"].items():
            level = _reads(known, field, role)
            if ROWSET.get(level) != rowset:
                problems.append(f"{where}: {role} khai {rowset}, mô hình cho {field} mức đọc {level}")
        used = {c["name"] for c in entity.get("columns", [])} | {entity["scope_column"]}
        used |= {d["column"] for d in entity.get("dimensions", [])}
        used |= {t["column"] for t in entity.get("time_fields", [])}
        used |= {m[k] for m in entity["measures"] for k in ("column", "count_column") if k in m}
        if field in known and (extra := sorted(used - known[field][1])):
            problems.append(f"{where}: cột {', '.join(extra)} không có trong {field}")
    return problems


def problems(package: str, schema: str, model: dict, levels: dict) -> list[str]:
    known = objects(model, schema, levels)
    app = _read(os.path.join(package, "app.yaml"))
    found = []
    for item in app.get("menu", []) + app.get("blocks", []):
        check = {"dashboard": dashboard_problems, "assistant": assistant_problems}.get(item["component"])
        if check:
            found += check(item, _read(os.path.join(package, item["config"])) or {}, known)
    if app.get("semantics"):
        found += semantics_problems(_read(os.path.join(package, app["semantics"])), known)
    return found
