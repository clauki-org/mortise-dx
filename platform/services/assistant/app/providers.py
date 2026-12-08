# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Chọn nhà cung cấp mô hình theo ASSISTANT_LLM_PROVIDER (ADR 0021): `ollama` (mặc định, tại chỗ, ở
# ollama_provider.py) hay `openai-compatible` (POST {ASSISTANT_LLM_BASE_URL}/chat/completions với
# `response_format` là JSON Schema). Cả hai trả cùng chữ JSON cho pipeline.py và data_question.py, nên các
# bước kiểm, từ chối và nhật ký không biết mô hình chạy ở đâu. Khai thiếu hay sai thì không đổi sang nhà cung
# cấp khác: mọi câu hỏi cần mô hình nhận 503 chỉ biến cần sửa, để người vận hành không tưởng câu hỏi vẫn ở lại
# máy chủ khi đã chọn API, hay ngược lại.

import logging
import time

import httpx

from .config import settings
from .errors import Denied
from .model import (
    ANSWER_SCHEMA,
    TOO_SLOW,
    TRUNCATED,
    Model,
    answer_messages,
    log_call,
    parse_reply,
)
from .ollama_provider import Ollama
from .retrieval import Sentence
from .schemas import ModelInfo

log = logging.getLogger("assistant.model")

API = "openai-compatible"
API_VARIABLES = ("ASSISTANT_LLM_BASE_URL", "ASSISTANT_LLM_MODEL", "ASSISTANT_LLM_API_KEY")
# API quá tải (503) thường chỉ kéo dài từng đợt ngắn, lượt gọi ngay sau đó hay qua; hỏi lại sau các khoảng chờ
# này trước khi báo người hỏi. Chỉ hỏi lại khi phần hạn còn lại đủ cho một lượt gọi, nên tổng thời gian không
# vượt hạn người gọi truyền vào. 429 không hỏi lại: hết hạn mức thì hỏi lại chỉ tốn thêm hạn mức.
OVERLOAD_RETRY_DELAYS = (2.0, 4.0)
OVERLOAD_RETRY_MIN_SECONDS = 10.0
_sleep = time.sleep


