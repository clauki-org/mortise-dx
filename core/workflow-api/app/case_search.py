# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Tìm hồ sơ theo chữ cho người lập (ADR 0093, ADR 0032): tham số `q` của GET /v1/workflow/cases. Flowable
# không so được chữ bỏ dấu, nên case_routes.py đọc hồ sơ của chính người gọi theo trang như danh sách rồi lọc
# ở đây. Chỉ so với tên hồ sơ (`title`) và dòng thông tin (`details`) mà khai báo bước
# (platform.workflow_steps) cho hiện trên trang theo dõi, và chỉ trong biến người lập được xem
# (policy.visible_variables): so với biến khác thì kết quả tìm cho người lập đoán được giá trị mà màn hình hồ
# sơ giấu. Chuẩn hóa chữ giống platform.search_normalize của CSDL.

import re
import unicodedata
from collections.abc import Iterable, Mapping

from .db import _read

# Cùng giới hạn với platform.search_query: câu dài hơn chỉ xét 8 từ đầu.
MAX_WORDS = 8
# Số hồ sơ mới nhất được xét mỗi lần tìm. Mỗi trang là một lời gọi Flowable kèm mọi biến của hồ sơ, nên không
# đọc hết lịch sử của người lập; quá giới hạn thì kết quả ghi `partial` để giao diện nói rõ.
SCAN_LIMIT = 1000
SCAN_PAGE = 200

STEPS = """
SELECT process, config FROM platform.workflow_steps
WHERE tenant_id = :tenant AND process = ANY(CAST(:processes AS text[]))
ORDER BY process, step
"""

# Ký tự ngoài chữ và số thành khoảng trắng, như '[^[:alnum:]]+' của CSDL; \W giữ dấu gạch dưới nên bỏ riêng.
_SEPARATORS = re.compile(r"[\W_]+")


def normalize(value: str) -> str:
    """Chữ về dạng so khớp: NFC, đ thành d, bỏ dấu, chữ thường, ký tự ngoài chữ số thành khoảng trắng."""
    text = unicodedata.normalize("NFC", value).translate(str.maketrans("đĐ", "dD"))
    bare = "".join(ch for ch in unicodedata.normalize("NFD", text) if not unicodedata.combining(ch))
    return _SEPARATORS.sub(" ", bare.lower())


def query_words(query: str) -> list[str]:
    return normalize(query).split()[:MAX_WORDS]


def matches(words: list[str], values: Iterable[str]) -> bool:
    """Mỗi từ của câu tìm là phần đầu của ít nhất một từ trong các giá trị, như câu tiền tố của CSDL."""
    found = normalize(" ".join(values)).split()
    return bool(words) and all(any(item.startswith(word) for item in found) for word in words)


def shown_names(configs: Iterable[Mapping]) -> frozenset[str]:
    """Biến trang theo dõi hiện: `title` và `details[].variable` của mọi bước; khai báo sai dạng bị bỏ."""
    names: set[str] = set()
    for config in configs:
        if isinstance(config.get("title"), str):
            names.add(config["title"])
        details = config.get("details")
        for detail in details if isinstance(details, list) else []:
            if isinstance(detail, Mapping) and isinstance(detail.get("variable"), str):
                names.add(detail["variable"])
    return frozenset(names)


def text_of(value: object) -> str | None:
    """Giá trị so được: chữ và số; đúng sai, danh sách hay đối tượng không mang chữ người lập gõ."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, str | int | float):
        return str(value)
    return None


def searchable(variables: Mapping[str, object], names: frozenset[str]) -> list[str]:
    """Chữ của các biến được hiện; `variables` đã qua visible_variables."""
    return [
        text for name in sorted(names & variables.keys()) if (text := text_of(variables[name])) is not None
    ]


def shown_by_process(tenant: str, processes: list[str]) -> dict[str, frozenset[str]]:
    """Quy trình -> biến được hiện, đọc khai báo bước của tenant người gọi."""
    rows = _read(lambda c: c.run(STEPS, tenant=tenant, processes=processes), "khai báo bước để tìm hồ sơ")
    grouped: dict[str, list[Mapping]] = {}
    for process, config in rows:
        if isinstance(config, Mapping):
            grouped.setdefault(process, []).append(config)
    return {process: shown_names(configs) for process, configs in grouped.items()}
