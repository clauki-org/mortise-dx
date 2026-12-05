# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Tìm kết hợp (ADR 0080): tính véc-tơ của câu hỏi, gọi hàm platform.search_passages qua GraphQL bằng token
# người hỏi để CSDL trả k đoạn gần nghĩa nhất trong tenant của token, rồi trộn độ tương đồng với điểm từ
# khóa của retrieval.py trên đúng tập ứng viên đó. Như retrieval.py, không có đường nào khác tới dữ liệu:
# không vai trò dịch vụ, không khóa quản trị. Mọi lỗi (chưa có mô hình, chưa có véc-tơ, Hasura từ chối) trả
# None để pipeline tìm theo từ khóa và ghi log.

import logging

import httpx

from . import embedding, retrieval
from .config import settings
from .embedding import EmbedderInfo, EmbeddingUnavailable
from .retrieval import Caller, Passage

log = logging.getLogger("assistant.semantic")
_client = httpx.Client(timeout=10)

# Tenant không phải tham số: Hasura điền phiên của token vào hàm (session_argument). Thứ tự trong CSDL không
# chắc còn giữ qua Hasura, nên sắp lại ở đây.
QUERY = """
query Search(
  $vector: String!, $model: String!, $digest: String!, $app: String!, $documents: jsonb!, $k: Int!
) {
  platform_search_passages(
    args: {
      query_vector: $vector, model: $model, model_digest: $digest, app: $app, documents: $documents, k: $k
    }
    order_by: {similarity: desc}
  ) { tenant_id similarity passage { document_id passage_id label text document { title } } }
}
"""


class SearchFailed(Exception):
    """Hasura không chạy được hàm tìm; pipeline quay về từ khóa."""


def search(
    caller: Caller, app: str, documents: list[str], vector: list[float], info: EmbedderInfo
) -> list[tuple[float, Passage]]:
    variables = {
        "vector": embedding.vector_literal(vector),
        "model": info.model,
        "digest": info.digest,
        "app": app,
        "documents": documents,
        "k": settings.vector_candidates,
    }
    try:
        response = _client.post(
            settings.graphql_url,
            json={"query": QUERY, "variables": variables},
            headers={"Authorization": f"Bearer {caller.token}"},
        )
        payload = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise SearchFailed(f"không gọi được GraphQL: {error}") from error
    if not response.is_success or payload.get("errors") or not isinstance(payload.get("data"), dict):
        raise SearchFailed(f"GraphQL trả {response.status_code}: {str(payload)[:500]}")
    return _matches(caller, payload["data"].get("platform_search_passages") or [])


def _matches(caller: Caller, rows: list[dict]) -> list[tuple[float, Passage]]:
    # Hàm và Hasura đã lọc theo tenant của token; bỏ thêm ở đây như retrieval.fetch, để một quyền khai sai
    # không đưa đoạn của tenant khác vào căn cứ. `passage` rỗng là quyền của knowledge_passages không cho
    # đọc đoạn đó.
    return [
        (
            float(row["similarity"]),
            Passage(
                row["passage"]["document_id"],
                row["passage"]["document"]["title"],
                row["passage"]["passage_id"],
                row["passage"]["label"],
                row["passage"]["text"],
            ),
        )
        for row in rows
        if row["tenant_id"] == caller.tenant and row.get("passage")
    ]


def combine(
    question: str, matches: list[tuple[float, Passage]], weight: float
) -> list[tuple[float, Passage]]:
    """Điểm trộn (1 - weight) x điểm từ khóa + weight x độ tương đồng, cao trước.

    Điểm từ khóa tính trên tập ứng viên, không trên mọi đoạn được phép: không đọc mọi đoạn là mục đích của
    cách tìm này. Độ tương đồng cosine âm (ngược nghĩa) tính là 0 để cùng thang 0 tới 1 với điểm từ khóa."""
    keyword = {passage: score for score, passage in retrieval.rank(question, [p for _, p in matches])}
    scored = [
        ((1 - weight) * keyword.get(passage, 0.0) + weight * max(similarity, 0.0), passage)
        for similarity, passage in matches
    ]
    return sorted(scored, key=lambda item: item[0], reverse=True)


def ranked(
    caller: Caller, shelves: dict[str, list[str]], question: str
) -> list[tuple[float, Passage]] | None:
    """Đoạn xếp theo điểm trộn, hay None khi phải quay về tìm theo từ khóa (đã ghi log lý do). `shelves`: mã
    văn bản theo gói; hàm tìm của CSDL nhận một gói mỗi lần, nên kho chung tìm từng gói rồi trộn chung một
    thang (cùng mô hình, cùng độ tương đồng cosine)."""
    try:
        model = embedding.embedder()
        vector = model.embed([question], "query")[0]
        matches = [
            match
            for app, documents in shelves.items()
            for match in search(caller, app, documents, vector, model.info)
        ]
    except (EmbeddingUnavailable, SearchFailed) as problem:
        log.warning("Tìm theo nghĩa không dùng được, tìm theo từ khóa: %s", problem)
        return None
    if not matches:
        # Văn bản chưa có véc-tơ của mô hình này (chưa chạy make assistant-embed) cũng ra rỗng.
        log.info("Không có véc-tơ của %s cho các văn bản được hỏi, tìm theo từ khóa", model.info.model)
        return None
    return combine(question, matches, settings.hybrid_weight)
