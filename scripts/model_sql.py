# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Migration lần tạo của bộ sinh mô hình (ADR 0088): bảng, chỉ mục, lời gọi hàm gắn của lõi và nền tảng, view
# số đo. Mọi câu lấy từ mục sql của scripts/model-templates.yaml; tệp này chỉ thay tên lược đồ, bảng, cột vào
# mẫu. scripts/model_gen.py thêm header rồi ghi tệp.

import model_validate


def field_column(sql: dict, field: dict) -> str:
    required = field.get("required", False)
    return sql["columns"][field["type"]].format(
        column=field["id"],
        nn=" NOT NULL" if required else "",
        nonempty=sql["nonempty"].format(column=field["id"]) if required else "",
        default=f" DEFAULT '{field['default']}'" if "default" in field else "",
        choices=", ".join(f"'{c['id']}'" for c in field.get("choices", [])),
    )


def table_sql(sql: dict, schema: str, entity: dict) -> list[str]:
    relations = entity.get("relations", [])
    items = list(sql["head"])
    for relation in relations:
        required = relation["kind"] == "part_of" or relation.get("required", False)
        items.append(
            sql["relation_column"].format(column=relation["id"] + "_id", nn=" NOT NULL" if required else "")
        )
    items += [field_column(sql, f) for f in entity["fields"]]
    items += sql["tail"] + sql["keys"]
    items += [sql["unique"].format(column=f["id"]) for f in entity["fields"] if f["type"] == "code"]
    for relation in relations:
        items.append(
            sql["relation_key"].format(
                column=relation["id"] + "_id", schema=schema, target=relation["entity"]
            )
        )
    lines = [f"CREATE TABLE {schema}.{entity['id']} ("]
    lines += [f"    {item}," for item in items[:-1]] + [f"    {items[-1]}", ");"]
    names = {"schema": schema, "table": entity["id"]}
    lines += [sql["index"].format(column=r["id"] + "_id", **names) for r in relations]
    return lines


def measure_sql(sql: dict, schema: str, measure: dict, entity: dict) -> str:
    aggregate = sql["aggregate"][measure["kind"]].format(field=measure.get("field"))
    group = measure.get("group_by", {})
    template = (
        "measure_field" if "field" in group else "measure_month" if "month" in group else "measure_total"
    )
    group_column = group.get("field") or group.get("month")
    field = next((f for f in entity["fields"] if f["id"] == group.get("field")), {})
    choices = ", ".join(f"('{c['id']}')" for c in field.get("choices", []))
    return sql[template].format(
        schema=schema,
        view=measure["id"],
        table=measure["entity"],
        aggregate=aggregate,
        group=group_column,
        choices=choices,
    )


def migration(model: dict, templates: dict) -> str:
    """Phần up và down của migration lần tạo, chưa có header."""
    sql, schema = templates["sql"], model_validate.schema_of(model)
    up = ["-- migrate:up", sql["schema"].format(schema=schema), ""]
    for entity in model["entities"]:
        names = {"schema": schema, "table": entity["id"], "package": model["id"]}
        up += table_sql(sql, schema, entity) + [line.format(**names) for line in sql["attach"]] + [""]
    entities = {e["id"]: e for e in model["entities"]}
    up += [measure_sql(sql, schema, m, entities[m["entity"]]) + "\n" for m in model.get("measures", [])]
    down = ["-- migrate:down"]
    down += [sql["detach"].format(schema=schema, table=e["id"]) for e in reversed(model["entities"])]
    down.append(sql["drop"].format(schema=schema))
    return "\n".join(up + down) + "\n"
