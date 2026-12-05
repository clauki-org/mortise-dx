# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Luật chéo của model.yaml trong bản nháp gói (ADR 0115), chép từ scripts/model_validate.py, phần mà bộ sinh
# (`make model-gen`) kiểm trước khi ghi tệp: mã không trùng, không là từ khóa của PostgreSQL hay cột hệ
# thống; quan hệ trỏ tới thực thể khai trước; quyền ghi không rộng hơn quyền đọc, `write` của trường chỉ hẹp
# lại quyền ghi; số đo trỏ tới trường đúng kiểu. Chép thay vì import vì scripts/ không nằm trong image của
# dịch vụ. Lời báo giữ đúng chữ của bộ sinh, và tests/test_draft_model.py đối chiếu kết quả với chính script
# đó, nên sửa một bên thì kiểm thử báo. Chỉ chạy trên mô hình đã qua contracts/model.schema.json, như make
# model-gen; draft_model.py gọi `problems`.

LEVELS = ("none", "own", "unit")
ROLES = ("user", "manager")
SYSTEM_COLUMNS = {"id", "tenant_id", "created_by", "created_by_name", "created_at", "updated_at", "custom"}
NUMERIC = {"integer", "decimal"}
TITLE_TYPES = {"text", "code"}
MENU_IDS = {"dashboard", "ask"}
MAX_LABEL = 100
RESERVED = set(
    """all analyse analyze and any array as asc asymmetric authorization binary both case cast check
    collate collation column concurrently constraint create cross current_catalog current_date
    current_role current_schema current_time current_timestamp current_user default deferrable desc
    distinct do else end except false fetch for foreign freeze from full grant group having ilike in
    initially inner intersect into is isnull join lateral leading left like limit localtime
    localtimestamp natural not notnull null offset on only or order outer overlaps placing primary
    references returning right select session_user similar some symmetric system_user table tablesample
    then to trailing true union unique user using variadic verbose when where window with""".split()
)


def _code(problems: list[str], where: str, value: str) -> None:
    if value in RESERVED:
        problems.append(f"{where}: '{value}' là từ khóa của PostgreSQL; đặt mã khác")


def _level(access: dict, role: str) -> dict:
    return access.get(role) or {"read": "none", "write": "none"}


def _effective_access(model: dict, entity: dict, seen: frozenset = frozenset()) -> dict | None:
    """Quyền của thực thể; part_of lấy quyền của dòng cha. None khi chuỗi cha không có thật hay vòng lại: bộ
    sinh khi đó dừng bằng traceback, còn dịch vụ cần lời báo để lượt sửa đọc, không lỗi 500. Lỗi thật của
    chuỗi đó (thực thể chưa khai ở trên) đã có lời báo riêng."""
    parent = _part_of(entity)
    if parent is None:
        return {role: _level(entity["access"], role) for role in ROLES}
    found = next((e for e in model["entities"] if e["id"] == parent["entity"]), None)
    if found is None or found["id"] in seen:
        return None
    return _effective_access(model, found, seen | {entity["id"]})


def _part_of(entity: dict) -> dict | None:
    return next((r for r in entity.get("relations", []) if r["kind"] == "part_of"), None)


def title_field(entity: dict) -> str | None:
    if "title" in entity:
        return entity["title"]
    for kind in ("text", "code"):
        if found := next((f["id"] for f in entity["fields"] if f["type"] == kind), None):
            return found
    return None


def _field_problems(entity: dict, where: str, problems: list[str]) -> dict[str, str]:
    columns: dict[str, str] = {}
    for field in entity["fields"]:
        columns.setdefault(field["id"], field["type"])
        _code(problems, f"{where}.fields.{field['id']}", field["id"])
        ids = [c["id"] for c in field.get("choices", [])]
        if len(set(ids)) != len(ids):
            problems.append(f"{where}.fields.{field['id']}: mã lựa chọn trùng nhau")
        if "default" in field and field["default"] not in ids:
            problems.append(
                f"{where}.fields.{field['id']}: default '{field['default']}' không có trong choices"
            )
    return columns


def _entity_problems(model: dict, entity: dict, known: dict) -> list[str]:
    where = f"entities.{entity['id']}"
    problems: list[str] = []
    columns = _field_problems(entity, where, problems)
    names = [f["id"] for f in entity["fields"]]
    relations = entity.get("relations", [])
    for relation in relations:
        names += [relation["id"], relation["id"] + "_id"]
        _code(problems, f"{where}.relations.{relation['id']}", relation["id"])
        if relation["entity"] not in known:
            problems.append(
                f"{where}.relations.{relation['id']}: thực thể '{relation['entity']}' chưa khai ở trên"
            )
    if len(set(names)) != len(names):
        problems.append(f"{where}: mã trường, quan hệ hay cột <quan hệ>_id trùng nhau")
    if clash := sorted(set(names) & SYSTEM_COLUMNS):
        problems.append(f"{where}: {', '.join(clash)} là cột hệ thống, bộ sinh tự thêm")
    if sum(r["kind"] == "part_of" for r in relations) > 1:
        problems.append(f"{where}: mỗi thực thể tối đa một quan hệ part_of")
    if columns.get(title_field(entity)) not in TITLE_TYPES:
        problems.append(f"{where}: cần một trường text hay code làm tên dòng (title)")
    if "access" in entity:
        for role in ROLES:
            level = _level(entity["access"], role)
            if LEVELS.index(level["write"]) > LEVELS.index(level["read"]):
                problems.append(f"{where}.access.{role}: quyền ghi rộng hơn quyền đọc")
        if entity["access"]["user"]["read"] == "none":
            problems.append(f"{where}.access.user: danh mục đọc bằng vai trò user, nên user phải đọc được")
    return problems + _relation_access_problems(model, entity, known) + _write_problems(model, entity, where)


