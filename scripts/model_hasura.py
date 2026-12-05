# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Quyền Hasura của bộ sinh mô hình (ADR 0088): mỗi thao tác và mức quyền lấy nguyên một đoạn mẫu ở mục
# permissions của scripts/model-templates.yaml, chỉ thay tên bảng, cột, quan hệ; không ghép điều kiện.
# scripts/model_gen.py thêm header rồi ghi hasura/tables.yaml; bộ kiểm độc lập scripts/check-model-package.py
# đọc lại kết quả.

import copy

import model_validate

ROLES = ("user", "manager", "tenant_admin")


def fill(template: object, values: dict) -> object:
    """Thay "$TÊN" trong giá trị và khóa "$REL" bằng giá trị tương ứng; không đổi hình dạng của mẫu."""
    if isinstance(template, str) and template.startswith("$"):
        return copy.deepcopy(values[template[1:]])
    if isinstance(template, list):
        return [fill(item, values) for item in template]
    if isinstance(template, dict):
        return {(values[k[1:]] if k.startswith("$") else k): fill(v, values) for k, v in template.items()}
    return template


def own_condition(model: dict, entity: dict, permissions: dict) -> dict:
    relation = model_validate.part_of(entity)
    if relation is None:
        return permissions["own_creator"]
    parent = model_validate.entity_by_id(model, relation["entity"])
    values = {"REL": relation["id"], "PARENT_OWN": own_condition(model, parent, permissions)}
    return fill(permissions["own_parent"], values)


def entity_columns(model: dict, entity: dict, role: str) -> dict[str, list[str]]:
    """Cột của từng thao tác cho một vai trò: trường có `write` không gồm vai trò này thì vai trò đọc được cột
    mà không thêm, sửa được (trạng thái duyệt chỉ người duyệt đặt; dòng mới lấy default của CSDL)."""
    relations = entity.get("relations", [])
    fields = [f["id"] for f in entity["fields"]]
    writable = [f["id"] for f in entity["fields"] if role in model_validate.field_writers(model, entity, f)]
    linked = [r["id"] + "_id" for r in relations]
    # Cột part_of chỉ ghi lúc thêm: chuyển dòng con sang cha khác là đổi quyền của nó theo cha mới.
    movable = [r["id"] + "_id" for r in relations if r["kind"] == "belongs_to"]
    system = ["created_by", "created_by_name", "created_at", "updated_at", "custom"]
    return {
        "select": ["id", "tenant_id"] + linked + fields + system,
        "insert": linked + writable + ["custom"],
        "update": movable + writable + ["custom"],
    }


def levels(model: dict, entity: dict) -> dict[str, dict]:
    access = model_validate.effective_access(model, entity)
    return access | {"tenant_admin": {"read": "unit", "write": "unit"}}


def entity_permissions(model: dict, entity: dict, permissions: dict) -> dict:
    base = {
        "TENANT": permissions["tenant"],
        "OWN": own_condition(model, entity, permissions),
        "SET": permissions["set"],
    }
    access = levels(model, entity)
    result: dict = {}
    for kind, level_key in (("select", "read"), ("insert", "write"), ("update", "write")):
        rules = [
            {
                "role": role,
                "permission": fill(
                    permissions[kind][access[role][level_key]],
                    base | {"COLUMNS": entity_columns(model, entity, role)[kind]},
                ),
            }
            for role in ROLES
            if access[role][level_key] != "none"
        ]
        result[f"{kind}_permissions"] = rules
    result["delete_permissions"] = [
        {"role": "tenant_admin", "permission": fill(permissions["delete"]["unit"], base)}
    ]
    return result


def relationships(schema: str, entity: dict, permissions: dict) -> list[dict]:
    return [
        fill(
            permissions["relationship"],
            {"REL": r["id"], "SCHEMA": schema, "TARGET": r["entity"], "COLUMN": r["id"] + "_id"},
        )
        for r in entity.get("relations", [])
    ]


def measure_columns(measure: dict) -> list[str]:
    group = measure.get("group_by", {})
    middle = [group["field"]] if "field" in group else ["month"] if "month" in group else []
    return ["tenant_id"] + middle + ["value"]


def hasura_tables(model: dict, templates: dict) -> list[dict]:
    """Các mục của hasura/tables.yaml, chưa có header."""
    permissions, schema = templates["permissions"], model_validate.schema_of(model)
    entries = []
    for entity in model["entities"]:
        entry: dict = {"table": {"schema": schema, "name": entity["id"]}}
        if entity.get("relations"):
            entry["object_relationships"] = relationships(schema, entity, permissions)
        entries.append(entry | entity_permissions(model, entity, permissions))
    for measure in model.get("measures", []):
        access = levels(model, model_validate.entity_by_id(model, measure["entity"]))
        values = {"TENANT": permissions["tenant"], "COLUMNS": measure_columns(measure)}
        rules = [
            {"role": role, "permission": fill(permissions["measure"]["unit"], values)}
            for role in ROLES
            if access[role]["read"] == "unit"
        ]
        entries.append({"table": {"schema": schema, "name": measure["id"]}, "select_permissions": rules})
    return entries
