# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Xuất số đo thiết bị cũ từ Scorpio sang kho lạnh, mỗi tenant một tệp mỗi lần chạy (ADR 0087). Đọc qua API
# temporal của NGSI-LD, như context-api và iot-bridge (ADR 0012): mọi kiểu entity của tenant (/types), mọi
# entity của kiểu đó với lịch sử trong khoảng [mốc lần trước, mốc lần này). Mỗi lần đo thành một dòng: entity,
# thuộc tính, observedAt, giá trị, cùng bản JSON chuẩn của lần đo và SHA-256 của nó.
#
# Chỉ xuất, không xóa khỏi Scorpio: Scorpio 6.0.2 chưa được thử xóa từng lần đo qua API, và xóa trong CSDL
# riêng của nó là sửa dữ liệu của thành phần bên thứ ba. Số đo vì thế vẫn đọc được qua /v1/context như trước.

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta

import duckdb
import pg8000.native

from . import manifest

# Scorpio ghi lịch sử sau khi trả lời lệnh ghi, khoảng 2,5 giây (đo ngày 2026-11-20,
# core/iot-bridge/app/watch.py). Mốc lần này lùi ít nhất chừng này so với lúc chạy, để lần đo vừa gửi không bị
# bỏ qua vì chưa có trong lịch sử lúc đọc mà sau đó đã nằm trước mốc.
HISTORY_LAG = timedelta(minutes=1)
PAGE = 100
NOT_TENANT = "https://uri.etsi.org/ngsi-ld/errors/TenantNotFound"
SKIP = {"id", "type", "@context"}

COLUMNS = (
    "tenant_id VARCHAR, entity_id VARCHAR, entity_type VARCHAR, attribute VARCHAR, observed_at_us BIGINT, "
    "value_json VARCHAR, row_json VARCHAR, row_hash VARCHAR"
)


class ScorpioError(RuntimeError):
    """Scorpio không trả lời hay trả lời không như đợi; tenant này không được ghi nhận lần này."""


def get(base: str, tenant: str, path: str, params: dict[str, str | int] | None = None):
    url = f"{base}/ngsi-ld/v1{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    request = urllib.request.Request(url, headers={"NGSILD-Tenant": tenant, "Accept": "application/json"})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            # Trang thiếu (206 hay Content-Range) mà coi là đủ thì lần đo bị bỏ qua mất vì mốc đã đi qua.
            if response.status == 206 or response.headers.get("Content-Range"):
                raise ScorpioError(f"Scorpio trả một phần kết quả cho {path}; giảm số ngày mỗi lần xuất")
            return json.load(response)
    except urllib.error.HTTPError as error:
        body = error.read()[:300].decode("utf-8", "replace")
        if error.code == 404 and NOT_TENANT in body:
            return None
        raise ScorpioError(f"Scorpio trả {error.code} cho {path}: {body}") from error
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        raise ScorpioError(f"không đọc được Scorpio ({error}); kiểm tra `make ps`") from error


def instants(value) -> list[dict]:
    # Một lần đo thì Scorpio trả một đối tượng, nhiều lần đo thì trả danh sách (như iot-bridge đã gặp).
    found = value if isinstance(value, list) else [value]
    return [item for item in found if isinstance(item, dict) and "observedAt" in item]


def micros(text: str) -> int:
    moment = datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    delta = moment - datetime(1970, 1, 1, tzinfo=UTC)
    return (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds


def rows_of(tenant: str, entity: dict, lower: datetime | None, upper: datetime) -> list[tuple]:
    """Các lần đo của một entity trong [lower, upper); lọc lại ở đây vì biên của timerel tùy broker."""
    low = micros(lower.isoformat()) if lower else None
    high = micros(upper.isoformat())
    rows = []
    for attribute, value in entity.items():
        if attribute in SKIP:
            continue
        for item in instants(value):
            at = micros(item["observedAt"])
            if (low is not None and at < low) or at >= high:
                continue
            row_json = json.dumps(
                {"entity": entity.get("id"), "attribute": attribute, "instance": item},
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
            )
            value_json = json.dumps(item.get("value"), sort_keys=True, ensure_ascii=False)
            rows.append(
                (
                    tenant,
                    entity.get("id"),
                    entity.get("type"),
                    attribute,
                    at,
                    value_json,
                    row_json,
                    manifest.row_hash(row_json),
                )
            )
    return rows


def window(lower: datetime | None, upper: datetime) -> dict[str, str]:
    stamp = "%Y-%m-%dT%H:%M:%SZ"
    if lower is None:
        return {"timerel": "before", "timeAt": upper.strftime(stamp)}
    # Lùi một giây ở biên dưới: broker có thể coi biên là mở; dòng thừa được lọc lại trong rows_of.
    return {
        "timerel": "between",
        "timeAt": (lower - timedelta(seconds=1)).strftime(stamp),
        "endTimeAt": (upper + timedelta(seconds=1)).strftime(stamp),
    }


def fetch(base: str, tenant: str, lower: datetime | None, upper: datetime) -> list[tuple]:
    """Mọi lần đo của tenant trong [lower, upper), mỗi lần đo một lần (trùng băm thì bỏ)."""
    types = get(base, tenant, "/types")
    if types is None:
        return []
    names = types.get("typeList", []) if isinstance(types, dict) else [t.get("typeName") for t in types]
    seen: dict[str, tuple] = {}
    for name in filter(None, names):
        offset = 0
        while True:
            params = {"type": name, "limit": PAGE, "offset": offset, **window(lower, upper)}
            page = get(base, tenant, "/temporal/entities", params) or []
            for entity in page:
                for row in rows_of(tenant, entity, lower, upper):
                    seen[row[-1]] = row
            if len(page) < PAGE:
                break
            offset += PAGE
    return list(seen.values())


def watermark(pg: pg8000.native.Connection, tenant: str) -> datetime | None:
    return pg.run(
        "SELECT max(window_end) FROM core.cold_exports WHERE kind = 'readings' AND tenant_id = :t", t=tenant
    )[0][0]


def load(duck: duckdb.DuckDBPyConnection, table: str, rows: list[tuple]) -> None:
    duck.execute(f"CREATE OR REPLACE TEMP TABLE {table} ({COLUMNS})")
    if rows:
        duck.executemany(f"INSERT INTO {table} VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)


def export(pg, duck, settings, tenant: str, upper: datetime, now: datetime) -> dict:
    """Xuất số đo của một tenant tới mốc upper; trả mục của báo cáo lần chạy."""
    lower = watermark(pg, tenant)
    report = {"source": f"readings/{tenant}", "rows": 0, "deleted": 0, "verified": None}
    if lower is not None and upper <= lower:
        return report
    rows = fetch(settings.scorpio_url, tenant, lower, upper)
    report["rows"] = len(rows)
    if not rows:
        return report
    key = manifest.object_key(f"readings/{tenant}", now)
    path = f"s3://{settings.bucket}/{key}"
    load(duck, "readings_batch", rows)
    duck.execute(f"COPY readings_batch TO '{path}' (FORMAT parquet)")
    file_sha, digest = manifest.check(duck, path, [row[-1] for row in rows])
    pg.run(
        "INSERT INTO core.cold_exports (kind, tenant_id, window_start, window_end, rows, object_key, "
        "file_sha256, rows_sha256) VALUES ('readings', :t, :s, :e, :n, :k, :f, :d)",
        t=tenant,
        s=lower,
        e=upper,
        n=len(rows),
        k=key,
        f=file_sha,
        d=digest,
    )
    report["verified"] = True
    report["file"] = key
    return report
