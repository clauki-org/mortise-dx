# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Văn bản của đơn vị trong CSDL (ADR 0119), bằng vai trò CSDL `assistant`. Mọi câu lọc theo tenant trong token
# người gọi, do unit_documents.py truyền vào; câu ghi và xóa văn bản còn ghim `app = 'unit'`, nên dịch vụ
# không sửa được văn bản do bộ cài gói nạp. Ghi văn bản trong một giao dịch có `mortise.actor` là `sub` của
# người tải, để nhật ký thay đổi (core.audit_attach của hai bảng, ADR 0009) ghi đúng người. Véc-tơ (ADR 0080)
# dùng cùng phép thử lỗi thời với bộ cài gói (scripts/app_embeddings.py): khác mô hình, khác digest hay chữ đã
# đổi.

import json
import logging

import pg8000.native
from pg8000.exceptions import DatabaseError, InterfaceError

from .config import settings
from .errors import Denied

log = logging.getLogger("assistant.unit_store")

UNIT = "unit"
UNAVAILABLE = (
    "Không đọc hay ghi được văn bản trong CSDL; thử lại sau ít phút, nếu vẫn lỗi báo người vận hành."
)

# Một dòng mỗi văn bản của đơn vị, mọi chủ sở hữu: văn bản của gói, văn bản mẫu và văn bản đơn vị tải lên. Số
# đoạn có véc-tơ còn dùng được tính như PENDING_SQL của bộ cài, chỉ khác là đếm thay vì liệt kê.
LIST_SQL = """
SELECT d.app, d.document_id, d.title, d.source_url, d.file_id::text, d.uploaded_by, d.created_at,
    count(p.passage_id)::int,
    count(e.passage_id) FILTER (WHERE e.model = :model AND e.model_digest = :digest
        AND e.content_sha256 = platform.passage_content_sha256(p.label, p.text))::int
FROM platform.knowledge_documents d
LEFT JOIN platform.knowledge_passages p USING (tenant_id, app, document_id)
LEFT JOIN platform.knowledge_passage_embeddings e USING (tenant_id, app, document_id, passage_id)
WHERE d.tenant_id = :tenant
GROUP BY d.app, d.document_id, d.title, d.source_url, d.file_id, d.uploaded_by, d.created_at
ORDER BY d.app = :unit DESC, d.created_at DESC, d.title
"""

INSERT_DOCUMENT = """
INSERT INTO platform.knowledge_documents
    (tenant_id, app, document_id, title, source_url, source_sha256, retrieved, file_id, uploaded_by)
VALUES (:tenant, :unit, :document_id, :title, :source_url, :sha256, current_date, CAST(:file_id AS uuid),
    :sub)
"""

INSERT_PASSAGES = """
INSERT INTO platform.knowledge_passages (tenant_id, app, document_id, passage_id, position, label, text)
SELECT :tenant, :unit, :document_id, x.id, x.position, x.label, x.text
FROM jsonb_to_recordset(CAST(:passages AS jsonb)) AS x(id text, position integer, label text, text text)
"""

# Đoạn và véc-tơ đi theo khóa ngoại ON DELETE CASCADE; nhật ký ghi cả văn bản lẫn từng đoạn bị xóa.
DELETE_DOCUMENT = """
DELETE FROM platform.knowledge_documents
WHERE tenant_id = :tenant AND app = :unit AND document_id = :document_id
RETURNING file_id::text
"""

PENDING_SQL = """
SELECT p.app, p.document_id, p.passage_id, p.label, p.text, platform.passage_content_sha256(p.label, p.text)
FROM platform.knowledge_passages p
LEFT JOIN platform.knowledge_passage_embeddings e USING (tenant_id, app, document_id, passage_id)
WHERE p.tenant_id = :tenant
    AND (e.tenant_id IS NULL OR e.model <> :model OR e.model_digest <> :digest
        OR e.content_sha256 <> platform.passage_content_sha256(p.label, p.text))
ORDER BY p.app = :unit DESC, p.document_id, p.position
LIMIT :limit
"""

