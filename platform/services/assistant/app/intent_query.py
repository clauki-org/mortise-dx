# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Dựng và chạy câu GraphQL từ một ý định đã qua luật (ADR 0084): nguồn, cột đã khai, `where` từ chiều lọc và
# khoảng thời gian, `limit`, luôn đọc cột phạm vi. Câu chạy bằng token người hỏi với đúng vai trò mà luật A1
# hay A2 đã chọn (không ghim `user` như ADR 0027: lãnh đạo hỏi số của cả đơn vị cần vai trò của mình), và đi
# qua guard của ADR 0027 như một lần tự kiểm. Mọi dòng trả về phải có cột phạm vi bằng tenant trong token
# (luật E2): lệch là quyền Hasura khai sai, và người hỏi không thấy dòng nào. Không đếm bằng `_aggregate`: số
# dòng là số dòng đọc được, chạm trần thì người gọi không nói số (luật E3).

import json
import logging
from dataclasses import dataclass
from datetime import date, timedelta

import httpx

from . import guard
from .config import settings
from .errors import Denied
from .intent_fit import Filter, Span
from .intent_rules import Plan, preferred
from .retrieval import Caller
from .semantic_layer import Entity, Package

log = logging.getLogger("assistant.intent")
_client = httpx.Client(timeout=10)

TENANT_QUERY = "query Unit($id: String!) { core_tenants(where: {id: {_eq: $id}}) { name } }"
# Trần số dòng của mỗi câu: cùng trần cứng với guard, để câu dựng ra luôn qua guard.
LIMIT = guard.HARD_MAX_ROWS


class QueryFailed(Exception):
    """Hasura trả lỗi cho câu đã dựng (luật E1)."""


class ScopeBreach(Exception):
    """Có dòng mà cột phạm vi khác tenant trong token (luật E2)."""


@dataclass(frozen=True)
class Result:
    query: str
    rows: list[dict]
    capped: bool


def _literal(value: str) -> str:
    # Chuỗi JSON là chuỗi GraphQL hợp lệ; intent_fit đã chặn ký tự điều khiển và vô hình.
    return json.dumps(value, ensure_ascii=False)


