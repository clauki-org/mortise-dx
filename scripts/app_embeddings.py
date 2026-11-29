# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Véc-tơ của đoạn văn bản cho tìm theo nghĩa (ADR 0080). scripts/app-deploy.py gọi sau mỗi lần nạp văn bản
# (cài gói, make seed) và qua lệnh `embed` (make assistant-embed). Đọc đoạn chưa có véc-tơ của mô hình
# đang cấu hình, hay có véc-tơ lỗi thời (mô hình, digest hay chữ đã đổi), tính véc-tơ trong container
# assistant (app/embed_cli.py, cùng nhà cung cấp mà trợ lý dùng cho câu hỏi) rồi ghi bằng psql. Bộ cài
# chép mỗi đoạn cho mọi tenant, nên mỗi chữ chỉ tính một lần. Thiếu mô hình hay container thì không lỗi
# khi cài: đoạn chưa có véc-tơ và trợ lý tìm theo từ khóa.

import json
import secrets
import subprocess
from collections.abc import Callable

# Chữ được tính véc-tơ là nhãn, xuống dòng, nội dung: đúng chữ mà platform.passage_content_sha256 băm.
PENDING_SQL = """
SELECT coalesce(json_agg(json_build_object(
    'tenant_id', p.tenant_id, 'app', p.app, 'document_id', p.document_id, 'passage_id', p.passage_id,
    'label', p.label, 'text', p.text, 'sha256', platform.passage_content_sha256(p.label, p.text))), '[]')
FROM platform.knowledge_passages p
LEFT JOIN platform.knowledge_passage_embeddings e USING (tenant_id, app, document_id, passage_id)
WHERE e.tenant_id IS NULL OR e.model <> :'model' OR e.model_digest <> :'digest'
    OR e.content_sha256 <> platform.passage_content_sha256(p.label, p.text);
"""

# Dòng véc-tơ đi trong chính câu SQL qua stdin, không qua biến psql: biến psql là một tham số dòng lệnh,
# và Linux không nhận tham số dài quá 128 KiB, chỉ khoảng mười véc-tơ 1024 chiều.
UPSERT_SQL = """
INSERT INTO platform.knowledge_passage_embeddings AS k
    (tenant_id, app, document_id, passage_id, model, model_digest, content_sha256, dimensions, embedding)
SELECT x.tenant_id, x.app, x.document_id, x.passage_id, :'model', :'digest', x.sha256,
    vector_dims(x.embedding::vector), x.embedding::vector
FROM jsonb_to_recordset({rows}::jsonb) AS x(tenant_id text, app text, document_id text, passage_id text,
    sha256 text, embedding text)
ON CONFLICT (tenant_id, app, document_id, passage_id) DO UPDATE
    SET model = EXCLUDED.model, model_digest = EXCLUDED.model_digest,
    content_sha256 = EXCLUDED.content_sha256, dimensions = EXCLUDED.dimensions,
    embedding = EXCLUDED.embedding, embedded_at = now();
"""

# Mã thoát của app/embed_cli.py khi chưa có mô hình.
MODEL_MISSING = 3


class Unavailable(Exception):
    """Không tính được véc-tơ: container assistant không chạy, hay chưa có mô hình."""


def assistant(command: str, stdin: str = "") -> str:
    # Lệnh cố định; dữ liệu đi qua stdin chứ không qua dòng lệnh.
    run = ["docker", "compose", "exec", "-T", "assistant", "python", "-m", "app.embed_cli", command]
    try:
        result = subprocess.run(run, input=stdin, capture_output=True, text=True, check=False)  # noqa: S603
    except OSError as error:
        raise Unavailable(f"không chạy được docker compose ({error})") from error
    if result.returncode == MODEL_MISSING:
        raise Unavailable(result.stderr.strip())
    if result.returncode != 0:
        raise Unavailable(f"container assistant báo lỗi: {result.stderr.strip()[:500]}; kiểm make ps")
    return result.stdout


def vectors(texts: list[str]) -> dict[str, str]:
    """Chữ → véc-tơ dạng chữ của pgvector, mỗi chữ khác nhau tính một lần."""
    unique = sorted(set(texts))
    if not unique:
        return {}
    found = json.loads(assistant("passages", json.dumps(unique, ensure_ascii=False)))
    return {
        text: "[" + ",".join(f"{x:.8g}" for x in vector) + "]"
        for text, vector in zip(unique, found, strict=True)
    }


def dollar_quoted(text: str) -> str:
    """Hằng chuỗi của PostgreSQL bằng dấu đô la, nhãn ngẫu nhiên không có trong `text` nên không cần thoát."""
    tag = f"$rows_{secrets.token_hex(8)}$"
    if tag in text:
        raise SystemExit("embedding: trùng nhãn hằng chuỗi; chạy lại lệnh")
    return f"{tag}{text}{tag}"


def embed(psql: Callable[..., str], strict: bool) -> None:
    """Tính véc-tơ còn thiếu. `strict` (lệnh embed) thì thiếu mô hình là lỗi; khi cài thì chỉ in cảnh báo."""
    try:
        model = json.loads(assistant("info"))
        pending = json.loads(psql(PENDING_SQL, model=model["model"], digest=model["digest"]) or "[]")
        texts = {(row["label"], row["text"]): f"{row['label']}\n{row['text']}" for row in pending}
        computed = vectors(list(texts.values()))
    except (Unavailable, ValueError, KeyError) as problem:
        message = f"embedding: chưa tính véc-tơ cho đoạn văn bản ({problem}); trợ lý tìm theo từ khóa"
        if strict:
            raise SystemExit(
                message + ". Bật mô hình bằng make ai-up rồi chạy lại make assistant-embed."
            ) from None
        print(message + "; sau make ai-up chạy make assistant-embed")
        return
    rows = [
        {key: row[key] for key in ("tenant_id", "app", "document_id", "passage_id", "sha256")}
        | {"embedding": computed[texts[(row["label"], row["text"])]]}
        for row in pending
    ]
    if rows:
        sql = UPSERT_SQL.replace("{rows}", dollar_quoted(json.dumps(rows, ensure_ascii=False)))
        psql(sql, model=model["model"], digest=model["digest"])
    print(f"embedding: {len(rows)} đoạn ({len(computed)} chữ khác nhau) có véc-tơ mới của {model['model']}")
