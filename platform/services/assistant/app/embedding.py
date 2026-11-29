# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Mô hình embedding của tìm theo nghĩa (ADR 0080), sau một giao diện nhỏ để đổi và so mô hình mà không sửa
# phần tìm. Cùng một nhà cung cấp tính véc-tơ cho câu hỏi (semantic.py) và cho đoạn văn bản (embed_cli.py,
# bộ cài gói gọi), nên hai phía luôn cùng mô hình, cùng cách chuẩn bị chữ. Nhà cung cấp đầu tiên là Ollama
# tại chỗ (profile `ai`); mọi lỗi đổi thành EmbeddingUnavailable để phía gọi quay về tìm theo từ khóa thay
# vì trả lỗi cho người hỏi.

import logging
from dataclasses import dataclass
from typing import Literal, Protocol

import httpx

from .config import settings

log = logging.getLogger("assistant.embedding")

Kind = Literal["query", "passage"]


class EmbeddingUnavailable(Exception):
    """Không tính được véc-tơ: chưa khai, chưa tải mô hình, nhà cung cấp không chạy hay trả sai dạng."""


@dataclass(frozen=True)
class EmbedderInfo:
    provider: str
    model: str
    # Digest trọng số ghim trong core/ollama/models.txt; lưu kèm véc-tơ, hàm tìm chỉ so véc-tơ cùng model và
    # digest.
    digest: str


class Embedder(Protocol):
    """Một mô hình embedding.

    `kind` cho mô hình cần chuẩn bị câu hỏi và đoạn khác nhau (tiền tố, tách từ, cắt theo giới hạn token);
    bge-m3 không cần, nhà cung cấp thứ hai đã xét trong ADR 0080 thì cần tách từ tiếng Việt."""

    info: EmbedderInfo

    def embed(self, texts: list[str], kind: Kind) -> list[list[float]]: ...


class OllamaEmbedder:
    def __init__(self, info: EmbedderInfo, client: httpx.Client | None = None):
        self.info = info
        self._client = client or httpx.Client(base_url=settings.ollama_url)

    def embed(self, texts: list[str], kind: Kind) -> list[list[float]]:
        # truncate: đoạn dài hơn cửa sổ của mô hình bị cắt thay vì làm hỏng cả lô.
        body = {"model": self.info.model, "input": texts, "truncate": True}
        try:
            timeout = settings.embed_query_timeout if kind == "query" else settings.timeout_seconds
            response = self._client.post("/api/embed", json=body, timeout=timeout)
            payload = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise EmbeddingUnavailable(f"không gọi được Ollama ({error}); bật bằng make ai-up") from error
        if response.status_code == 404:
            raise EmbeddingUnavailable(f"Ollama chưa có {self.info.model}; tải bằng make ai-up")
        if not response.is_success:
            raise EmbeddingUnavailable(f"Ollama trả {response.status_code}: {str(payload)[:200]}")
        return _vectors(payload.get("embeddings"), len(texts))


def _vectors(found: object, count: int) -> list[list[float]]:
    # Véc-tơ sai dạng mà vào CSDL thì hàm tìm báo lỗi ép kiểu cho mọi câu hỏi; kiểm ở đây để lỗi hiện đúng
    # chỗ.
    if not isinstance(found, list) or len(found) != count:
        raise EmbeddingUnavailable("nhà cung cấp trả số véc-tơ khác số đoạn gửi")
    dimensions = {len(vector) if isinstance(vector, list) else -1 for vector in found}
    if len(dimensions) != 1 or dimensions.pop() < 1:
        raise EmbeddingUnavailable("nhà cung cấp trả véc-tơ rỗng hay khác số chiều")
    if not all(isinstance(x, int | float) for vector in found for x in vector):
        raise EmbeddingUnavailable("nhà cung cấp trả véc-tơ có phần tử không phải số")
    return [[float(x) for x in vector] for vector in found]


PROVIDERS = {"ollama": OllamaEmbedder}


def embedder() -> Embedder:
    """Nhà cung cấp theo cấu hình; thiếu digest ghim hay tên lạ thì EmbeddingUnavailable."""
    factory = PROVIDERS.get(settings.embed_provider)
    if factory is None:
        known = ", ".join(sorted(PROVIDERS))
        raise EmbeddingUnavailable(
            f"ASSISTANT_EMBED_PROVIDER={settings.embed_provider} không có; chỉ nhận {known}"
        )
    if not settings.embed_digest:
        raise EmbeddingUnavailable(
            f"{settings.embed_model} chưa ghim digest trong core/ollama/models.txt (ASSISTANT_EMBED_MODEL)"
        )
    return factory(EmbedderInfo(settings.embed_provider, settings.embed_model, settings.embed_digest))


def vector_literal(vector: list[float]) -> str:
    """Dạng chữ của pgvector, `[0.1,0.2]`: GraphQL truyền véc-tơ dạng chuỗi, hàm tìm ép kiểu trong CSDL."""
    return "[" + ",".join(f"{x:.8g}" for x in vector) + "]"
