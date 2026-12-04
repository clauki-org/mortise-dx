# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bảng điều hành của bộ sinh mô hình (ADR 0088): mỗi số đo của model.yaml thành một khối của thành phần
# dashboard (contracts/dashboard.schema.json) đọc view số đo do scripts/model_sql.py sinh. Số không nhóm thành
# thẻ số, số nhóm thành biểu đồ cột ngang kèm bảng số liệu. Vai trò của khối là mọi vai trò đọc được view,
# từ thấp lên, như quyền sinh ở scripts/model_hasura.py; mục menu chỉ hiện cho các vai trò đó khi user không
# đọc được view nào. Công thức nghiệp vụ phức tạp vẫn là view viết tay trong một gói thường, không đi qua đây.

import model_validate

ORDER = ("user", "manager", "tenant_admin")
MENU_ID = "dashboard"
CONFIG = "dashboards/overview.yaml"
# Số tháng hiện trên biểu đồ theo tháng, mới nhất trước.
MONTHS = 24


def _lower(text: str) -> str:
    return text[:1].lower() + text[1:]


def _field(entity: dict, field_id: str) -> dict:
    return next(f for f in entity["fields"] if f["id"] == field_id)


def roles_of(model: dict, measure: dict) -> list[str]:
    """Vai trò đọc được view số đo, từ thấp lên; tenant_admin luôn đọc được (scripts/model_hasura.py)."""
    readers = model_validate.measure_readers(model, measure)
    return [r for r in ORDER if r in readers]


def describe(entity: dict, measure: dict) -> str:
    """Số này là gì, bằng lời của người xem: không tên bảng, cột hay mã (check-dashboard-config.py chặn)."""
    things = _lower(entity["label"])
    if measure["kind"] == "count":
        text = f"Số {things} của cả đơn vị"
    else:
        name = _lower(_field(entity, measure["field"])["label"])
        word = "Tổng" if measure["kind"] == "sum" else "Trung bình"
        text = f"{word} {name} của {things} trong cả đơn vị"
    group = measure.get("group_by", {})
    if "field" in group:
        text += f", chia theo {_lower(_field(entity, group['field'])['label'])}"
    elif "month" in group:
        text += f", chia theo tháng của {_lower(_field(entity, group['month'])['label'])}"
    if measure["kind"] == "avg":
        text += "; dòng chưa ghi số không tính"
    return text + "."


def method(model: dict, measure: dict) -> str:
    what = {"count": "đếm dòng", "sum": "tổng cột {f}", "avg": "trung bình cột {f}, làm tròn hai chữ số"}
    text = (
        f"View {model_validate.schema_of(model)}.{measure['id']}, số đo khai trong model.yaml: "
        f"{what[measure['kind']].format(f=measure.get('field'))} của bảng {measure['entity']}"
    )
    group = measure.get("group_by", {})
    if "field" in group:
        return text + f", nhóm theo cột {group['field']}, mỗi lựa chọn một dòng kể cả khi bằng 0."
    if "month" in group:
        return (
            text
            + f", nhóm theo tháng của cột {group['month']}, bỏ dòng chưa có ngày, {MONTHS} tháng mới nhất."
        )
    return text + ", mỗi đơn vị một dòng kể cả khi chưa có dữ liệu."


def chart(entity: dict, measure: dict) -> dict:
    group = measure["group_by"]
    if "field" in group:
        field = _field(entity, group["field"])
        x = {
            "column": field["id"],
            "label": field["label"],
            "choices": [{"value": c["id"], "label": c["label"]} for c in field["choices"]],
        }
    else:
        x = {"column": "month", "label": "Tháng"}
    return {"type": "bar", "x": x, "y": [{"column": "value", "label": measure["label"], "color": "blue"}]}


def panel(model: dict, measure: dict) -> dict:
    entity = model_validate.entity_by_id(model, measure["entity"])
    result = {
        "id": measure["id"].replace("_", "-"),
        "title": measure["label"],
        "description": describe(entity, measure),
        "method": method(model, measure),
        "size": "half" if "group_by" in measure else "quarter",
    }
    # Mọi tài khoản đều có user; khối khai danh sách thì chạy bằng vai trò đầu tiên mà token có, nên quản trị
    # đơn vị, vốn không có vai trò manager, vẫn thấy khối của manager.
    roles = roles_of(model, measure)
    if "user" not in roles:
        result["role"] = roles
    source = {"field": f"{model_validate.schema_of(model)}_{measure['id']}"}
    if "month" in measure.get("group_by", {}):
        source |= {"order_by": [{"column": "month", "direction": "desc"}], "limit": MONTHS}
    result["graphql"] = source
    if "group_by" in measure:
        result["chart"] = chart(entity, measure)
    else:
        card = {"column": "value", "label": measure["label"], "description": result["description"]}
        result["cards"] = [card | {"format": "integer"} if measure["kind"] == "count" else card]
    label = f"Xem danh mục {_lower(entity['label'])}"
    return result | {"link": {"menu": entity["id"].replace("_", "-"), "label": label}}


def dashboard(model: dict) -> dict:
    # Thẻ số đứng trước biểu đồ: thẻ một phần tư hàng xếp được bốn cái trên một hàng.
    measures = sorted(model["measures"], key=lambda m: "group_by" in m)
    return {
        "title": f"Số liệu {_lower(model['name'])}",
        "description": "Số của cả đơn vị, tính sẵn trong cơ sở dữ liệu từ số đo khai trong mô hình dữ liệu.",
        "panels": [panel(model, m) for m in measures],
    }


def menu_items(model: dict) -> list[dict]:
    if not model.get("measures"):
        return []
    item = {
        "id": MENU_ID,
        "label": "Bảng điều hành",
        "component": "dashboard",
        "config": CONFIG,
        "icon": "chart",
    }
    readers = {r for m in model["measures"] for r in roles_of(model, m)}
    # Mục hiện cho mọi vai trò có khối đọc được; user không đọc view nào thì user không thấy mục.
    return [item if "user" in readers else item | {"roles": sorted(readers, key=ORDER.index)}]


def configs(model: dict) -> dict[str, dict]:
    return {CONFIG: dashboard(model)} if model.get("measures") else {}
