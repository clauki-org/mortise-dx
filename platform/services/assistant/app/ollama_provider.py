# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Lời gọi mô hình tại chỗ qua Ollama (ADR 0021, profile `ai`), nhà cung cấp mặc định mà providers.py chọn.
# Prompt, schema, kiểm dạng câu trả lời và dòng log mỗi lời gọi dùng chung với API tương thích OpenAI, nằm ở
# model.py; tệp này chỉ dựng thân yêu cầu của Ollama và đổi lỗi kết nối, quá giờ, thiếu mô hình thành lý do
# cho người hỏi.

import logging
import time

import httpx

from .config import settings
from .errors import Denied
from .model import ANSWER_SCHEMA, NOT_RUNNING, TOO_SLOW, TRUNCATED, answer_messages, log_call, parse_reply
from .retrieval import Sentence
from .schemas import ModelInfo

log = logging.getLogger("assistant.model")


class Ollama:
    def __init__(self, client: httpx.Client | None = None):
        self._client = client or httpx.Client(base_url=settings.ollama_url)
        self.info = ModelInfo(name=settings.model, provider="ollama", location="local", host=None)

    def generate(self, question: str, sentences: list[Sentence], timeout: float | None = None) -> dict:
        content = self.chat(
            answer_messages(question, sentences), ANSWER_SCHEMA, "answer", timeout or settings.timeout_seconds
        )
        return parse_reply(content, "Ollama")

    def chat(
        self,
        messages: list[dict],
        schema: dict,
        name: str,
        timeout: float,
        max_tokens: int | None = None,
        context_tokens: int | None = None,
    ) -> str | None:
        """Nội dung mô hình sinh theo `schema`, hay None khi phản hồi không có nội dung.

        `name` chỉ có nghĩa với API tương thích OpenAI; Ollama nhận JSON Schema trần ở `format`.
        `max_tokens` thay trần ASSISTANT_NUM_PREDICT cho lời gọi cần sinh dài hơn (bản nháp cấu hình gói).
        `context_tokens` đặt num_ctx: thiếu nó, Ollama cắt prompt dài hơn cửa sổ mặc định mà không báo lỗi;
        API tương thích OpenAI tự chọn cửa sổ nên bỏ qua số này."""
        body = {
            "model": settings.model,
            "messages": messages,
            "format": schema,
            "stream": False,
            # Không cho mô hình viết phần suy nghĩ trước câu trả lời: tốn thời gian sinh mà không được dùng.
            "think": False,
            "options": {"temperature": 0, "num_predict": max_tokens or settings.num_predict},
        }
        if context_tokens:
            body["options"]["num_ctx"] = context_tokens
        started = time.monotonic()
        response = self._post(body, timeout)
        try:
            payload = response.json()
        except ValueError:
            payload = None
        if not isinstance(payload, dict):
            log.error("Ollama trả nội dung không phải JSON: %s", response.text[:2000])
            return None
        stop = payload.get("done_reason")
        log_call("ollama", payload.get("prompt_eval_count"), payload.get("eval_count"), stop, started)
        if stop == "length":
            raise Denied(502, TRUNCATED)
        message = payload.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        return content if isinstance(content, str) else None

    def _post(self, body: dict, timeout: float) -> httpx.Response:
        try:
            response = self._client.post("/api/chat", json=body, timeout=timeout)
        # Profile `ai` tắt thì tên ollama không phân giải được hay không kết nối được: đó là "chưa bật", không
        # phải "chậm", nên kiểm trước TimeoutException (ConnectTimeout là con của nó).
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            log.warning("Không kết nối được Ollama: %s", error)
            raise Denied(503, NOT_RUNNING) from error
        except httpx.TimeoutException as error:
            raise Denied(504, TOO_SLOW) from error
        except httpx.HTTPError as error:
            log.error("Không gọi được Ollama: %s", error)
            raise Denied(503, NOT_RUNNING) from error
        if response.status_code == 404:
            # Ollama trả 404 khi mô hình chưa được tải.
            raise Denied(503, NOT_RUNNING)
        if not response.is_success:
            log.error("Ollama trả %s: %s", response.status_code, response.text[:2000])
            raise Denied(502, "Mô hình trả lỗi; báo người vận hành xem log của assistant.")
        return response