def _like(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return _literal(f"%{escaped}%")


def _condition(item: Filter) -> str:
    operator = (
        f"_ilike: {_like(item.value)}"
        if item.dimension.match == "contains"
        else f"_eq: {_literal(item.value)}"
    )
    test = f"{{{item.dimension.column}: {{{operator}}}}}"
    return f"{{{item.dimension.via}: {test}}}" if item.dimension.via else test


def _span(span: Span) -> str:
    # Cận trên là "trước ngày sau đó": `_lte` một ngày trên cột giờ (timestamptz) chỉ lấy tới 0 giờ của ngày
    # cuối, bỏ gần trọn ngày đó mà không ai báo.
    parts = [f"_gte: {_literal(span.start)}"] if span.start else []
    if span.end:
        parts.append(f"_lt: {_literal((date.fromisoformat(span.end) + timedelta(days=1)).isoformat())}")
    return f"{{{span.column}: {{{', '.join(parts)}}}}}"


def columns(plan: Plan) -> list[str]:
    """Cột đọc: cột phạm vi trước, rồi cột hiện, cột của số đo và cột đếm; không trùng."""
    entity, measure = plan.fitted.entity, plan.fitted.measure
    names = [entity.scope_column, *(name for name, _ in entity.columns)]
    if measure is not None:
        names += [c for c in (measure.column, measure.count_column) if c]
    return list(dict.fromkeys(names))


def build(plan: Plan) -> str:
    conditions = [_condition(f) for f in plan.fitted.filters]
    if plan.fitted.time is not None:
        conditions.append(_span(plan.fitted.time))
    arguments = [f"limit: {LIMIT}"]
    if len(conditions) == 1:
        arguments.insert(0, f"where: {conditions[0]}")
    elif conditions:
        arguments.insert(0, f"where: {{_and: [{', '.join(conditions)}]}}")
    source = plan.fitted.entity.source
    return f"query {{ {source}({', '.join(arguments)}) {{ {' '.join(columns(plan))} }} }}"


def allowlist(package: Package, plan: Plan) -> guard.Allowlist:
    """Danh sách cho phép của guard dựng từ chính thực thể, gồm cột phạm vi: câu do mã dựng được đọc cột đó,
    khác câu do mô hình viết (guard.allowlist bỏ tenant_id)."""
    entity = plan.fitted.entity
    sources, relations = {}, {}
    for item in plan.fitted.filters:
        via = item.dimension.via
        if via:
            target: Entity = package.entities[dict(entity.joins)[via]]
            relations[via] = guard.Relation(via, target.label, target.source)
            known = sources.get(target.source)
            names = {**(known.columns if known else {}), item.dimension.column: item.dimension.label}
            sources[target.source] = guard.Source(target.source, target.label, names, False, {})
    names = {name: name for name in columns(plan)}
    names.update({f.dimension.column: f.dimension.label for f in plan.fitted.filters if not f.dimension.via})
    if plan.fitted.time is not None:
        names[plan.fitted.time.column] = plan.fitted.time.label
    sources[entity.source] = guard.Source(entity.source, entity.label, names, False, relations)
    return guard.Allowlist(sources, LIMIT)


def _post(caller: Caller, role: str, body: dict) -> dict:
    headers = {"Authorization": f"Bearer {caller.token}", "X-Hasura-Role": role}
    try:
        response = _client.post(settings.graphql_url, json=body, headers=headers)
        payload = response.json()
    except (httpx.HTTPError, ValueError) as error:
        log.error("Không gọi được GraphQL cho câu hỏi theo ý định: %s", error)
        raise Denied(503, "Không đọc được dữ liệu; báo người vận hành kiểm tra `make ps`.") from error
    if response.status_code == 429 or response.status_code >= 500:
        log.error("GraphQL trả %s: %s", response.status_code, str(payload)[:2000])
        raise Denied(503, "API dữ liệu đang quá tải hay gặp lỗi; thử lại sau ít phút.")
    if not response.is_success or payload.get("errors") or not isinstance(payload.get("data"), dict):
        log.error("GraphQL từ chối câu do mã dựng: %s", str(payload)[:2000])
        raise QueryFailed
    return payload["data"]


def run(caller: Caller, package: Package, plan: Plan) -> Result:
    query = build(plan)
    try:
        guard.check(query, allowlist(package, plan))
    except guard.Refused as refused:
        # Câu do mã dựng không qua guard là lỗi của bộ dựng hay của lớp ngữ nghĩa, không phải của người hỏi.
        log.error("Guard từ chối câu do mã dựng: %s", refused.reason)
        raise QueryFailed from refused
    rows = _post(caller, plan.role, {"query": query}).get(plan.fitted.entity.source)
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise QueryFailed
    check_scope(caller, plan.fitted.entity, rows)
    return Result(query, rows, len(rows) >= LIMIT)


def check_scope(caller: Caller, entity: Entity, rows: list[dict]) -> None:
    breach = [row.get(entity.scope_column) for row in rows if row.get(entity.scope_column) != caller.tenant]
    if breach:
        # Mức ERROR để báo động: Hasura đã trả dòng ngoài tenant của token, tức quyền của gói khai sai.
        log.error(
            "Luật E2: %s trả %d dòng có %s khác tenant %s",
            entity.source,
            len(breach),
            entity.scope_column,
            caller.tenant,
        )
        raise ScopeBreach


def unit_name(caller: Caller) -> str:
    data = _post_safely(caller, "user", {"query": TENANT_QUERY, "variables": {"id": caller.tenant}})
    rows = data.get("core_tenants") or []
    return rows[0]["name"] if len(rows) == 1 and isinstance(rows[0].get("name"), str) else caller.tenant


def unit_names(caller: Caller, package: Package) -> tuple[str, ...]:
    """Tên đơn vị ở các chiều `match: unit` mà người hỏi đọc được, bằng token và vai trò của chính họ (U1)."""
    found: list[str] = []
    for entity in package.entities.values():
        roles = [r for r in preferred(caller.roles) if r in entity.rowsets]
        for dimension in (d for d in entity.dimensions if d.match == "unit" and not d.via):
            if not roles:
                continue
            query = f"query {{ {entity.source}(limit: {LIMIT}) {{ {dimension.column} }} }}"
            rows = _post_safely(caller, roles[0], {"query": query}).get(entity.source) or []
            found += [row[dimension.column] for row in rows if isinstance(row.get(dimension.column), str)]
    return tuple(dict.fromkeys(found))


def _post_safely(caller: Caller, role: str, body: dict) -> dict:
    try:
        return _post(caller, role, body)
    except QueryFailed as error:
        raise Denied(
            502, "API dữ liệu từ chối đọc tên đơn vị; báo người vận hành xem log của assistant."
        ) from error
