# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Gọi Gemini có công cụ Google Search (grounding) cho make knowledge-find và knowledge-check (ADR 0082). Mô
# hình chỉ gợi ý nơi có văn bản: địa chỉ lấy từ groundingChunks, đi theo chuyển hướng tới địa chỉ cuối, rồi
# chỉ giữ địa chỉ thuộc nguồn chính thức (knowledge_sources.py). Chữ của văn bản luôn do knowledge-fetch tải,
# không bao giờ từ mô hình. candidates() nhận hàm resolve từ ngoài vào, để scripts/test_knowledge.py kiểm bằng
# phản hồi giả, không cần mạng.

import json
import os
import re
import shlex
import urllib.error
import urllib.request
from collections.abc import Callable
from urllib.parse import urlsplit

from knowledge_sources import OFFICIAL_DOMAINS, USER_AGENT, refusal, suggest_id

GROUNDING_HOST = "vertexaisearch.cloud.google.com"
API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
# Bản mà API gợi ý khi gemini-2.5-flash trả 404. Chưa kiểm groundingChunks thật từ mô hình này: thử ngày
# 2026-11-29 thì mọi lời gọi có Google Search trả 429 (hết hạn mức), nên make knowledge-find có thể chưa
# trả địa chỉ nào.
DEFAULT_MODEL = "gemini-3.8-flash"
TIMEOUT_SECONDS = 120
RESOLVE_TIMEOUT_SECONDS = 20
ANSWER_FORMAT = (
    "Trả lời chỉ bằng một mảng JSON, mỗi phần tử một văn bản: "
    '{"number": "số hiệu", "title": "tên", "issued": "YYYY-MM-DD hay rỗng", '
    '"status": "hiệu lực nếu biết, hay rỗng"}. Không thấy văn bản nào thì trả [].'
)


def setting(name: str) -> str:
    """Biến từ môi trường, rồi từ .env; không in giá trị."""
    if os.environ.get(name):
        return os.environ[name]
    try:
        with open(".env", encoding="utf-8") as file:
            for line in file:
                if line.startswith(f"{name}="):
                    return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


def ask(prompt: str) -> dict:
    """Phản hồi JSON của generateContent. Chỉ `prompt` (câu do lệnh dựng) rời máy chủ."""
    key = setting("GEMINI_API_KEY")
    if not key:
        raise SystemExit("Thiếu GEMINI_API_KEY trong .env. Lấy khóa ở Google AI Studio rồi ghi vào .env.")
    model = setting("KNOWLEDGE_FIND_MODEL") or DEFAULT_MODEL
    body = {"contents": [{"parts": [{"text": prompt}]}], "tools": [{"google_search": {}}]}
    # Khóa đi trong header, không ở địa chỉ: thông báo lỗi của urllib in lại địa chỉ.
    request = urllib.request.Request(  # noqa: S310
        API.format(model=model),
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")[:300]
        hint = {
            404: "Mô hình không còn cho khóa này: đặt KNOWLEDGE_FIND_MODEL trong .env.",
            429: "Hết hạn mức: chờ rồi chạy lại, hay kiểm hạn mức Google Search của khóa trên AI Studio.",
        }.get(error.code, "")
        raise SystemExit(f"Gemini trả lỗi {error.code} với mô hình {model}. {hint}\n{detail}") from error
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as error:
        raise SystemExit(f"Không gọi được Gemini: {error}. Kiểm mạng và GEMINI_API_KEY.") from error


def domains_hint() -> str:
    # Không nêu tên miền thì kết quả tìm hầu hết là trang chép lại, bị lọc hết ở bước sau.
    return "Chỉ dùng nguồn trên các trang chính thức: " + ", ".join(OFFICIAL_DOMAINS) + "."


def answer_text(response: dict) -> str:
    parts = (response.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
    return "".join(part.get("text", "") for part in parts)


def documents(response: dict) -> list[dict] | None:
    """Văn bản mô hình nêu (chưa kiểm); None khi không đọc được câu trả lời, để không lẫn với "không có
    văn bản nào". Mô hình hay bọc JSON trong ```json, nên lấy mảng đầu tiên trong câu trả lời."""
    found = re.search(r"\[.*\]", answer_text(response), re.S)
    try:
        items = json.loads(found.group(0)) if found else None
    except ValueError:
        return None
    if not isinstance(items, list):
        return None
    named = [item for item in items if isinstance(item, dict) and item.get("number")]
    return [item | {"number": str(item["number"])} for item in named]


class _Stop(Exception):
    def __init__(self, url: str) -> None:
        self.url = url


def _may_request(url: str) -> bool:
    # Chỉ gửi yêu cầu tới máy chuyển hướng của grounding hay máy thuộc danh sách; địa chỉ khác bị bỏ, nên
    # không cần cho trang không chính thức biết lệnh đã tìm gì.
    return urlsplit(url).hostname == GROUNDING_HOST or refusal(url) is None


class _StopOutside(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _may_request(newurl):
            raise _Stop(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def resolve(url: str) -> str | None:
    """Địa chỉ cuối sau chuyển hướng; None khi không đi được."""
    if not _may_request(url):
        return url
    opener = urllib.request.build_opener(_StopOutside)
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT})  # noqa: S310
    try:
        with opener.open(request, timeout=RESOLVE_TIMEOUT_SECONDS) as response:
            return response.geturl()
    except _Stop as stop:
        return stop.url
    except urllib.error.HTTPError as error:
        # Cổng chính thức hay từ chối HEAD (403, 405) nhưng địa chỉ cuối vẫn biết.
        return error.geturl()
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None


def candidates(response: dict, resolver: Callable[[str], str | None]) -> list[dict]:
    """Địa chỉ chính thức, không trùng, từ groundingChunks; mỗi mục có `url` và `title` của nguồn."""
    chunks = (response.get("candidates") or [{}])[0].get("groundingMetadata", {}).get("groundingChunks", [])
    found, seen = [], set()
    for chunk in chunks:
        web = chunk.get("web") or {}
        final = resolver(web["uri"]) if web.get("uri") else None
        if not final or refusal(final) or final in seen:
            continue
        seen.add(final)
        found.append({"url": final, "title": web.get("title", "")})
    return found


def id_for(url: str, named: list[dict]) -> str:
    """Mã gợi ý cho lệnh tải: văn bản mô hình nêu mà số của nó có trong địa chỉ, hay văn bản duy nhất."""
    for item in named:
        number = re.match(r"\d+", item["number"])
        if number and re.search(rf"(?<!\d){number.group(0)}(?!\d)", url):
            return suggest_id(item["number"]) or "<mã>"
    if len(named) == 1:
        return suggest_id(named[0]["number"]) or "<mã>"
    return "<mã>"


def fetch_command(app: str, url: str, document_id: str) -> str:
    # Địa chỉ của cổng có ? và &, phải đặt trong nháy để chép vào shell chạy được.
    return f"make knowledge-fetch APP={app} URL={shlex.quote(url)} ID={document_id}"
