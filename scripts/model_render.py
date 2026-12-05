# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần giao diện mặc định của bộ sinh mô hình (ADR 0088): app.yaml, danh mục (contracts/catalog.schema.json)
# và biểu mẫu (contracts/form.schema.json) cho từng thực thể của model.yaml. scripts/model_gen.py gọi
# configs() rồi ghi tệp; make check-fast đưa kết quả qua đúng các bước kiểm của mọi gói
# (scripts/contracts.sh package). Danh mục và biểu mẫu sửa khai mọi vai trò có quyền, vai trò thấy cả đơn vị
# trước ([manager, tenant_admin, user]): giao diện chạy bằng vai trò đầu tiên mà token có, nên người duyệt
# và quản trị đơn vị đọc, sửa mọi dòng của đơn vị, cán bộ chỉ dòng của mình; Hasura quyết định dòng nào
# (scripts/model_hasura.py). Biểu mẫu thêm chạy bằng user khi user ghi được. Trường có `write` hẹp hơn vai
# trò của biểu mẫu mang `roles`: vai trò ngoài danh sách không thấy trường.

import model_assistant
import model_dashboard
import model_validate

# Vai trò thấy nhiều dòng hơn đứng trước: danh sách chạy bằng vai trò đầu tiên mà token có, mà mọi tài khoản
# đều có user.
ROLES = ("manager", "tenant_admin", "user")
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


def slug(code: str) -> str:
    return code.replace("_", "-")


def lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def writers(model: dict, entity: dict) -> list[str]:
    """Vai trò ghi được thực thể (thêm và sửa cùng mức) theo thứ tự ROLES; tenant_admin luôn được."""
    access = model_validate.effective_access(model, entity)
    return [r for r in ROLES if r == "tenant_admin" or access[r]["write"] != "none"]


def readers(model: dict, entities: list[dict]) -> list[str]:
    """Vai trò đọc được mọi thực thể trong danh sách (danh mục và các bảng con của nó) theo thứ tự ROLES."""
    found = [model_validate.readers(model, entity["id"]) for entity in entities]
    return [r for r in ROLES if all(r in roles for roles in found)]


def declared(roles: list[str]) -> list[str] | None:
    """Vai trò khai cho biểu mẫu thêm, mục menu: None khi user được, vì mọi tài khoản đều có vai trò user.
    Keycloak không gộp manager vào tenant_admin, nên chỉ khai vai trò thấp nhất thì quản trị đơn vị không
    thấy biểu mẫu dù Hasura cho ghi."""
    return None if "user" in roles else roles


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
        "table": f"{model_validate.schema_of(model)}_{target['id']}",
        "value": "id",
        "label": model_validate.title_field(target),
    }
    result = {"name": relation["id"] + "_id", "label": relation["label"], "type": "choice", "source": source}
    if relation["kind"] == "part_of" or relation.get("required"):
        result["required"] = True
    return result


def form_fields(
    model: dict, entity: dict, skip: set[str], roles: list[str], movable_only: bool = False
) -> list[dict]:
    """Trường của biểu mẫu chạy bằng `roles`. Trường mà không vai trò nào trong đó ghi được (`write` của
    model.yaml) bị bỏ; ghi được với một phần thì trường mang `roles` của phần đó."""
    fields = [
        relation_field(model, r)
        for r in entity.get("relations", [])
        if r["id"] + "_id" not in skip and not (movable_only and r["kind"] == "part_of")
    ]
    for field in entity["fields"]:
        allowed = model_validate.field_writers(model, entity, field)
        shown = [r for r in roles if r in allowed]
        if shown:
            fields.append(form_field(field) | ({"roles": shown} if shown != roles else {}))
    return fields


def form(entity: dict, fields: list[dict], submit: dict, role: list[str] | None, done: dict) -> dict:
    result = {
        "title": f"Thêm {lower_first(entity['label'])}",
        "fields": fields,
        "submit": submit,
        "done": done,
    }
    if role:
        result = {"title": result["title"], "role": role} | result
    return result


