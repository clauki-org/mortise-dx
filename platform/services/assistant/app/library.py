# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kho tài liệu chung của đơn vị, mức 1 (ADR 0021, bổ sung 2026-12-05): mục trợ lý khai `documents: unit` thì
# hỏi mọi văn bản đã nạp cho đơn vị của người hỏi (platform.knowledge_documents), không chỉ văn bản của gói.
# Ở đây chỉ chọn văn bản nào được tìm, nhóm theo gói; đọc đoạn vẫn là retrieval.py và semantic.py, bằng
# token người hỏi, nên Hasura vẫn lọc theo tenant. Văn bản mẫu của lõi (`core`, hư cấu) không vào kho của
# gói khác, và văn bản của gói đã tắt ở đơn vị (ADR 0065) không được tìm: danh sách gói đang bật đọc từ
# platform_apps_by_tenant, như ô chuyển app.

from dataclasses import dataclass

from . import retrieval
from .retrieval import Caller

UNIT = "unit"
CORE = "core"
# Mã gói của văn bản quản trị đơn vị tự tải lên (ADR 0119); không là gói nào nên không có trong danh sách
# gói bật.
UPLOADED = "unit"

APPS = "query Apps { platform_apps_by_tenant { tenant_id app } }"
DOCUMENTS = """
query Shelf($apps: [String!]!) {
  platform_knowledge_documents(where: {app: {_in: $apps}}, order_by: [{app: asc}, {document_id: asc}]) {
    tenant_id app document_id title
  }
}
"""


@dataclass(frozen=True)
class Document:
    app: str
    document_id: str
    title: str


def is_unit(documents: object) -> bool:
    return documents == UNIT


def shelf(caller: Caller, app: str, documents: list[str] | str) -> list[Document]:
    """Văn bản được tìm cho mục trợ lý của gói `app`. Danh sách khai sẵn giữ nguyên thứ tự khai, tên đọc từ
    CSDL (văn bản chưa nạp thì dùng mã); `unit` là mọi văn bản của các gói đang bật ở đơn vị, cộng văn bản của
    chính gói `app` và văn bản đơn vị tự tải lên, trừ văn bản mẫu của lõi khi mục không phải của lõi."""
    if not is_unit(documents):
        titles = retrieval.titles(caller, app, list(documents))
        return [Document(app, document, title) for document, title in zip(documents, titles, strict=True)]
    apps = {row["app"] for row in _rows(caller, APPS, {}, "platform_apps_by_tenant")} | {app, UPLOADED}
    if app != CORE:
        apps.discard(CORE)
    rows = _rows(caller, DOCUMENTS, {"apps": sorted(apps)}, "platform_knowledge_documents")
    return [Document(row["app"], row["document_id"], row["title"]) for row in rows]


def groups(caller: Caller, app: str, documents: list[str] | str) -> dict[str, list[str]]:
    """Mã văn bản theo gói, để tìm đoạn từng gói một: đoạn của hai gói có thể trùng mã văn bản. Danh sách khai
    sẵn không cần đọc gì thêm."""
    if not is_unit(documents):
        return {app: list(documents)}
    found: dict[str, list[str]] = {}
    for document in shelf(caller, app, documents):
        found.setdefault(document.app, []).append(document.document_id)
    return found


def _rows(caller: Caller, query: str, variables: dict, field: str) -> list[dict]:
    # Hasura đã lọc theo tenant của token; bỏ thêm ở đây như retrieval.fetch.
    rows = retrieval.post(caller, {"query": query, "variables": variables}).get(field) or []
    return [row for row in rows if row.get("tenant_id") == caller.tenant]
