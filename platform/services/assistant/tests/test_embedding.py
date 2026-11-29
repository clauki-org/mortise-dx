# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử giao diện mô hình embedding (ADR 0080) không cần Ollama: thân yêu cầu gửi đi, mọi lỗi (chưa chạy,
# chưa tải mô hình, trả sai dạng) thành EmbeddingUnavailable để phía gọi quay về từ khóa, digest đọc theo
# tên trong tệp ghim, và lệnh embed_cli mà bộ cài gói gọi. Ollama được thay bằng máy chủ giả trong tiến
# trình (httpx.MockTransport).

import dataclasses
import io
import json

import httpx
import pytest

from app import embed_cli, embedding
from app.config import settings
from app.embedding import EmbedderInfo, EmbeddingUnavailable, OllamaEmbedder

INFO = EmbedderInfo("ollama", "bge-m3:567m", "sha256:abc")


def ollama(status: int, body: dict, seen: list | None = None) -> OllamaEmbedder:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=body)

    client = httpx.Client(base_url="http://ollama.invalid", transport=httpx.MockTransport(handler))
    return OllamaEmbedder(INFO, client)


def test_sends_every_text_in_one_call():
    seen: list[httpx.Request] = []
    vectors = ollama(200, {"embeddings": [[0.1, 0.2], [0.3, 0.4]]}, seen).embed(["a", "b"], "passage")
    assert vectors == [[0.1, 0.2], [0.3, 0.4]]
    assert seen[0].url.path == "/api/embed"
    assert json.loads(seen[0].content) == {"model": "bge-m3:567m", "input": ["a", "b"], "truncate": True}


def test_model_not_pulled_is_unavailable():
    with pytest.raises(EmbeddingUnavailable, match="make ai-up"):
        ollama(404, {"error": "model not found"}).embed(["a"], "query")


def test_ollama_not_running_is_unavailable():
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    client = httpx.Client(base_url="http://ollama.invalid", transport=httpx.MockTransport(refuse))
    with pytest.raises(EmbeddingUnavailable, match="make ai-up"):
        OllamaEmbedder(INFO, client).embed(["a"], "query")


@pytest.mark.parametrize(
    "body",
    [{"embeddings": [[0.1]]}, {"embeddings": [[0.1], [0.2, 0.3]]}, {"embeddings": [[], []]}, {}],
)
def test_malformed_reply_is_unavailable(body):
    with pytest.raises(EmbeddingUnavailable):
        ollama(200, body).embed(["a", "b"], "passage")


def test_digest_is_read_by_name_from_the_pin_file():
    assert settings.embed_model == "bge-m3:567m"
    assert settings.embed_digest == "sha256:daec91ffb5dd0c27411bd71f29932917c49cf529a641d0168496c3a501e3062c"
    # Dòng đầu vẫn là mô hình sinh.
    assert settings.model == "qwen3.5:4b"


def test_unknown_provider_or_unpinned_model_is_unavailable(monkeypatch):
    monkeypatch.setattr(embedding, "settings", dataclasses.replace(settings, embed_provider="tei"))
    with pytest.raises(EmbeddingUnavailable, match="chỉ nhận ollama"):
        embedding.embedder()
    monkeypatch.setattr(embedding, "settings", dataclasses.replace(settings, embed_digest=None))
    with pytest.raises(EmbeddingUnavailable, match="chưa ghim"):
        embedding.embedder()


def test_vector_literal_is_pgvector_text():
    assert embedding.vector_literal([0.5, -1.0, 1e-9]) == "[0.5,-1,1e-09]"


class Fixed:
    info = INFO

    def embed(self, texts, kind):
        assert kind == "passage"
        return [[float(len(text))] for text in texts]


def test_cli_embeds_stdin_in_order(monkeypatch, capsys):
    monkeypatch.setattr(embed_cli, "embedder", Fixed)
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(["a"] * 20 + ["bb"])))
    assert embed_cli.main(["passages"]) == 0
    assert json.loads(capsys.readouterr().out) == [[1.0]] * 20 + [[2.0]]


def test_cli_reports_missing_model_with_its_own_exit_code(monkeypatch, capsys):
    def missing():
        raise EmbeddingUnavailable("Ollama chưa có bge-m3:567m")

    monkeypatch.setattr(embed_cli, "embedder", missing)
    assert embed_cli.main(["info"]) == 3
    assert "bge-m3" in capsys.readouterr().err


def test_cli_rejects_bad_input(monkeypatch):
    monkeypatch.setattr(embed_cli, "embedder", Fixed)
    monkeypatch.setattr("sys.stdin", io.StringIO("không phải JSON"))
    assert embed_cli.main(["passages"]) == 2
    assert embed_cli.main(["other"]) == 2


def test_question_waits_only_the_short_embedding_timeout():
    seen: list[httpx.Request] = []
    ollama(200, {"embeddings": [[0.1]]}, seen).embed(["câu hỏi"], "query")
    ollama(200, {"embeddings": [[0.1]]}, seen).embed(["đoạn"], "passage")
    assert seen[0].extensions["timeout"]["read"] == settings.embed_query_timeout
    assert seen[1].extensions["timeout"]["read"] == settings.timeout_seconds


def test_slow_model_is_unavailable():
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    client = httpx.Client(base_url="http://ollama.invalid", transport=httpx.MockTransport(slow))
    with pytest.raises(EmbeddingUnavailable):
        OllamaEmbedder(INFO, client).embed(["a"], "query")
