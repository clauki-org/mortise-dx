# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần giao diện mặc định của bộ sinh mô hình (ADR 0088): app.yaml, danh mục (contracts/catalog.schema.json)
# và biểu mẫu (contracts/form.schema.json) cho từng thực thể của model.yaml. scripts/model_gen.py gọi
# configs() rồi ghi tệp; make check-fast đưa kết quả qua đúng các bước kiểm của mọi gói (scripts/contracts.sh
# package). Vai trò của biểu mẫu là vai trò thấp nhất có quyền ghi, để Hasura quyết định dòng nào, như quyền
# sinh ở scripts/model_hasura.py.

import model_assistant
import model_dashboard
import model_validate

ROLES = ("user", "manager", "tenant_admin")
FORM_TYPES = {
    "text": {"type": "string", "max_length": 200},
    "long_text": {"type": "string", "multiline": True, "max_length": 4000},
    "code": {"type": "string", "max_length": 50},
    "integer": {"type": "integer"},
    "decimal": {"type": "number"},
    "boolean": {"type": "boolean"},
    "date": {"type": "date"},
    "choice": {"type": "choice"},
}
CATALOG_TYPES = {"integer": "number", "decimal": "number", "date": "date"}
LIST_COLUMNS = 5


def schema_of(model: dict) -> str:
    return "app_" + model["id"].replace("-", "_")


def slug(code: str) -> str:
    return code.replace("_", "-")


def lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def writer(model: dict, entity: dict) -> str | None:
    """Vai trò thấp nhất ghi được thực thể (thêm và sửa cùng mức); tenant_admin luôn được."""
    access = model_validate.effective_access(model, entity)
    return next((r for r in ROLES if r == "tenant_admin" or access[r]["write"] != "none"), None)


def form_field(field: dict) -> dict:
    result = {"name": field["id"], "label": field["label"]} | FORM_TYPES[field["type"]]
    # Biểu mẫu hiểu required của boolean là "phải đánh dấu"; cột boolean luôn có giá trị nên không đòi.
    if field["type"] == "code" or (field.get("required") and field["type"] != "boolean"):
        result["required"] = True
    if field["type"] == "choice":
        result["choices"] = [{"value": c["id"], "label": c["label"]} for c in field["choices"]]
    if "help" in field:
        result["help"] = field["help"]
    return result


def relation_field(model: dict, relation: dict) -> dict:
    target = model_validate.entity_by_id(model, relation["entity"])
    source = {
        "table": f"{schema_of(model)}_{target['id']}",
        "value": "id",
        "label": model_validate.title_field(target),
    }
    result = {"name": relation["id"] + "_id", "label": relation["label"], "type": "choice", "source": source}
    if relation["kind"] == "part_of" or relation.get("required"):
        result["required"] = True
    return result


def form_fields(model: dict, entity: dict, skip: set[str], movable_only: bool = False) -> list[dict]:
    fields = [
        relation_field(model, r)
        for r in entity.get("relations", [])
        if r["id"] + "_id" not in skip and not (movable_only and r["kind"] == "part_of")
    ]
    return fields + [form_field(f) for f in entity["fields"]]


def form(model: dict, entity: dict, fields: list[dict], submit: dict, role: str, done: dict) -> dict:
    result = {
        "title": f"Thêm {lower_first(entity['label'])}",
        "fields": fields,
        "submit": submit,
        "done": done,
    }
    if role != "user":
        result = {"title": result["title"], "role": role} | result
    return result


def catalog_fields(model: dict, entity: dict) -> list[dict]:
    fields = []
    for field in entity["fields"]:
        item = {"name": field["id"], "label": field["label"]}
        if field["type"] in CATALOG_TYPES:
            item["type"] = CATALOG_TYPES[field["type"]]
        if field["type"] == "choice":
            item["choices"] = [{"value": c["id"], "label": c["label"]} for c in field["choices"]]
        fields.append(item)
    for relation in entity.get("relations", []):
        target = model_validate.entity_by_id(model, relation["entity"])
        fields.append(
            {"name": f"{relation['id']}.{model_validate.title_field(target)}", "label": relation["label"]}
        )
    return fields + [
        {"name": "created_by_name", "label": "Người tạo"},
        {"name": "created_at", "label": "Ngày tạo", "type": "datetime"},
    ]