def _write_problems(model: dict, entity: dict, where: str) -> list[str]:
    """`write` của trường chỉ hẹp lại quyền ghi của thực thể; trường bắt buộc mà có vai trò ghi được thực thể
    không ghi được thì cần default."""
    access = _effective_access(model, entity)
    if access is None:
        return []
    problems = []
    for field in entity["fields"]:
        if "write" not in field:
            continue
        at = f"{where}.fields.{field['id']}"
        for role in field["write"]:
            if access[role]["write"] == "none":
                problems.append(f"{at}: write có {role} nhưng {role} không ghi được '{entity['id']}'")
        shut = [r for r in ROLES if access[r]["write"] != "none" and r not in field["write"]]
        if shut and field["type"] == "code":
            problems.append(f"{at}: trường code không có default nên không hạn chế write được")
        elif shut and field.get("required") and "default" not in field:
            problems.append(
                f"{at}: {', '.join(shut)} thêm được '{entity['id']}' mà không ghi được trường bắt buộc này; "
                "thêm default"
            )
    return problems


def _relation_access_problems(model: dict, entity: dict, known: dict) -> list[str]:
    # Biểu mẫu chọn dòng đích của belongs_to bằng vai trò ghi; vai trò đó không đọc được bảng đích thì ô chọn
    # trống.
    if any(r["entity"] not in known for r in entity.get("relations", [])):
        return []
    access = _effective_access(model, entity)
    problems = []
    for relation in entity.get("relations", []):
        target = _effective_access(model, known[relation["entity"]])
        if relation["kind"] != "belongs_to" or access is None or target is None:
            continue
        for role in ROLES:
            if access[role]["write"] != "none" and target[role]["read"] == "none":
                problems.append(
                    f"entities.{entity['id']}.relations.{relation['id']}: {role} ghi được '{entity['id']}' "
                    f"mà không đọc được '{relation['entity']}' để chọn"
                )
    return problems


def _measure_problems(measure: dict, known: dict) -> list[str]:
    where = f"measures.{measure['id']}"
    entity = known.get(measure["entity"])
    if entity is None:
        return [f"{where}: không có thực thể '{measure['entity']}'"]
    fields = {f["id"]: f for f in entity["fields"]}
    types = {name: field["type"] for name, field in fields.items()}
    problems = []
    if "field" in measure and types.get(measure["field"]) not in NUMERIC:
        problems.append(f"{where}: field phải là trường integer hay decimal của '{entity['id']}'")
    group = measure.get("group_by", {})
    if group.get("field") in ("value", "month"):
        problems.append(f"{where}: view số đo đã có cột value và month; nhóm theo trường khác")
    if "field" in group and types.get(group["field"]) != "choice":
        problems.append(f"{where}: group_by.field phải là trường choice của '{entity['id']}'")
    elif "field" in group and not fields[group["field"]].get("required"):
        problems.append(f"{where}: group_by.field phải là trường bắt buộc (required: true)")
    if "month" in group and types.get(group["month"]) != "date":
        problems.append(f"{where}: group_by.month phải là trường date của '{entity['id']}'")
    return problems


def _ui_problems(model: dict) -> list[str]:
    found = []
    codes = [e["id"] for e in model["entities"]] + [m["id"] for m in model.get("measures", [])]
    menu = set(codes)
    codes += [f["id"] for e in model["entities"] for f in e["fields"] if f["type"] in ("choice", "date")]
    for code in codes:
        if "__" in code or code.endswith("_"):
            found.append(f"'{code}': mã không được có hai gạch dưới liền nhau hay kết thúc bằng gạch dưới")
        if code in menu and code.replace("_", "-") in MENU_IDS:
            found.append(f"'{code}': trùng mục menu bộ sinh dành riêng ({', '.join(sorted(MENU_IDS))})")
    labels = [e["label"] for e in model["entities"]] + [m["label"] for m in model.get("measures", [])]
    for entity in model["entities"]:
        labels += [f["label"] for f in entity["fields"]]
        labels += [c["label"] for f in entity["fields"] for c in f.get("choices", [])]
    return found + [
        f"nhãn '{label[:30]}...' dài quá {MAX_LABEL} ký tự" for label in labels if len(label) > MAX_LABEL
    ]


def problems(model: dict) -> list[str]:
    """Lỗi của mô hình đã qua schema, đúng chữ và thứ tự như scripts/model_validate.problems."""
    found: list[str] = _ui_problems(model)
    schema = "app_" + model["id"].replace("-", "_")
    known: dict[str, dict] = {}
    for entity in model["entities"]:
        found += _entity_problems(model, entity, known)
        _code(found, f"entities.{entity['id']}", entity["id"])
        columns = [f["id"] for f in entity["fields"]] + [r["id"] + "_id" for r in entity.get("relations", [])]
        if len(schema) > 63 or len(entity["id"]) + max(map(len, columns)) + 1 > 63:
            found.append(f"entities.{entity['id']}: tên lược đồ, bảng, cột quá dài cho PostgreSQL (63 ký tự)")
        known[entity["id"]] = entity
    for measure in model.get("measures", []):
        found += _measure_problems(measure, known)
        _code(found, f"measures.{measure['id']}", measure["id"])
    tables = [e["id"] for e in model["entities"]] + [m["id"] for m in model.get("measures", [])]
    if len(set(tables)) != len(tables):
        found.append("mã thực thể và mã số đo trùng nhau; mỗi mã thành một bảng hay view của cùng lược đồ")
    return found
