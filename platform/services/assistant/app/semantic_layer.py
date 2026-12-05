# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Lớp ngữ nghĩa của các gói cho trợ lý hỏi dữ liệu (ADR 0084): đọc platform_semantic_layers bằng token người
# hỏi (Hasura chỉ trả gói đang bật ở tenant của token), dựng thành các đối tượng chỉ đọc, đánh chỉ mục theo
# gói và mã thực thể. Tệp đã qua schema và đối chiếu với quyền Hasura lúc cài (scripts/check-semantics.py); ở
# đây chỉ đọc. Bước dịch ý định và bộ luật (intent_flow.py) dùng các hàm dưới đây. Không đệm
# giữa các lời gọi: mỗi tenant thấy một tập gói khác nhau, và gói bật, tắt có hiệu lực ngay.

import logging
from dataclasses import dataclass
from types import MappingProxyType

import httpx

from .config import settings
from .errors import Denied
from .retrieval import Caller

log = logging.getLogger("assistant.semantics")
_client = httpx.Client(timeout=10)

QUERY = "query Layers { platform_semantic_layers(order_by: {app: asc}) { app layer protected_data } }"


@dataclass(frozen=True)
class Value:
    value: str
    label: str
    synonyms: tuple[str, ...]


@dataclass(frozen=True)
class Dimension:
    id: str
    label: str
    column: str
    match: str
    via: str | None
    synonyms: tuple[str, ...]
    values: tuple[Value, ...]


@dataclass(frozen=True)
class TimeField:
    id: str
    label: str
    column: str
    synonyms: tuple[str, ...]


@dataclass(frozen=True)
class Measure:
    id: str
    label: str
    kind: str
    unit: str | None
    column: str | None
    combine: str | None
    count_column: str | None
    synonyms: tuple[str, ...]


@dataclass(frozen=True)
class Entity:
    app: str
    id: str
    label: str
    synonyms: tuple[str, ...]
    source: str
    scope_column: str
    rowsets: MappingProxyType
    aggregate_only: bool
    min_group_size: int | None
    columns: tuple[tuple[str, str], ...]
    dimensions: tuple[Dimension, ...]
    time_fields: tuple[TimeField, ...]
    measures: tuple[Measure, ...]
    joins: tuple[tuple[str, str], ...]

    def value_labels(self) -> dict[str, dict[str, str]]:
        """Nhãn của từng giá trị theo cột, từ các chiều có danh sách giá trị trên chính nguồn này (không qua
        quan hệ): bảng kết quả hiện "Sẵn sàng" thay cho mã `san_sang` mà người dùng không gõ ra."""
        return {
            d.column: {v.value: v.label for v in d.values} for d in self.dimensions if d.values and not d.via
        }

    def rowsets_for(self, roles: tuple[str, ...]) -> tuple[str, ...]:
        """Tập dòng mà các vai trò trong token nhận ở thực thể này; rỗng là không hỏi được."""
        return tuple(sorted({self.rowsets[role] for role in roles if role in self.rowsets}))


@dataclass(frozen=True)
class Package:
    app: str
    unit_noun: str | None
    entities: MappingProxyType
    # Gói khai `protected_data` (ADR 0079): không gửi dòng kết quả ra API mô hình ngoài (ADR 0100). Mặc định
    # true để dòng thiếu cột này không bao giờ được coi là gói thường.
    protected_data: bool = True

    def askable(self, roles: tuple[str, ...]) -> tuple[Entity, ...]:
        return tuple(e for e in self.entities.values() if e.rowsets_for(roles))


def _words(raw: dict) -> tuple[str, ...]:
    return tuple(raw.get("synonyms") or ())


def _dimension(raw: dict) -> Dimension:
    values = tuple(Value(v["value"], v["label"], _words(v)) for v in raw.get("values") or ())
    match = raw.get("match", "exact")
    return Dimension(raw["id"], raw["label"], raw["column"], match, raw.get("via"), _words(raw), values)


def _measure(raw: dict) -> Measure:
    return Measure(
        raw["id"],
        raw["label"],
        raw["kind"],
        raw.get("unit"),
        raw.get("column"),
        raw.get("combine"),
        raw.get("count_column"),
        _words(raw),
    )