def list_config(entity: dict) -> dict:
    fields = entity["fields"]
    result = {"columns": [f["id"] for f in fields if f["type"] != "long_text"][:LIST_COLUMNS]}
    if not result["columns"]:
        result["columns"] = [fields[0]["id"]]
    if search := [f["id"] for f in fields if f["type"] in ("text", "code")]:
        result["search"] = search
    if filters := [f["id"] for f in fields if f["type"] == "choice"]:
        result["filters"] = filters
    return result


def children(model: dict, parent: dict) -> list[dict]:
    result, seen = [], set()
    for entity in model["entities"]:
        for relation in entity.get("relations", []):
            if relation["entity"] != parent["id"]:
                continue
            child_id = (
                slug(entity["id"])
                if slug(entity["id"]) not in seen
                else slug(f"{entity['id']}_{relation['id']}")
            )
            seen.add(child_id)
            via = relation["id"] + "_id"
            child = {
                "id": child_id,
                "label": entity["label"],
                "via": via,
                "source": f"{schema_of(model)}_{entity['id']}",
                "fields": catalog_fields(model, entity),
                "list": {"columns": list_config(entity)["columns"]},
                "detail": {"title": model_validate.title_field(entity)},
            }
            role = writer(model, entity)
            submit = {"label": "Thêm", "insert": child["source"]}
            fields = form_fields(model, entity, {via})
            child["add"] = {
                "label": f"Thêm {lower_first(entity['label'])}",
                "form": form(model, entity, fields, submit, role, {"message": "Đã thêm."}),
            }
            result.append(child)
    return result


def catalog(model: dict, entity: dict) -> dict:
    source = f"{schema_of(model)}_{entity['id']}"
    listing = list_config(entity) | {
        "actions": [{"form": slug(entity["id"]) + "-new", "label": f"Thêm {lower_first(entity['label'])}"}]
    }
    detail: dict = {"title": model_validate.title_field(entity)}
    role = writer(model, entity)
    edit = form(
        model,
        entity,
        form_fields(model, entity, set(), movable_only=True),
        {"label": "Lưu", "update": source, "version": "updated_at"},
        role,
        {"message": "Đã lưu."},
    )
    edit["title"] = f"Sửa {lower_first(entity['label'])}"
    detail["edit"] = {"label": "Sửa", "form": edit}
    if found := children(model, entity):
        detail["children"] = found
    return {
        "title": entity["label"],
        "source": source,
        "key": "id",
        "fields": catalog_fields(model, entity),
        "list": listing,
        "detail": detail,
    }


def menu(model: dict) -> list[dict]:
    items = []
    for entity in model["entities"]:
        items.append(
            {
                "id": slug(entity["id"]),
                "label": entity["label"],
                "component": "catalog",
                "config": f"catalog/{entity['id']}.yaml",
                "icon": "list",
            }
        )
    items += model_dashboard.menu_items(model) + model_assistant.menu_items(model)
    for entity in model["entities"]:
        item = {
            "id": slug(entity["id"]) + "-new",
            "label": f"Thêm {lower_first(entity['label'])}",
            "component": "form",
            "config": f"forms/{entity['id']}.yaml",
            "icon": "form",
        }
        role = writer(model, entity)
        if role != "user":
            item["roles"] = [role]
        items.append(item | {"on_menu": False})
    return items


def app(model: dict) -> dict:
    result = {"id": model["id"], "name": model["name"]}
    if "icon" in model:
        result["icon"] = model["icon"]
    result["version"] = f"0.{model['model_version']}.0"
    if "description" in model:
        result["description"] = model["description"]
    return result | {
        "database": {"schema": schema_of(model), "migrations": "schema/migrations"},
        "hasura": "hasura",
        "semantics": model_assistant.SEMANTICS,
        "menu": menu(model),
    }


def configs(model: dict) -> dict[str, dict]:
    files = {"app.yaml": app(model)} | model_dashboard.configs(model) | model_assistant.configs(model)
    for entity in model["entities"]:
        files[f"catalog/{entity['id']}.yaml"] = catalog(model, entity)
        role = writer(model, entity)
        submit = {"label": "Thêm", "insert": f"{schema_of(model)}_{entity['id']}"}
        done = {"message": f"Đã thêm {lower_first(entity['label'])}.", "menu": slug(entity["id"])}
        files[f"forms/{entity['id']}.yaml"] = form(
            model, entity, form_fields(model, entity, set()), submit, role, done
        )
    return files
