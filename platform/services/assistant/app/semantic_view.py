# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Hai cách nhìn lớp ngữ nghĩa (semantic_layer.py, ADR 0084) cho các bước sau. `askable`: điều người hỏi được
# hỏi, lọc theo vai trò trong token, cho đường POST /v1/assistant/semantics và cho danh sách "hỏi được gì" kèm
# lời từ chối. Không trả nguồn, cột hay tên vai trò: người hỏi chỉ cần nhãn và tập dòng của mình.
# `intent_schema`: JSON Schema đóng mà mô hình phải theo khi dịch câu hỏi thành ý định (intent_model.py).
# Schema dựng từ mọi thực thể của gói, không lọc theo vai trò: lọc trước thì câu hỏi về thực thể người hỏi
# không có bị dịch sang thực thể gần nhất mà họ có, và câu trả lời sai phạm vi mà không ai báo; quyết định có
# trả lời hay không là việc của mã.

from .retrieval import Caller
from .schemas import Askable, AskableEntity, AskablePackage, AskableTerm
from .semantic_layer import Entity, Package

ROWSETS = ("assigned_to_me", "whole_unit", "child_units", "shared_with_unit")
# Tập dòng mà mô hình chọn khi câu hỏi không nói rõ; luật R2 của ADR 0084 xét giá trị này.
UNKNOWN_ROWSET = "unknown"
MAX_FILTERS = 4
MAX_VALUE_CHARS = 80
MAX_UNITS = 3


def _entity(entity: Entity, roles: tuple[str, ...]) -> AskableEntity:
    return AskableEntity(
        id=entity.id,
        label=entity.label,
        rowsets=list(entity.rowsets_for(roles)),
        aggregate_only=entity.aggregate_only,
        measures=[AskableTerm(id=m.id, label=m.label, unit=m.unit) for m in entity.measures],
        dimensions=[
            AskableTerm(id=d.id, label=d.label, values=[v.label for v in d.values]) for d in entity.dimensions
        ],
        time_fields=[AskableTerm(id=t.id, label=t.label) for t in entity.time_fields],
    )


def askable(caller: Caller, packages: dict[str, Package], app: str | None) -> Askable:
    """Thực thể mà ít nhất một vai trò trong token hỏi được; gói không có thực thể nào như vậy bị bỏ. Đây là
    bộ lọc cho tiện người hỏi, không phải ranh giới: lớp ngữ nghĩa đầy đủ đọc được qua GraphQL."""
    found = []
    for name, package in sorted(packages.items()):
        entities = package.askable(caller.roles)
        if (app is None or name == app) and entities:
            found.append(
                AskablePackage(
                    app=name,
                    unit_noun=package.unit_noun,
                    entities=[_entity(e, caller.roles) for e in entities],
                )
            )
    return Askable(packages=found)


def _enum(values: list[str], nullable: bool = True) -> dict:
    # Có cả `type` lẫn `enum`, null nằm trong cả hai: tài liệu chế độ strict của API tương thích OpenAI ghi
    # trường có thể trống bằng `type` dạng mảng có "null". Ollama nhận dạng này hay không chưa thử với mô hình
    # thật; dù nhà cung cấp ràng buộc gì, mã cũng kiểm lại trên schema đầy đủ (luật V1).
    unique = list(dict.fromkeys(values))
    if nullable:
        return {"type": ["string", "null"], "enum": [*unique, None]}
    return {"type": "string", "enum": unique}


def _filters(ids: list[str]) -> dict:
    # enum rỗng không hợp lệ ở mọi bộ kiểm; gói không khai chiều nào thì ý định không có điều kiện lọc. Vẫn
    # khai `items`, vì chế độ strict đòi mọi mảng có schema của phần tử.
    if not ids:
        empty = {"type": "object", "additionalProperties": False, "required": [], "properties": {}}
        return {"type": "array", "maxItems": 0, "items": empty}
    item = {
        "type": "object",
        "additionalProperties": False,
        "required": ["dimension", "value"],
        "properties": {
            "dimension": _enum(ids, nullable=False),
            "value": {"type": "string", "maxLength": MAX_VALUE_CHARS},
        },
    }
    return {"type": "array", "maxItems": MAX_FILTERS, "items": item}


def _time(ids: list[str]) -> dict:
    # Khoảng thời gian là một đối tượng luôn có mặt: chế độ strict không cho trường vắng. Không hỏi theo thời
    # gian thì cả ba là null; ngày dạng YYYY-MM-DD, mã kiểm lại (luật V2).
    day = {"type": ["string", "null"], "format": "date"}
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["field", "from", "to"],
        "properties": {"field": _enum(ids), "from": day, "to": day},
    }


def intent_schema(package: Package, documents: bool = False) -> dict:
    """Schema của một ý định cho mọi thực thể của gói; `documents` là mục trợ lý có hỏi cả văn bản."""
    entities = list(package.entities.values())
    kinds = ["data", "documents", "both", "unclear"] if documents else ["data", "unclear"]
    forms = ["value"] if all(e.aggregate_only for e in entities) else ["list", "value"]
    filters = [d.id for e in entities for d in e.dimensions]
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["kind", "entity", "form", "measure", "filters", "time", "rowset", "units"],
        "properties": {
            "kind": _enum(kinds, nullable=False),
            "entity": _enum([e.id for e in entities]),
            "form": _enum(forms),
            "measure": _enum([m.id for e in entities for m in e.measures]),
            "filters": _filters(filters),
            "time": _time([t.id for e in entities for t in e.time_fields]),
            "rowset": _enum([*ROWSETS, UNKNOWN_ROWSET], nullable=False),
            # Tên đơn vị chép nguyên chữ từ câu hỏi, để mã so với đơn vị của người hỏi (luật U1).
            "units": {
                "type": "array",
                "maxItems": MAX_UNITS,
                "items": {"type": "string", "maxLength": MAX_VALUE_CHARS},
            },
        },
    }
