# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Chữ nhận dạng (OCR) của tệp tải lên làm căn cứ cho trợ lý hỏi văn bản (ADR 0092). Câu hỏi có `app` là
# FILES thì `documents` là mã tệp của /v1/files và `source` là bảng nối của gói gắn tệp vào một dòng. Chữ
# đọc qua quan hệ `file_text` của dòng nối, bằng token người hỏi: platform.file_texts không có trường gốc
# cho người dùng, nên tệp trong thư mục riêng của người khác không ra chữ dù cùng tenant. Đoạn tách cùng
# dạng Passage; xếp hạng, chọn câu và bước kiểm câu trích (retrieval.py, verify.py) giữ nguyên. Mỗi đoạn
# mang ocr=True để câu trả lời ghi rõ câu trích đến từ chữ nhận dạng.

import logging
import re

import httpx

from .config import settings
from .errors import Denied
from .retrieval import Caller, Passage

log = logging.getLogger("assistant.file_texts")
_client = httpx.Client(timeout=10)

# Chủ văn bản dành riêng cho tệp tải lên; scripts/check-app-manifest.py không cho gói nào lấy mã này.
FILES = "files"
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def query(source: str) -> str:
    """Dòng nối có tệp được hỏi, kèm chữ qua quan hệ; điều kiện đi qua quan hệ nên không cần biết cột tệp."""
    return (
        f"query FileTexts($ids: [uuid!]!) {{ rows: {source}(where: {{file_text: "
        '{file_id: {_in: $ids}, status: {_eq: "done"}}}) { file_text { tenant_id file_id name pages } } }'
    )


def fetch(caller: Caller, documents: list[str], source: str | None) -> list[Passage]:
    if not all(_UUID.match(document) for document in documents):
        raise Denied(400, "Câu hỏi về tệp tải lên phải nêu mã tệp (UUID chữ thường) trong documents.")
    if not source or not _IDENTIFIER.match(source):
        raise Denied(400, "Câu hỏi về tệp tải lên phải nêu bảng nối chứa tệp trong source.")
    try:
        response = _client.post(
            settings.graphql_url,
            json={"query": query(source), "variables": {"ids": documents}},
            headers={"Authorization": f"Bearer {caller.token}"},
        )
        payload = response.json()
    except (httpx.HTTPError, ValueError) as error:
        log.error("Không đọc được chữ nhận dạng qua GraphQL: %s", error)
        raise Denied(
            503, "Không đọc được chữ nhận dạng của tệp; báo người vận hành kiểm tra `make ps`."
        ) from error
    errors = payload.get("errors") if isinstance(payload, dict) else None
    # Bảng không có hay không có quan hệ file_text với người hỏi: lỗi của câu hỏi, không phải của máy chủ.
    if errors and all((e.get("extensions") or {}).get("code") == "validation-failed" for e in errors):
        raise Denied(400, f"Bảng nối {source} không có chữ nhận dạng mà bạn đọc được; mở tệp từ danh mục.")
    if not response.is_success or errors or not isinstance(payload.get("data"), dict):
        log.error("GraphQL trả %s: %s", response.status_code, str(payload)[:2000])
        raise Denied(
            502, "API dữ liệu từ chối câu đọc chữ nhận dạng; báo người vận hành xem log của assistant."
        )
    found: dict[str, dict] = {}
    for link in payload["data"].get("rows") or []:
        row = link.get("file_text")
        # Hasura đã lọc theo tenant của token; bỏ thêm ở đây như retrieval.fetch. Một tệp có thể nằm ở nhiều
        # dòng nối.
        if row and row["tenant_id"] == caller.tenant and row["file_id"] in documents:
            found.setdefault(row["file_id"], row)
    return [
        passage
        for row in sorted(found.values(), key=lambda row: documents.index(row["file_id"]))
        for passage in passages(row["file_id"], row["name"], row["pages"])
    ]


def passages(file_id: str, name: str, pages: list) -> list[Passage]:
    """Mỗi đoạn của mỗi trang là một Passage.

    Dịch vụ ocr đã nối các dòng của một đoạn và tách đoạn bằng dòng trống."""
    found = []
    for page_number, page in enumerate(pages, start=1):
        parts = [part.strip() for part in str(page).split("\n\n") if part.strip()]
        for number, part in enumerate(parts, start=1):
            found.append(
                Passage(
                    file_id,
                    name,
                    f"t{page_number}-d{number}",
                    f"Trang {page_number}, đoạn {number}",
                    part,
                    True,
                )
            )
    return found
