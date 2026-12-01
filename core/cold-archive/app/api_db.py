# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Danh mục tệp của lake-api trong PostgreSQL, bằng vai trò lake_api: chỉ đọc core.lake_files,
# core.cold_exports, core.cold_sources, core.audit_concealed và cột id, parent_id của core.tenants (migration
# 20261206150000). Dịch vụ không đọc bảng nghiệp vụ nào; mọi dữ liệu trả người gọi đến từ tệp Parquet mà danh
# mục này chỉ ra.

import logging

import pg8000.native
from pg8000.exceptions import DatabaseError, InterfaceError

from .api_config import settings
from .api_policy import Denied

log = logging.getLogger("lake-api.db")


def run(sql: str, **params) -> list[list]:
    try:
        connection = pg8000.native.Connection(
            settings.db_user,
            host=settings.db_host,
            database=settings.db_name,
            password=settings.db_password,
            timeout=10,
        )
    except (InterfaceError, DatabaseError, OSError) as error:
        log.error("Không kết nối được CSDL: %s", error)
        raise Denied(
            503, "Không kết nối được CSDL; báo người vận hành kiểm tra dịch vụ postgres (`make ps`)."
        ) from error
    try:
        return connection.run(sql, **params)
    except (InterfaceError, DatabaseError) as error:
        log.error("Truy vấn danh mục kho dữ liệu lỗi: %s", error)
        raise Denied(
            503, "CSDL báo lỗi khi đọc danh mục kho dữ liệu; báo người vận hành (`make ps`)."
        ) from error
    finally:
        connection.close()


def children(tenant: str) -> list[str]:
    """Đơn vị con trực tiếp (ADR 0016: không tính cháu)."""
    return [row[0] for row in run("SELECT id FROM core.tenants WHERE parent_id = :t ORDER BY id", t=tenant)]


def latest_files(aggregate: str, tenants: list[str]) -> list[dict]:
    rows = run(
        "SELECT DISTINCT ON (tenant_id) tenant_id, object_key, encode(file_sha256, 'hex'), built_at "
        "FROM core.lake_files WHERE aggregate = :a AND tenant_id = ANY(:t) ORDER BY tenant_id, id DESC",
        a=aggregate,
        t=tenants,
    )
    return [{"tenant": t, "object_key": k, "sha256": s, "built_at": b} for t, k, s, b in rows]


def closed_sources() -> list[dict]:
    """Nguồn dữ liệu đã đóng có tệp trong kho lạnh, kể cả nguồn của gói đã gỡ (ADR 0087)."""
    # Gói đã gỡ thì không còn dòng trong core.cold_sources để biết bảng gốc có bị giấu không; coi như bị giấu,
    # như ADR 0089 giữ tên bảng của gói đã gỡ trong danh sách giấu.
    rows = run(
        "SELECT e.app, e.relation, count(*), "
        "NOT EXISTS (SELECT 1 FROM core.cold_sources s WHERE s.app = e.app AND s.relation = e.relation) "
        "OR EXISTS (SELECT 1 FROM core.cold_sources s JOIN core.audit_concealed c "
        "ON c.table_name = s.db_schema || '.' || s.relation WHERE s.app = e.app AND s.relation = e.relation) "
        "FROM core.cold_exports e WHERE e.kind = 'closed' GROUP BY e.app, e.relation "
        "ORDER BY e.app, e.relation"
    )
    return [{"app": a, "relation": r, "files": n, "hidden": bool(h)} for a, r, n, h in rows]


def export_files(kind: str, tenant: str, app: str, relation: str) -> list[dict]:
    """Tệp của một nguồn: số đo chỉ tệp của đơn vị; dữ liệu đã đóng mọi tệp của nguồn (lọc dòng sau)."""
    if kind == "readings":
        rows = run(
            "SELECT id, object_key, encode(file_sha256, 'hex'), created_at FROM core.cold_exports "
            "WHERE kind = 'readings' AND tenant_id = :t ORDER BY id DESC",
            t=tenant,
        )
    else:
        rows = run(
            "SELECT id, object_key, encode(file_sha256, 'hex'), created_at FROM core.cold_exports "
            "WHERE kind = 'closed' AND app = :a AND relation = :r ORDER BY id DESC",
            a=app,
            r=relation,
        )
    return [{"id": i, "object_key": k, "sha256": s, "created_at": c} for i, k, s, c in rows]


def export_file(file_id: int) -> dict | None:
    rows = run(
        "SELECT id, kind, tenant_id, app, relation, object_key, rows, file_sha256, rows_sha256 "
        "FROM core.cold_exports WHERE id = :i",
        i=file_id,
    )
    if not rows:
        return None
    keys = ("id", "kind", "tenant", "app", "relation", "object_key", "rows", "file_sha256", "rows_sha256")
    return dict(zip(keys, rows[0], strict=True))
