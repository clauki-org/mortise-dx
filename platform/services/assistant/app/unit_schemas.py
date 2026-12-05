# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Hình dạng yêu cầu và phản hồi của các đường văn bản đơn vị (ADR 0119, unit_documents.py), vào
# contracts/assistant.openapi.json qua `make contracts`.

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

_SLUG = r"^[a-z0-9]+(-[a-z0-9]+)*$"


class UnitDocument(BaseModel):
    document_id: str
    title: str
    app: str = Field(
        description="Chủ sở hữu: `unit` là đơn vị tải lên, `core` là văn bản mẫu, còn lại là mã gói"
    )
    source: Literal["unit", "package", "sample"]
    created_at: datetime
    passages: int = Field(description="Số đoạn đã tách")
    embedded: int = Field(description="Số đoạn có véc-tơ còn dùng được của mô hình embedding đang cấu hình")
    status: Literal["ready", "missing_vectors"] = Field(
        description="`ready` khi mọi đoạn có véc-tơ; `missing_vectors` khi còn đoạn chưa tính, trợ lý vẫn "
        "tìm đoạn đó theo từ khóa"
    )
    file_id: str | None = Field(
        description="Bản gốc .docx trong /v1/files; chỉ văn bản đơn vị tải lên mới có"
    )
    source_url: str = Field(
        description="Nơi lấy bản gốc: địa chỉ công bố với văn bản của gói, đường /v1/files với văn bản "
        "tải lên"
    )
    uploaded_by: str | None = Field(description="`sub` của người tải lên; null với văn bản của gói")


class ExternalModel(BaseModel):
    host: str | None = Field(
        description="Tên máy của API mô hình; câu trích từ văn bản được gửi tới đây khi trả lời"
    )
    model: str


class UnitDocuments(BaseModel):
    documents: list[UnitDocument]
    missing_vectors: int = Field(description="Tổng số đoạn của đơn vị chưa có véc-tơ còn dùng được")
    indexing: bool = Field(description="Dịch vụ đang tính véc-tơ cho đơn vị này")
    index_error: str | None = Field(
        description="Lý do lần tính véc-tơ gần nhất của đơn vị không xong; null khi xong"
    )
    external_model: ExternalModel | None = Field(
        description="Có khi bản cài trả lời bằng mô hình qua API ngoài (ADR 0021); null khi mô hình chạy "
        "tại chỗ"
    )
    max_bytes: int = Field(description="Cỡ tối đa của một tệp tải lên, byte")


class DeleteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_id: str = Field(pattern=_SLUG, max_length=64)


class Reindex(BaseModel):
    pending: int = Field(description="Số đoạn chưa có véc-tơ khi bắt đầu tính")
