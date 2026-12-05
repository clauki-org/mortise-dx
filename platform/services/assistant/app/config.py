# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Cấu hình đọc từ biến môi trường do compose.yaml truyền vào; thiếu biến thì dừng ngay lúc khởi động thay vì
# lỗi giữa chừng. Với Ollama, tên mô hình lấy từ core/ollama/models.txt (gắn vào container), tệp mà
# `make ai-up` dùng để tải và kiểm digest, để dịch vụ không gọi một mô hình khác với mô hình đã ghim. Với API
# tương thích OpenAI, tên mô hình là ASSISTANT_LLM_MODEL. Các biến ASSISTANT_LLM_* không bắt buộc ở đây:
# khai thiếu thì providers.py báo 503 kèm cách sửa, vì dừng dịch vụ lúc khởi động sẽ kéo theo cả cổng APISIX
# đang chờ nó.

import os
from dataclasses import dataclass, field
from urllib.parse import urlsplit


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Thiếu biến môi trường {name}; xem compose.yaml.")
    return value


def _number(name: str) -> float:
    value = _required(name)
    try:
        return float(value)
    except ValueError as error:
        raise RuntimeError(f"Biến môi trường {name} phải là số, nhận: {value}.") from error


def _pinned_model(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as file:
            lines = [line.split() for line in file if line.strip() and not line.startswith("#")]
    except OSError as error:
        raise RuntimeError(
            f"Không đọc được {path}; xem volume của dịch vụ assistant trong compose.yaml."
        ) from error
    if not lines:
        raise RuntimeError(f"{path} không có mô hình nào.")
    return lines[0][0]


def _pinned_digest(path: str, name: str) -> str | None:
    # Mô hình embedding (ADR 0080) chọn theo tên, không theo vị trí: dòng đầu của tệp ghim vẫn là mô hình
    # sinh. Không có trong tệp thì None, và tìm theo nghĩa tắt (semantic.py ghi log) chứ không dừng dịch vụ.
    try:
        with open(path, encoding="utf-8") as file:
            lines = [line.split() for line in file if line.strip() and not line.startswith("#")]
    except OSError:
        return None
    return next((parts[1] for parts in lines if len(parts) > 1 and parts[0] == name), None)


def _optional_number(name: str, default: float) -> float:
    # Biến của tìm theo nghĩa không bắt buộc: thiếu thì dùng mặc định, để bản cài cũ và kiểm thử vẫn chạy.
    return _number(name) if os.environ.get(name) else default


def _fraction(name: str, default: float) -> float:
    # Trọng số trộn điểm phải trong [0, 1]: ngoài khoảng đó điểm trộn lệch thang, xếp hạng sai lặng lẽ.
    value = _optional_number(name, default)
    if not 0 <= value <= 1:
        raise RuntimeError(f"Biến môi trường {name} phải trong khoảng 0 đến 1; nhận: {value}.")
    return value


def _choice(name: str, allowed: tuple[str, ...]) -> str:
    # Rỗng là mặc định (giá trị đầu): compose.yaml truyền chuỗi rỗng cho biến không có trong .env.
    value = (os.environ.get(name) or allowed[0]).lower()
    if value not in allowed:
        raise RuntimeError(f"Biến môi trường {name} chỉ nhận {', '.join(allowed)}; nhận: {value}.")
    return value


def _log_level(name: str) -> str:
    # Không bắt buộc: mặc định INFO (một dòng mỗi lời gọi mô hình, không kèm nội dung). DEBUG thêm lý do mô
    # hình tự ghi khi viết câu truy vấn, chỉ để người vận hành gỡ lỗi.
    value = (os.environ.get(name) or "INFO").upper()
    if value not in ("DEBUG", "INFO", "WARNING", "ERROR"):
        raise RuntimeError(f"Biến môi trường {name} chỉ nhận DEBUG, INFO, WARNING, ERROR; nhận: {value}.")
    return value


# compose.yaml truyền chuỗi rỗng cho biến không có trong .env, nên rỗng cũng là chưa khai.
_PROVIDER = os.environ.get("ASSISTANT_LLM_PROVIDER") or "ollama"
_BASE_URL = os.environ.get("ASSISTANT_LLM_BASE_URL", "")
_EMBED_MODEL = os.environ.get("ASSISTANT_EMBED_MODEL") or "bge-m3:567m"


def _host(url: str) -> str | None:
    # Địa chỉ sai dạng không dừng dịch vụ: tên máy là None và providers.py báo 503 chỉ biến cần sửa.
    try:
        return urlsplit(url).hostname
    except ValueError:
        return None


@dataclass(frozen=True)
class Settings:
    jwks_url: str
    issuer: str
    graphql_url: str
    ollama_url: str
    # Tên ghi trong .env, providers.py kiểm giá trị: chỉ nhận `ollama` và `openai-compatible`.
    llm_provider: str
    llm_base_url: str
    # Chỉ tên máy của API, không cả địa chỉ: tên này hiện cho người hỏi và vào nhật ký câu hỏi.
    llm_host: str | None
    # Mô hình được gọi: bản ghim của Ollama, hay ASSISTANT_LLM_MODEL khi gọi qua API.
    model: str
    # repr=False: in cấu hình ra log khi gỡ lỗi không được làm lộ khóa.
    llm_api_key: str = field(repr=False)
    max_question_chars: int
    min_score: float
    top_passages: int
    num_predict: int
    # Trần token sinh cho bản nháp cấu hình gói (ADR 0071): bản nháp gồm nhiều tệp, dài hơn hẳn câu trả lời.
    draft_num_predict: int
    # Cửa sổ ngữ cảnh của Ollama cho bản nháp: prompt gồm tài liệu, bản mô tả và ví dụ của mọi thành phần.
    draft_num_ctx: int
    # Độ dài tối đa của tin người dùng vừa gửi trong khung chat soạn bản nháp, ký tự; tin trước không tính.
    draft_max_message_chars: int
    # Tổng độ dài các tin trước được gửi kèm làm ngữ cảnh, ký tự; tin cũ nhất bị bỏ trước khi vượt.
    draft_max_earlier_chars: int
    timeout_seconds: float
    db_host: str
    db_name: str
    db_user: str
    db_password: str
    log_level: str
    # Tìm đoạn (ADR 0080): `keyword` (mặc định) như ADR 0021; `hybrid` lấy ứng viên theo nghĩa trong CSDL
    # rồi trộn điểm từ khóa với độ tương đồng, thiếu mô hình thì quay về `keyword`.
    retrieval: str
    # Nhà cung cấp embedding: chỉ `ollama`; embedding.py báo khi khai tên khác.
    embed_provider: str
    embed_model: str
    # Digest trọng số ghim trong models.txt; lưu kèm véc-tơ để không so véc-tơ của hai bản trọng số.
    embed_digest: str | None
    # Phần của độ tương đồng trong điểm trộn, 0 tới 1: 1 là chỉ theo nghĩa, 0 là chỉ từ khóa trên ứng viên.
    hybrid_weight: float
    # Ngưỡng của điểm trộn; tách khỏi ASSISTANT_MIN_SCORE vì cosine không cùng thang với điểm từ khóa.
    hybrid_min_score: float
    # Số ứng viên hàm tìm trả về (k).
    vector_candidates: int
    # Thời gian chờ tính véc-tơ câu hỏi, giây: ngắn, vì cộng với thời gian sinh vẫn phải dưới thời gian chờ
    # của cổng; quá giờ thì tìm theo từ khóa. Đoạn văn bản (embed_cli.py) chờ theo
    # ASSISTANT_TIMEOUT_SECONDS.
    embed_query_timeout: float
    # Hỏi dữ liệu gõ tự do: `graphql` (mặc định) như ADR 0034, mô hình viết câu GraphQL; `intents` theo ADR
    # 0084, mô hình chỉ dịch câu hỏi thành ý định, mã quyết định và dựng câu truy vấn (intent_flow.py).
    data_mode: str
    # Luật T1 của ADR 0084: dịch câu hỏi hai lần, lệch nhau thì hỏi lại. Tắt mặc định (`off`).
    intent_twice: bool
    # Lời giải thích của mô hình sau câu trả lời theo ý định (ADR 0100); chỉ chạy ở chế độ `intents`. Bật mặc
    # định (`on`); `off` chỉ trả câu theo mẫu và không gọi mô hình lần thứ hai.
    explain: bool
    # Trí nhớ hội thoại (ADR 0101): số ngày giữ câu hỏi của một cuộc hội thoại, 0 là tắt; số câu trước gần
    # nhất đưa vào lượt viết lại câu hỏi tiếp; thời gian chờ của lượt viết lại, giây, ngắn vì cộng với lượt
    # trả lời vẫn phải dưới thời gian chờ đọc của cổng.
    memory_days: int
    memory_turns: int
    followup_timeout: float
    # Thư mục contracts/ gắn chỉ đọc (compose.yaml): bản mô tả, ví dụ và schema để soạn và kiểm bản nháp.
    contracts_dir: str
    # docs/packages.md gắn chỉ đọc: tài liệu nền tảng về cách các tệp của một gói nối với nhau, vào prompt.
    package_guide: str
    # Văn bản đơn vị tải lên (ADR 0118): địa chỉ API tệp mà bản gốc được lưu qua đó, bằng token người tải; cỡ
    # tối đa của một tệp Word, byte, không lớn hơn FILES_MAX_BYTES của files-api.
    files_url: str
    document_max_bytes: int


settings = Settings(
    jwks_url=_required("KEYCLOAK_JWKS_URL"),
    issuer=_required("KEYCLOAK_ISSUER"),
    graphql_url=_required("ASSISTANT_GRAPHQL_URL"),
    ollama_url=_required("OLLAMA_URL"),
    llm_provider=_PROVIDER,
    llm_base_url=_BASE_URL,
    llm_host=_host(_BASE_URL) if _PROVIDER != "ollama" else None,
    model=(
        _pinned_model(_required("ASSISTANT_MODELS_FILE"))
        if _PROVIDER == "ollama"
        else os.environ.get("ASSISTANT_LLM_MODEL", "")
    ),
    llm_api_key=os.environ.get("ASSISTANT_LLM_API_KEY", ""),
    max_question_chars=int(_number("ASSISTANT_MAX_QUESTION_CHARS")),
    min_score=_number("ASSISTANT_MIN_SCORE"),
    top_passages=int(_number("ASSISTANT_TOP_PASSAGES")),
    num_predict=int(_number("ASSISTANT_NUM_PREDICT")),
    draft_num_predict=int(_number("ASSISTANT_DRAFT_NUM_PREDICT")),
    draft_num_ctx=int(_number("ASSISTANT_DRAFT_NUM_CTX")),
    draft_max_message_chars=int(_number("ASSISTANT_DRAFT_MAX_MESSAGE_CHARS")),
    draft_max_earlier_chars=int(_number("ASSISTANT_DRAFT_MAX_EARLIER_CHARS")),
    timeout_seconds=_number("ASSISTANT_TIMEOUT_SECONDS"),
    db_host=_required("ASSISTANT_DB_HOST"),
    db_name=_required("ASSISTANT_DB_NAME"),
    db_user=_required("ASSISTANT_DB_USER"),
    db_password=_required("ASSISTANT_DB_PASSWORD"),
    log_level=_log_level("ASSISTANT_LOG_LEVEL"),
    retrieval=_choice("ASSISTANT_RETRIEVAL", ("keyword", "hybrid")),
    embed_provider=os.environ.get("ASSISTANT_EMBED_PROVIDER") or "ollama",
    embed_model=_EMBED_MODEL,
    embed_digest=_pinned_digest(os.environ.get("ASSISTANT_MODELS_FILE", ""), _EMBED_MODEL),
    hybrid_weight=_fraction("ASSISTANT_HYBRID_WEIGHT", 0.5),
    hybrid_min_score=_optional_number("ASSISTANT_HYBRID_MIN_SCORE", 0.5),
    vector_candidates=int(_optional_number("ASSISTANT_VECTOR_CANDIDATES", 20)),
    embed_query_timeout=_optional_number("ASSISTANT_EMBED_TIMEOUT_SECONDS", 10),
    data_mode=_choice("ASSISTANT_DATA_MODE", ("graphql", "intents")),
    intent_twice=_choice("ASSISTANT_INTENT_TWICE", ("off", "on")) == "on",
    explain=_choice("ASSISTANT_EXPLAIN", ("on", "off")) == "on",
    memory_days=int(_optional_number("ASSISTANT_MEMORY_DAYS", 7)),
    memory_turns=int(_optional_number("ASSISTANT_MEMORY_TURNS", 4)),
    followup_timeout=_optional_number("ASSISTANT_FOLLOWUP_TIMEOUT_SECONDS", 20),
    contracts_dir=_required("ASSISTANT_CONTRACTS_DIR"),
    package_guide=_required("ASSISTANT_PACKAGE_GUIDE"),
    files_url=os.environ.get("ASSISTANT_FILES_URL") or "http://apisix:9080/v1/files",
    document_max_bytes=int(_optional_number("ASSISTANT_DOCUMENT_MAX_BYTES", 10 * 1024 * 1024)),
)
