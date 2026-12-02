# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Trợ lý hỏi dữ liệu của bộ sinh mô hình (ADR 0088): lớp ngữ nghĩa (contracts/semantics.schema.json,
# ADR 0084) và mục trợ lý có `data` (contracts/assistant.schema.json, ADR 0027) cho gói sinh từ model.yaml.
# Tập dòng của từng vai trò suy từ mức đọc của mô hình: "của tôi" là assigned_to_me (dòng do chính người hỏi
# tạo), "cả đơn vị" là whole_unit; view số đo chỉ có whole_unit cho vai trò đọc cả đơn vị, như quyền ở
# scripts/model_hasura.py. Mục `data` chạy bằng vai trò user (data_run.py), nên chỉ khai bảng và view mà user
# đọc được. make check-fast đối chiếu kết quả với quyền Hasura (scripts/check-semantics.py,
# scripts/check-assistant-data.py) và với mô hình (scripts/check-model-package.py).

import model_validate

SEMANTICS = "assistant/semantics.yaml"
CONFIG = "assistant/ask-data.yaml"
MENU_ID = "ask-data"
ROWSET = {"own": "assigned_to_me", "unit": "whole_unit"}
MAX_ROWS = 50
# Trần số nguồn và câu mẫu của contracts/assistant.schema.json.
MAX_SOURCES = 20


def _schema(model: dict) -> str:
    return "app_" + model["id"].replace("-", "_")


def _slug(code: str) -> str:
    return code.replace("_", "-")


def _lower(text: str) -> str:
    return text[:1].lower() + text[1:]


def _field(entity: dict, field_id: str) -> dict:
    return next(f for f in entity["fields"] if f["id"] == field_id)


def _values(field: dict) -> list[dict]:
    return [{"value": c["id"], "label": c["label"]} for c in field["choices"]]


def _shown(entity: dict) -> list[dict]:
    # Văn bản dài không hợp bảng kết quả; vẫn đọc được qua danh mục.
    return [f for f in entity["fields"] if f["type"] != "long_text"]


def entity_semantics(model: dict, entity: dict) -> dict:
    levels = model_validate.readers(model, entity["id"])
    result = {
        "id": _slug(entity["id"]),
        "label": entity["label"],
        "source": f"{_schema(model)}_{entity['id']}",
        "scope_column": "tenant_id",
        "rowsets": {role: ROWSET[level] for role, level in levels.items()},
        "columns": [{"name": f["id"], "label": f["label"]} for f in _shown(entity)],
    }
    choices = [f for f in entity["fields"] if f["type"] == "choice"]
    if choices:
        result["dimensions"] = [
            {"id": _slug(f["id"]), "label": f["label"], "column": f["id"], "values": _values(f)}
            for f in choices
        ]
    dates = [f for f in entity["fields"] if f["type"] == "date"]
    if dates:
        result["time_fields"] = [
            {"id": _slug(f["id"]), "label": f["label"], "column": f["id"]} for f in dates
        ]
    # Mã số đo ghép từ mã thực thể và "dong": mã thực thể là duy nhất, nên số đo cùng mã luôn cùng nhãn.
    result["measures"] = [
        {"id": f"{_slug(entity['id'])}-dong", "label": f"Số {_lower(entity['label'])}", "kind": "rows"}
    ]
    return result


def measure_semantics(model: dict, measure: dict) -> dict:
    entity = model_validate.entity_by_id(model, measure["entity"])
    result = {
        "id": _slug(measure["id"]),
        "label": measure["label"],
        "source": f"{_schema(model)}_{measure['id']}",
        "scope_column": "tenant_id",
        "rowsets": {role: "whole_unit" for role in model_validate.measure_readers(model, measure)},
        "aggregate_only": True,
    }
    group = measure.get("group_by", {})
    if "field" in group:
        field = _field(entity, group["field"])
        result["dimensions"] = [
            {
                "id": _slug(field["id"]),
                "label": field["label"],
                "column": field["id"],
                "values": _values(field),
            }
        ]
    if "month" in group:
        result["time_fields"] = [{"id": "thang", "label": "Tháng", "column": "month"}]
    number = {
        "id": f"{_slug(measure['id'])}-so",
        "label": measure["label"],
        "kind": "column",
        "column": "value",
    }
    # Trung bình của nhiều nhóm không cộng được; đếm và tổng thì cộng được.
    if group and measure["kind"] != "avg":
        number["combine"] = "sum"
    result["measures"] = [number]
    return result


