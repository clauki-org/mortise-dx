# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Chữ nhận dạng (OCR) của tệp tải lên làm căn cứ cho trợ lý hỏi văn bản (ADR 0092). Câu hỏi có `app` là FILES
# thì `documents` là mã tệp của /v1/files; chữ đọc từ platform.file_texts qua GraphQL bằng token người hỏi,
# như retrieval.fetch đọc văn bản của gói, rồi tách thành đoạn cùng dạng Passage. Xếp hạng, chọn câu và bước
# kiểm câu trích (retrieval.py, verify.py) giữ nguyên. Mỗi đoạn mang ocr=True để câu trả lời ghi rõ câu trích
# đến từ chữ nhận dạng.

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

QUERY = """
query FileTexts($ids: [uuid!]!) {
  platform_file_texts(where: {file_id: {_in: $ids}, status: {_eq: "done"}}) { tenant_id file_id name pages }
}
"""


def fetch(caller: Caller, documents: list[str]) -> list[Passage]:
    if not all(_UUID.match(document) for document in documents):
        raise Denied(400, "Câu hỏi về tệp tải lên phải nêu mã tệp (UUID chữ thường) trong documents.")
    try:
        response = _client.post(
            settings.graphql_url,
            json={"query": QUERY, "variables": {"ids": documents}},
            headers={"Authorization": f"Bearer {caller.token}"},
        )
        payload = response.json()
    except (httpx.HTTPError, ValueError) as error:
        log.error("Không đọc được chữ nhận dạng qua GraphQL: %s", error)
        raise Denied(
            503, "Không đọc được chữ nhận dạng của tệp; báo người vận hành kiểm tra `make ps`."
        ) from error
    if not response.is_success or payload.get("errors") or not isinstance(payload.get("data"), dict):
        log.error("GraphQL trả %s: %s", response.status_code, str(payload)[:2000])
        raise Denied(
            502, "API dữ liệu từ chối câu đọc chữ nhận dạng; báo người vận hành xem log của assistant."
        )
    rows = payload["data"].get("platform_file_texts") or []
    # Hasura đã lọc theo tenant của token; bỏ thêm ở đây như retrieval.fetch.
    return [
        passage
        for row in sorted(rows, key=lambda row: documents.index(row["file_id"]))
        if row["tenant_id"] == caller.tenant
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