UPSERT_EMBEDDINGS = """
INSERT INTO platform.knowledge_passage_embeddings AS k
    (tenant_id, app, document_id, passage_id, model, model_digest, content_sha256, dimensions, embedding)
SELECT :tenant, x.app, x.document_id, x.passage_id, :model, :digest, x.sha256,
    vector_dims(x.embedding::vector), x.embedding::vector
FROM jsonb_to_recordset(CAST(:rows AS jsonb))
    AS x(app text, document_id text, passage_id text, sha256 text, embedding text)
ON CONFLICT (tenant_id, app, document_id, passage_id) DO UPDATE
    SET model = EXCLUDED.model, model_digest = EXCLUDED.model_digest,
    content_sha256 = EXCLUDED.content_sha256, dimensions = EXCLUDED.dimensions,
    embedding = EXCLUDED.embedding, embedded_at = now()
"""


def _connect() -> pg8000.native.Connection:
    try:
        return pg8000.native.Connection(
            settings.db_user,
            host=settings.db_host,
            database=settings.db_name,
            password=settings.db_password,
            timeout=10,
        )
    except (InterfaceError, DatabaseError) as error:
        log.error("Không kết nối được CSDL: %s", error)
        raise Denied(503, UNAVAILABLE) from error


def _transaction(statements: list[tuple[str, dict]], actor: str | None = None) -> list[list]:
    """Chạy các câu trong một giao dịch, trả dòng của câu cuối; lỗi giữa chừng thì không câu nào được ghi."""
    connection = _connect()
    try:
        connection.run("BEGIN")
        if actor is not None:
            # set_config(..., true) chỉ sống trong giao dịch này: nhật ký đọc người làm từ đây.
            connection.run("SELECT set_config('mortise.actor', :actor, true)", actor=actor)
        rows: list[list] = []
        for sql, params in statements:
            rows = connection.run(sql, **params)
        connection.run("COMMIT")
        return rows
    except (InterfaceError, DatabaseError) as error:
        log.error("CSDL từ chối câu của văn bản đơn vị: %s", error)
        raise Denied(503, UNAVAILABLE) from error
    finally:
        connection.close()


def documents(tenant: str) -> list[dict]:
    rows = _transaction(
        [(LIST_SQL, {"tenant": tenant, "unit": UNIT, "model": settings.embed_model, "digest": _digest()})]
    )
    keys = (
        "app",
        "document_id",
        "title",
        "source_url",
        "file_id",
        "uploaded_by",
        "created_at",
        "passages",
        "embedded",
    )
    return [dict(zip(keys, row, strict=True)) for row in rows]


def save(tenant: str, sub: str, document: dict, passages: list[dict]) -> None:
    common = {"tenant": tenant, "unit": UNIT, "document_id": document["document_id"]}
    rows = [
        {"id": p["id"], "position": i, "label": p["label"], "text": p["text"]} for i, p in enumerate(passages)
    ]
    _transaction(
        [
            (
                INSERT_DOCUMENT,
                common
                | {
                    "title": document["title"],
                    "source_url": document["source_url"],
                    "sha256": document["sha256"],
                    "file_id": document["file_id"],
                    "sub": sub,
                },
            ),
            (INSERT_PASSAGES, common | {"passages": json.dumps(rows, ensure_ascii=False)}),
        ],
        actor=sub,
    )


def delete(tenant: str, sub: str, document_id: str) -> bool:
    """Xóa văn bản đơn vị tải lên; False khi không có văn bản đó trong đơn vị, hay đó là văn bản của gói."""
    params = {"tenant": tenant, "unit": UNIT, "document_id": document_id}
    return bool(_transaction([(DELETE_DOCUMENT, params)], actor=sub))


def pending(tenant: str, model: str, digest: str, limit: int) -> list[dict]:
    rows = _transaction(
        [(PENDING_SQL, {"tenant": tenant, "unit": UNIT, "model": model, "digest": digest, "limit": limit})]
    )
    keys = ("app", "document_id", "passage_id", "label", "text", "sha256")
    return [dict(zip(keys, row, strict=True)) for row in rows]


def store_vectors(tenant: str, model: str, digest: str, rows: list[dict]) -> None:
    params = {"tenant": tenant, "model": model, "digest": digest, "rows": json.dumps(rows)}
    _transaction([(UPSERT_EMBEDDINGS, params)])


def _digest() -> str:
    # Chưa ghim digest thì không véc-tơ nào được coi là còn dùng được, như hàm tìm (ADR 0080).
    return settings.embed_digest or ""
