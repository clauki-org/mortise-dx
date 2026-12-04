# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Hình dạng yêu cầu và phản hồi của đường soạn bản nháp gói (ADR 0071, ADR 0115) và lịch sử trò chuyện của
# nó, tách khỏi schemas.py vì là một đường riêng; main.py dùng chúng để sinh contracts/assistant.openapi.json
# cùng các model khác. Đổi model thì chạy `make contracts`.

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .schemas import ModelInfo


class DraftRequest(BaseModel):
    """Nhu cầu cần soạn bản nháp gói (ADR 0115)."""

    model_config = ConfigDict(extra="forbid")

    need: str = Field(
        description="Tin người dựng hệ thống vừa gõ: gói cần quản lý gì, ai xem, ai sửa, hay một câu hỏi, "
        "lời nhờ gợi ý; độ dài tối đa: ASSISTANT_DRAFT_MAX_MESSAGE_CHARS"
    )
    earlier: list[str] = Field(
        default_factory=list,
        description="Các tin người đó đã gửi trước trong cùng cuộc trò chuyện, cũ trước, làm ngữ cảnh; tin "
        "cũ nhất bị bỏ khi tổng vượt ASSISTANT_DRAFT_MAX_EARLIER_CHARS. Ngữ cảnh chỉ lấy từ trường này, "
        "kể cả khi cuộc trò chuyện có trong lịch sử",
    )
    conversation_id: UUID | None = Field(
        default=None,
        description="Mã cuộc trò chuyện do giao diện sinh: có thì tin và bản nháp được giữ trong lịch sử của "
        "người gửi (ASSISTANT_MEMORY_DAYS) để mở lại; không gửi thì không giữ",
    )


class DraftFile(BaseModel):
    path: str = Field(description="Luôn là model.yaml: chép vào apps/<package>/model.yaml")
    content: str = Field(
        description="Header SPDX và dòng cách cài do dịch vụ viết, rồi YAML của mô hình đúng chữ; chú thích "
        "đầu tệp mô hình tự viết bị bỏ"
    )


class DraftProblem(BaseModel):
    path: str = Field(description="Tệp có lỗi: model.yaml")
    message: str = Field(
        description="Lỗi khi kiểm như make model-gen: contracts/model.schema.json, rồi luật chéo của bộ sinh"
    )


class DraftGap(BaseModel):
    kind: Literal["map", "workflow", "device", "report", "other"] = Field(
        description="Loại phần mà model.yaml không diễn đạt được: bản đồ, quy trình duyệt nhiều bước, số đo "
        "thiết bị và ngưỡng, mẫu báo cáo, phần khác; mô hình chọn, chưa kiểm"
    )
    quotes: list[str] = Field(
        description="Đoạn của nhu cầu nói phần đó, dịch vụ đã kiểm có trong nhu cầu; có thể rỗng"
    )
    explanation: str = Field(description="Câu tiếng Việt do dịch vụ viết theo loại, cho người đọc phổ thông")


class DraftConcern(BaseModel):
    kind: Literal["unclear", "contradictory"] = Field(
        description="unclear: một đoạn của nhu cầu hiểu được theo nhiều cách; contradictory: hai đoạn trái "
        "nhau"
    )
    quotes: list[str] = Field(
        description="Đoạn của nhu cầu làm bằng chứng, dịch vụ đã kiểm có trong nhu cầu; nhận xét không đủ "
        "đoạn (một với unclear, hai với contradictory) bị bỏ"
    )
    explanation: str = Field(description="Câu mô hình viết về chỗ chưa rõ và cách nó đã hiểu; chưa kiểm")


class PackageDraft(BaseModel):
    """Bản nháp model.yaml (ADR 0088) của một gói mới. Qua bước kiểm thì cài được bằng make model-gen rồi make
    app-install; dịch vụ không ghi gì vào apps/, chỉ ghi một dòng nhật ký và, khi yêu cầu có
    `conversation_id`, giữ lần soạn trong lịch sử của người gửi."""

    outcome: Literal["drafted", "invalid", "refused"] = Field(
        description="drafted: model.yaml qua schema và luật chéo của bộ sinh; invalid: còn lỗi sau lượt sửa, "
        "xem `problems`, `files` vẫn có bản nháp cuối để sửa tay; refused: mô hình nói không soạn được"
    )
    reason: str | None = Field(
        description="Câu tiếng Việt do dịch vụ viết cho người gửi khi invalid hay refused; lỗi của bước kiểm "
        "luôn ghi là lỗi của bản nháp. null khi drafted"
    )
    package: str | None = Field(
        description="Mã gói (`id` của model.yaml) khi drafted: tên thư mục apps/<package>/ và giá trị APP "
        "của make model-gen, make app-install. null khi còn lỗi hay refused"
    )
    files: list[DraftFile] = Field(description="Một tệp model.yaml; rỗng khi refused")
    problems: list[DraftProblem] = Field(description="Lỗi khi kiểm, chỉ khi invalid")
    concerns: list[DraftConcern] = Field(
        description="Chỗ mô hình thấy nhu cầu chưa rõ hay mâu thuẫn, chỉ khi có đoạn chép đúng từ nhu cầu"
    )
    to_write: list[DraftGap] = Field(
        description="Phần của nhu cầu mà model.yaml không diễn đạt được, bộ phận kỹ thuật làm thêm sau khi "
        "cài; không làm bản nháp thành invalid"
    )
    reply: str | None = Field(
        description="Lời trả lời của mô hình cho người dùng, viết tự do, chưa kiểm nghĩa; câu có chữ kỹ "
        "thuật đã bị bỏ. null khi mô hình không viết, không còn câu nào, hay bản nháp còn lỗi (lời viết "
        "trước bước kiểm)"
    )
    model: ModelInfo | None = Field(description="Mô hình đã soạn bản nháp")
    attempts: int = Field(description="Số lượt mô hình đã trả bản nháp: 1, hay 2 khi có lượt sửa trả về")


class DraftConversationSummary(BaseModel):
    conversation_id: UUID
    title: str = Field(description="Tin đầu tiên của cuộc trò chuyện, đúng chữ người gửi đã gõ")
    turns: int = Field(description="Số lần soạn đã giữ trong cuộc trò chuyện")
    package: str | None = Field(description="Mã gói của bản nháp gần nhất qua bước kiểm; null khi chưa có")
    last_at: datetime = Field(description="Lúc soạn lần cuối")


class DraftConversations(BaseModel):
    conversations: list[DraftConversationSummary] = Field(
        description="Cuộc trò chuyện soạn bản nháp của chính người gọi còn trong hạn giữ "
        "(ASSISTANT_MEMORY_DAYS), mới nhất trước"
    )


class DraftTurn(BaseModel):
    message: str = Field(description="Tin người gửi đã gõ ở lần soạn này, không gồm các tin trước")
    draft: PackageDraft = Field(description="Phản hồi đã trả ở lần soạn này")
    asked_at: datetime


class DraftConversation(BaseModel):
    conversation_id: UUID
    turns: list[DraftTurn] = Field(description="Các lần soạn, cũ trước mới sau")