def semantics(model: dict) -> dict:
    entities = [entity_semantics(model, e) for e in model["entities"]]
    entities += [measure_semantics(model, m) for m in model.get("measures", [])]
    return {"unit_noun": "đơn vị", "entities": entities}


def _column(field: dict) -> dict:
    description = field.get("help", field["label"])
    if field["type"] == "choice":
        description += ". Giá trị: " + ", ".join(f"{c['id']} là {c['label']}" for c in field["choices"])
    elif field["type"] == "date":
        description += ", dạng năm-tháng-ngày"
    return {"name": field["id"], "label": field["label"], "description": description}


def _entity_source(model: dict, entity: dict) -> dict:
    result = {
        "field": f"{_schema(model)}_{entity['id']}",
        "label": entity["label"],
        "description": f"Mỗi {_lower(entity['label'])} một dòng, trong phạm vi bạn được xem.",
        "columns": [_column(f) for f in _shown(entity)],
    }
    relations = [
        {"name": r["id"], "label": r["label"], "source": f"{_schema(model)}_{r['entity']}"}
        for r in entity.get("relations", [])
    ]
    return result | ({"relations": relations} if relations else {})


def _measure_source(model: dict, measure: dict) -> dict:
    entity = model_validate.entity_by_id(model, measure["entity"])
    group = measure.get("group_by", {})
    columns = []
    if "field" in group:
        columns.append(_column(_field(entity, group["field"])))
    if "month" in group:
        columns.append(
            {"name": "month", "label": "Tháng", "description": "Ngày đầu của tháng, dạng năm-tháng-ngày"}
        )
    columns.append(
        {"name": "value", "label": measure["label"], "description": f"{measure['label']} của cả đơn vị"}
    )
    return {
        "field": f"{_schema(model)}_{measure['id']}",
        "label": measure["label"],
        "description": f"{measure['label']}, tính sẵn cho cả đơn vị.",
        "columns": columns,
    }


def _query(field: str, columns: list[str], order: str | None) -> str:
    sort = f"order_by: {{{order}: asc}}, " if order else ""
    lines = [f"{{\n  {field}({sort}limit: {MAX_ROWS}) {{"] + [f"    {c}" for c in columns] + ["  }\n}\n"]
    return "\n".join(lines)


def assistant(model: dict) -> dict:
    # Nguồn của thực thể trước, rồi view số đo mà user đọc được; quan hệ chỉ trỏ tới nguồn đã khai.
    sources = [_entity_source(model, e) for e in model["entities"]]
    examples = []
    for entity, source in zip(model["entities"], sources, strict=True):
        names = [c["name"] for c in source["columns"]]
        examples.append(
            {
                "id": _slug(entity["id"]),
                "question": f"Có những {_lower(entity['label'])} nào?",
                "query": _query(source["field"], names, model_validate.title_field(entity)),
            }
        )
    for measure in model.get("measures", []):
        if "user" not in model_validate.measure_readers(model, measure):
            continue
        source = _measure_source(model, measure)
        sources.append(source)
        names = [c["name"] for c in source["columns"]]
        question = f"{measure['label']} là bao nhiêu?"
        examples.append(
            {"id": _slug(measure["id"]), "question": question, "query": _query(source["field"], names, None)}
        )
    return {
        "intro": f"Hỏi về dữ liệu của {_lower(model['name'])}: danh sách và số liệu, trong phạm vi tài khoản "
        "của bạn.",
        "data": {"max_rows": MAX_ROWS, "sources": sources[:MAX_SOURCES], "examples": examples[:MAX_SOURCES]},
    }


def menu_items(model: dict) -> list[dict]:
    return [
        {"id": MENU_ID, "label": "Hỏi dữ liệu", "component": "assistant", "config": CONFIG, "icon": "chat"}
    ]


def configs(model: dict) -> dict[str, dict]:
    return {SEMANTICS: semantics(model), CONFIG: assistant(model)}