def add_form(model: dict, entity: dict, skip: set[str], submit: dict, done: dict) -> dict:
    """Biểu mẫu thêm dòng: chạy bằng user khi user ghi được, không thì bằng các vai trò ghi được."""
    role = declared(writers(model, entity))
    return form(entity, form_fields(model, entity, skip, role or ["user"]), submit, role, done)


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
                "source": f"{model_validate.schema_of(model)}_{entity['id']}",
                "fields": catalog_fields(model, entity),
                "list": {"columns": list_config(entity)["columns"]},
                "detail": {"title": model_validate.title_field(entity)},
            }
            submit = {"label": "Thêm", "insert": child["source"]}
            child["add"] = {
                "label": f"Thêm {lower_first(entity['label'])}",
                "form": add_form(model, entity, {via}, submit, {"message": "Đã thêm."}),
            }
            result.append(child)
    return result


def catalog(model: dict, entity: dict) -> dict:
    source = f"{model_validate.schema_of(model)}_{entity['id']}"
    listing = list_config(entity) | {
        "actions": [{"form": slug(entity["id"]) + "-new", "label": f"Thêm {lower_first(entity['label'])}"}]
    }
    detail: dict = {"title": model_validate.title_field(entity)}
    roles = writers(model, entity)
    edit = form(
        entity,
        form_fields(model, entity, set(), roles, movable_only=True),
        {"label": "Lưu", "update": source, "version": "updated_at"},
        roles,
        {"message": "Đã lưu."},
    )
    edit["title"] = f"Sửa {lower_first(entity['label'])}"
    detail["edit"] = {"label": "Sửa", "form": edit}
    found = children(model, entity)
    if found:
        detail["children"] = found
    # Vai trò của danh mục phải đọc được bảng của nó, bảng của cột quan hệ và mọi bảng con.
    shown = [entity] + [model_validate.entity_by_id(model, r["entity"]) for r in entity.get("relations", [])]
    shown += [
        e for e in model["entities"] if any(r["entity"] == entity["id"] for r in e.get("relations", []))
    ]
    return {
        "title": entity["label"],
        "source": source,
        # Danh sách, chi tiết và bảng con đọc bằng vai trò đầu tiên mà token có: người duyệt, quản trị đơn vị
        # thấy mọi dòng của đơn vị thay vì chỉ dòng mình tạo.
        "role": readers(model, shown),
        "key": "id",
        "fields": catalog_fields(model, entity),
        "list": listing,
        "detail": detail,
    }


# Biểu tượng của danh mục thực thể theo thứ tự khai trong mô hình: mỗi mục trên thanh bên một hình, không
# trùng `chart` của bảng điều hành, `chat` của trợ lý hay mục của nhóm "Chung" hiện cùng thanh bên
# (menuIcons.test.ts). Bộ sinh không biết nghĩa của thực thể nên chỉ lấy lần lượt; mô hình nhiều thực thể
# hơn danh sách thì mục sau không có biểu tượng, vẫn hơn hai mục cùng hình.
ENTITY_ICONS = ("list", "document", "folder", "clipboard", "tag", "calendar", "building", "user-check")


def menu(model: dict) -> list[dict]:
    items = []
    for index, entity in enumerate(model["entities"]):
        item = {
            "id": slug(entity["id"]),
            "label": entity["label"],
            "component": "catalog",
            "config": f"catalog/{entity['id']}.yaml",
        }
        if index < len(ENTITY_ICONS):
            item["icon"] = ENTITY_ICONS[index]
        items.append(item)
    items += model_dashboard.menu_items(model) + model_assistant.menu_items(model)
    for entity in model["entities"]:
        item = {
            "id": slug(entity["id"]) + "-new",
            "label": f"Thêm {lower_first(entity['label'])}",
            "component": "form",
            "config": f"forms/{entity['id']}.yaml",
            "icon": "form",
        }
        if roles := declared(writers(model, entity)):
            item["roles"] = roles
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
        "database": {"schema": model_validate.schema_of(model), "migrations": "schema/migrations"},
        "hasura": "hasura",
        "semantics": model_assistant.SEMANTICS,
        "menu": menu(model),
    }


def configs(model: dict) -> dict[str, dict]:
    files = {"app.yaml": app(model)} | model_dashboard.configs(model) | model_assistant.configs(model)
    for entity in model["entities"]:
        files[f"catalog/{entity['id']}.yaml"] = catalog(model, entity)
        submit = {"label": "Thêm", "insert": f"{model_validate.schema_of(model)}_{entity['id']}"}
        done = {"message": f"Đã thêm {lower_first(entity['label'])}.", "menu": slug(entity["id"])}
        files[f"forms/{entity['id']}.yaml"] = add_form(model, entity, set(), submit, done)
    return files
