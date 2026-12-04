# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đọc tri thức của bản nháp gói (ADR 0115): tài liệu nền tảng docs/packages.md, hợp đồng của mô hình dữ liệu
# contracts/model.schema.json và một model.yaml mẫu đã cài được (docs/examples/meeting-rooms/). Tài liệu và
# mẫu vào prompt (draft_prompt.py), schema để kiểm bản nháp (draft_model.py). Hai thư mục gắn chỉ đọc vào
# container (ASSISTANT_CONTRACTS_DIR, ASSISTANT_PACKAGE_GUIDE, compose.yaml), nên dịch vụ đọc đúng hợp đồng và
# tài liệu của bản đang chạy, không bản chép riêng.

import json
import logging
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from jsonschema import Draft202012Validator

from .config import settings
from .errors import Denied

log = logging.getLogger("assistant.draft")

UNREADABLE = (
    "Không đọc được contracts/model.schema.json, docs/packages.md hay "
    "docs/examples/meeting-rooms/model.yaml để soạn bản nháp; người vận hành kiểm volume contracts và docs "
    "của dịch vụ assistant trong compose.yaml."
)
# Mẫu nằm cạnh tài liệu nền tảng trong docs/ đã gắn sẵn, nên không cần biến môi trường hay volume riêng.
EXAMPLE = "examples/meeting-rooms/model.yaml"


@dataclass(frozen=True)
class Contracts:
    guide: str
    # Schema nguyên văn cho prompt: mô tả của từng khóa trong schema là lời dặn cách dùng khóa đó.
    schema: str
    example: str
    validator: Draft202012Validator


def load() -> Contracts:
    """Tri thức đọc một lần rồi giữ; lỗi đọc là 503 cho người gọi, không dừng dịch vụ lúc khởi động."""
    try:
        return _load(settings.contracts_dir, settings.package_guide)
    except (OSError, ValueError, KeyError, TypeError) as error:
        log.error("Không đọc được tri thức của bản nháp ở %s: %s", settings.contracts_dir, error)
        raise Denied(503, UNREADABLE) from error


@cache
def _load(directory: str, guide: str) -> Contracts:
    text = (Path(directory) / "model.schema.json").read_text(encoding="utf-8")
    return Contracts(
        guide=Path(guide).read_text(encoding="utf-8"),
        schema=text,
        example=(Path(guide).parent / EXAMPLE).read_text(encoding="utf-8"),
        validator=Draft202012Validator(json.loads(text)),
    )