def _entity(app: str, raw: dict) -> Entity:
    return Entity(
        app=app,
        id=raw["id"],
        label=raw["label"],
        synonyms=_words(raw),
        source=raw["source"],
        scope_column=raw["scope_column"],
        rowsets=MappingProxyType(dict(raw["rowsets"])),
        aggregate_only=bool(raw.get("aggregate_only", False)),
        min_group_size=raw.get("min_group_size"),
        columns=tuple((c["name"], c["label"]) for c in raw.get("columns") or ()),
        dimensions=tuple(_dimension(d) for d in raw.get("dimensions") or ()),
        time_fields=tuple(
            TimeField(t["id"], t["label"], t["column"], _words(t)) for t in raw.get("time_fields") or ()
        ),
        measures=tuple(_measure(m) for m in raw["measures"]),
        joins=tuple((j["relation"], j["entity"]) for j in raw.get("joins") or ()),
    )


def package(app: str, layer: dict, protected_data: bool = True) -> Package:
    """Một gói từ nội dung tệp `semantics`; sai dạng thì ném KeyError, TypeError hay ValueError."""
    entities = {}
    for raw in layer["entities"]:
        entity = _entity(app, raw)
        if entity.id in entities:
            raise ValueError(f"mã thực thể '{entity.id}' bị trùng")
        entities[entity.id] = entity
    return Package(app, layer.get("unit_noun"), MappingProxyType(entities), protected_data)


def packages(rows: list) -> dict[str, Package]:
    """Gói theo mã. Dòng sai dạng bị bỏ và ghi log: thiếu một gói thì không hỏi được gói đó, các gói
    khác vẫn hỏi được."""
    found = {}
    for row in rows:
        try:
            found[row["app"]] = package(row["app"], row["layer"], row.get("protected_data") is not False)
        except (KeyError, TypeError, ValueError) as error:
            log.error("Lớp ngữ nghĩa của gói %s sai dạng, bỏ qua: %s", row.get("app"), error)
    return found


def load(caller: Caller) -> dict[str, Package]:
    """Lớp ngữ nghĩa của các gói đang bật ở tenant của người hỏi, đọc bằng chính token đó."""
    headers = {"Authorization": f"Bearer {caller.token}", "X-Hasura-Role": "user"}
    try:
        response = _client.post(settings.graphql_url, json={"query": QUERY}, headers=headers)
        payload = response.json()
    except (httpx.HTTPError, ValueError) as error:
        log.error("Không gọi được GraphQL để đọc lớp ngữ nghĩa: %s", error)
        raise Denied(503, "Không đọc được dữ liệu; báo người vận hành kiểm tra `make ps`.") from error
    rows = (payload.get("data") or {}).get("platform_semantic_layers") if isinstance(payload, dict) else None
    if not response.is_success or not isinstance(rows, list):
        log.error("GraphQL trả %s khi đọc lớp ngữ nghĩa: %s", response.status_code, str(payload)[:2000])
        raise Denied(502, "API dữ liệu từ chối đọc lớp ngữ nghĩa; báo người vận hành xem log của assistant.")
    return packages([row for row in rows if isinstance(row, dict)])


def labels_by_source(caller: Caller) -> dict[str, dict[str, dict[str, str]]]:
    """Nhãn giá trị theo nguồn GraphQL rồi theo cột, cho bảng của câu truy vấn mẫu và câu mô hình viết
    (data_run.py). Không đọc được lớp ngữ nghĩa thì bảng hiện mã như trước, không làm hỏng câu trả lời."""
    try:
        packages = load(caller)
    except Denied:
        return {}
    return {
        entity.source: labels
        for package in packages.values()
        for entity in package.entities.values()
        if (labels := entity.value_labels())
    }


def labelled(value: object, labels: dict[str, str] | None) -> object:
    """Nhãn của giá trị khi cột có danh sách giá trị; giá trị lạ (dữ liệu cũ, chưa khai) giữ nguyên."""
    return labels.get(value, value) if labels and isinstance(value, str) else value