class OpenAICompatible:
    def __init__(self, base_url: str, model: str, api_key: str, client: httpx.Client | None = None):
        # httpx nối đường dẫn tương đối vào sau đường dẫn của base_url, có hay không có "/" ở cuối.
        self._client = client or httpx.Client(base_url=base_url)
        self._model, self._key = model, api_key
        host = httpx.URL(base_url).host
        self.info = ModelInfo(name=model, provider=API, location="api", host=host)
        self._unreachable = (
            f"Không kết nối được API mô hình {host}; người vận hành kiểm ASSISTANT_LLM_BASE_URL và đường ra "
            "mạng ngoài của máy chủ."
        )

    def generate(self, question: str, sentences: list[Sentence], timeout: float | None = None) -> dict:
        content = self.chat(
            answer_messages(question, sentences), ANSWER_SCHEMA, "answer", timeout or settings.timeout_seconds
        )
        return parse_reply(content, "API mô hình")

    def chat(
        self,
        messages: list[dict],
        schema: dict,
        name: str,
        timeout: float,
        max_tokens: int | None = None,
        context_tokens: int | None = None,
    ) -> str | None:
        """Nội dung mô hình sinh theo `schema` (tên `name` trong `response_format`), hay None khi không có."""
        body = {
            "model": self._model,
            "messages": messages,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": name, "strict": True, "schema": strict_schema(schema)},
            },
            "temperature": 0,
            # `max_tokens` thay vì `max_completion_tokens`: tên cũ được nhiều máy chủ tương thích nhận
            # hơn. Máy chủ nào từ chối thì trả 400, log bên dưới ghi lý do của nó.
            "max_tokens": max_tokens or settings.num_predict,
        }
        started = time.monotonic()
        response = self._post(body, timeout)
        try:
            payload = response.json()
            choice = payload["choices"][0]
        except (ValueError, KeyError, IndexError, TypeError):
            log.error("API mô hình trả nội dung không đúng dạng: %s", self._scrub(response.text)[:2000])
            return None
        usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
        stop = choice.get("finish_reason") if isinstance(choice, dict) else None
        log_call(API, usage.get("prompt_tokens"), usage.get("completion_tokens"), stop, started)
        if stop == "length":
            raise Denied(502, TRUNCATED)
        message = choice.get("message") if isinstance(choice, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        # Máy chủ bỏ qua `response_format` hay từ chối sinh (content null) đều về cùng lỗi 502 như Ollama trả
        # sai dạng, ở bước kiểm dạng của người gọi.
        return content if isinstance(content, str) else None

    def _post(self, body: dict, timeout: float) -> httpx.Response:
        # Khóa chỉ nằm ở header của từng yêu cầu, không ở client: log hay lỗi in client ra cũng không lộ khóa.
        headers = {"Authorization": f"Bearer {self._key}"}
        deadline = time.monotonic() + timeout
        remaining = timeout
        for delay in (*OVERLOAD_RETRY_DELAYS, None):
            response = self._send(body, headers, remaining)
            if response.status_code != 503 or delay is None:
                break
            if deadline - time.monotonic() - delay < OVERLOAD_RETRY_MIN_SECONDS:
                break
            log.warning("API mô hình quá tải (503); hỏi lại sau %.0f giây", delay)
            _sleep(delay)
            remaining = deadline - time.monotonic()
        if not response.is_success:
            raise self._refused(response)
        return response

    def _send(self, body: dict, headers: dict, timeout: float) -> httpx.Response:
        try:
            return self._client.post("chat/completions", json=body, headers=headers, timeout=timeout)
        except (httpx.ConnectError, httpx.ConnectTimeout) as error:
            log.warning("Không kết nối được API mô hình: %s", self._scrub(str(error)))
            raise Denied(503, self._unreachable) from error
        except httpx.TimeoutException as error:
            raise Denied(504, TOO_SLOW) from error
        except httpx.HTTPError as error:
            log.error("Không gọi được API mô hình: %s", self._scrub(str(error)))
            raise Denied(503, self._unreachable) from error

    def _refused(self, response: httpx.Response) -> Denied:
        status = response.status_code
        # Thân lỗi của API có thể nhắc lại một phần khóa; xóa khóa trước khi ghi log.
        log.error("API mô hình trả %s: %s", status, self._scrub(response.text)[:2000])
        if status in (401, 403):
            return Denied(503, "API mô hình từ chối khóa; người vận hành kiểm ASSISTANT_LLM_API_KEY.")
        if status == 404:
            return Denied(
                503,
                f"API mô hình không có mô hình {self._model}; người vận hành kiểm ASSISTANT_LLM_MODEL và "
                "ASSISTANT_LLM_BASE_URL.",
            )
        if status == 429:
            return Denied(503, "API mô hình đang giới hạn tần suất hay đã hết hạn mức; thử lại sau ít phút.")
        # Nhà cung cấp quá tải trả 503 (đã gặp với Gemini ngày 2026-11-22); báo 502 thì người hỏi tưởng hệ
        # thống hỏng và đi báo người vận hành, trong khi chỉ cần hỏi lại.
        if status == 503:
            return Denied(503, "API mô hình đang quá tải; thử lại sau ít phút.")
        return Denied(502, "API mô hình trả lỗi; báo người vận hành xem log của assistant.")

    def _scrub(self, text: str) -> str:
        return text.replace(self._key, "***") if self._key else text


def strict_schema(schema: object) -> object:
    """Schema bỏ `minLength`, `maxLength`: chế độ strict của API tương thích OpenAI không liệt kê hai khóa này
    trong phần được hỗ trợ, và máy chủ nào kiểm chặt thì trả 400 cho cả lời gọi. Độ dài vẫn được kiểm bằng mã
    trên schema đầy đủ (luật V1 của ADR 0084); Ollama nhận schema đầy đủ."""
    if isinstance(schema, dict):
        return {k: strict_schema(v) for k, v in schema.items() if k not in ("minLength", "maxLength")}
    if isinstance(schema, list):
        return [strict_schema(item) for item in schema]
    return schema


class Unconfigured:
    """Nhà cung cấp khai sai: mọi câu hỏi cần mô hình nhận 503 chỉ cách sửa, không gọi mô hình nào."""

    info: ModelInfo | None = None

    def __init__(self, problem: str):
        self.problem = problem

    def generate(self, question: str, sentences: list[Sentence], timeout: float | None = None) -> dict:
        raise Denied(503, self.problem)

    def chat(
        self,
        messages: list[dict],
        schema: dict,
        name: str,
        timeout: float,
        max_tokens: int | None = None,
        context_tokens: int | None = None,
    ) -> str | None:
        raise Denied(503, self.problem)


def configured() -> Model:
    """Nhà cung cấp theo cấu hình; gọi một lần lúc khởi động để lỗi cấu hình hiện ngay trong log."""
    if settings.llm_provider == "ollama":
        return Ollama()
    if settings.llm_provider != API:
        return _unconfigured(
            f"ASSISTANT_LLM_PROVIDER là {settings.llm_provider!r}, chỉ nhận ollama hoặc {API}; người vận "
            "hành sửa trong .env rồi chạy make up."
        )
    values = (settings.llm_base_url, settings.model, settings.llm_api_key)
    missing = [name for name, value in zip(API_VARIABLES, values, strict=True) if not value]
    if missing:
        return _unconfigured(
            f"Trợ lý được cấu hình gọi mô hình qua API nhưng thiếu {', '.join(missing)}; người vận hành khai "
            "trong .env rồi chạy make up."
        )
    if not settings.llm_base_url.startswith(("http://", "https://")) or not settings.llm_host:
        return _unconfigured(
            "ASSISTANT_LLM_BASE_URL phải là địa chỉ http:// hay https:// có tên máy; người vận hành sửa "
            "trong .env rồi chạy make up."
        )
    try:
        chosen = OpenAICompatible(settings.llm_base_url, settings.model, settings.llm_api_key)
    # httpx kiểm địa chỉ chặt hơn urlsplit (ví dụ cổng không phải số); để lọt thì dịch vụ dừng lúc import.
    except httpx.InvalidURL as error:
        return _unconfigured(
            f"ASSISTANT_LLM_BASE_URL không hợp lệ ({error}); người vận hành sửa trong .env rồi chạy make up."
        )
    # WARNING để luôn hiện trong log khi khởi động: người vận hành thấy dữ liệu đang đi ra ngoài và đi đâu.
    log.warning(
        "Trợ lý gửi tới API %s, mô hình %s: câu hỏi và các câu đã tìm (hỏi văn bản, ADR 0021); câu "
        "hỏi, tên và mô tả bảng, cột, quan hệ, câu mẫu của mục menu, lý do guard từ chối (hỏi dữ liệu, "
        "ADR 0034). Không gửi dòng dữ liệu.",
        settings.llm_host,
        settings.model,
    )
    return chosen


def _unconfigured(problem: str) -> Unconfigured:
    log.error("Cấu hình mô hình sai: %s", problem)
    return Unconfigured(problem)
