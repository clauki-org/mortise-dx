# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Hình dạng yêu cầu và phản hồi của màn hình hỏi chung (ADR 0099), dùng để sinh
# contracts/assistant.openapi.json cùng schemas.py. Phản hồi bọc nguyên `Answer` và `DataAnswer` của hai đường
# cũ, nên trường mới của chúng (lời giải thích, hội thoại) đi theo mà không phải sửa ở đây. Đổi model thì chạy
# `make contracts`.

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .schemas import Answer, DataAnswer, IntentPin

_SLUG = r"^[a-z0-9]+(-[a-z0-9]+)*$"

Chosen = Literal["documents", "data", "both"]


class RoutedQuestion(BaseModel):
    """Câu hỏi gõ ở màn hình hỏi chung. Văn bản được hỏi và bảng được phép đều đọc từ mục `item`, không từ
    thân yêu cầu."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(description="Câu hỏi người dùng gõ; độ dài tối đa: ASSISTANT_MAX_QUESTION_CHARS")
    app: str = Field(pattern=_SLUG, max_length=64, description="Gói của mục menu, hay `core` cho mục mẫu")
    item: str = Field(
        pattern=_SLUG, max_length=64, description="Mục menu `component: assistant` có `documents` và `data`"
    )
    route: Chosen | None = Field(
        default=None,
        description="Đường người hỏi đã bấm (nút đổi đường); không gửi thì dịch vụ tự chọn. Mục không có "
        "đường đó là 400",
    )
    pin: IntentPin | None = Field(
        default=None,
        description="Lựa chọn đã bấm ở lời hỏi lại K1 (ADR 0084); có `pin` thì đường là `data`. Gửi kèm câu "
        "đầy đủ (`understood_as`) của lượt trước: câu hỏi kèm `pin` không được viết lại hay nhớ thêm lần nữa",
    )
    conversation_id: UUID | None = Field(
        default=None,
        description="Cuộc hội thoại do giao diện sinh (ADR 0101): câu hỏi tiếp được viết lại thành câu đầy "
        "đủ từ các câu trước của chính người hỏi trước khi chọn đường; không gửi thì không nhớ gì",
    )


class RoutedAnswer(BaseModel):
    route: Literal["documents", "data", "both", "unclear"] = Field(
        description="Đường đã đi: văn bản, dữ liệu, cả hai, hay chưa rõ (phần dữ liệu là lời hỏi lại K1)"
    )
    routed_by: Literal["intent", "fallback", "user", "item"] = Field(
        description="Cái đã chọn đường: `kind` của ý định (ASSISTANT_DATA_MODE=intents), cách chọn mặc định "
        "khi không dịch ý định (văn bản trước), nút người hỏi bấm, hay mục chỉ có một đường"
    )
    documents: Answer | None = Field(
        description="Phần hỏi văn bản; null khi đường không gồm văn bản và văn bản không được hỏi thêm"
    )
    data: DataAnswer | None = Field(
        description="Phần hỏi dữ liệu; null khi đường không gồm dữ liệu và dữ liệu không được hỏi thêm"
    )
    fallback_from: Literal["documents", "data", "unclear"] | None = Field(
        default=None,
        description="Đường mô hình chọn trước mà không có căn cứ (không có đoạn đủ gần, mô hình nói "
        "không đủ, hay ý định không khớp thực thể: luật V1, V2, V3); `route` khi đó là đường được hỏi thêm, "
        "và phản hồi có cả hai phần. Null khi không hỏi thêm. Lời từ chối vì quyền hay phạm vi không bao giờ "
        "hỏi thêm",
    )
    understood_as: str | None = Field(
        description="Câu đầy đủ dịch vụ đã hỏi thay cho câu hỏi tiếp (ADR 0101), cho cả hai phần; null khi "
        "hỏi nguyên văn"
    )
