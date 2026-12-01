# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Hình dạng yêu cầu và phản hồi của assistant, dùng để sinh contracts/assistant.openapi.json. Đổi model thì
# chạy `make contracts`.

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .guard import MAX_QUERY_CHARS

_SLUG = r"^[a-z0-9]+(-[a-z0-9]+)*$"


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(
        description="Câu hỏi; độ dài tối đa do người vận hành đặt (ASSISTANT_MAX_QUESTION_CHARS)"
    )
    app: str = Field(
        pattern=_SLUG,
        max_length=64,
        description="Gói sở hữu văn bản, `core` cho văn bản mẫu, hay `files` cho chữ nhận dạng của tệp tải "
        "lên (ADR 0092); với `files`, `documents` là mã tệp của /v1/files",
    )
    # Mã văn bản cùng dạng với `documents` của cấu hình trợ lý: chỉ chữ thường, số, gạch ngang.
    documents: list[Annotated[str, Field(pattern=_SLUG, max_length=64)]] = Field(
        min_length=1,
        max_length=50,
        description="Mã văn bản được hỏi: `documents` của cấu hình trợ lý (contracts/assistant.schema.json)",
    )


class Citation(BaseModel):
    # `ocr` có mặc định để mã cũ tạo Citation không phải đổi, nhưng phản hồi luôn mang nó: OpenAPI ghi là bắt
    # buộc.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    document_id: str
    title: str = Field(description="Tên văn bản")
    passage_id: str
    label: str = Field(description="Vị trí của đoạn trong văn bản, lấy từ dữ liệu của gói")
    sentence: str = Field(description="Câu nguyên văn trong dữ liệu, không phải chữ của mô hình")
    ocr: bool = Field(
        default=False,
        description="true: câu lấy từ chữ nhận dạng (OCR) của tệp tải lên, có thể sai so với bản gốc "
        "(ADR 0092)",
    )


class ModelInfo(BaseModel):
    name: str = Field(description="Tên mô hình mà nhà cung cấp nhận")
    provider: Literal["ollama", "openai-compatible"] = Field(
        description="Cách gọi mô hình, do người vận hành chọn bằng ASSISTANT_LLM_PROVIDER"
    )
    location: Literal["local", "api"] = Field(
        description="local: Ollama trong mạng nội bộ của bản cài; api: câu hỏi và đoạn văn bản gửi tới `host`"
    )
    host: str | None = Field(description="Tên máy của API khi `location` là `api`; null khi chạy tại chỗ")


class Answer(BaseModel):
    outcome: Literal["answered", "refused"]
    answer: str | None = Field(description="Câu trả lời của mô hình; null khi từ chối")
    reason: str | None = Field(description="Lý do từ chối, hiển thị được cho người dùng; null khi trả lời")
    citations: list[Citation] = Field(description="Câu làm căn cứ; rỗng khi từ chối")
    model: ModelInfo | None = Field(
        description="Mô hình đã được hỏi; null khi từ chối mà không gọi mô hình (không có đoạn đủ gần)"
    )


class ErrorBody(BaseModel):
    error: str = Field(description="Lý do bằng tiếng Việt, hiển thị được cho người dùng")


class DataQuery(BaseModel):
    """Câu hỏi dữ liệu (ADR 0027). Bảng, cột được phép không đi theo yêu cầu: dịch vụ đọc từ mục `item`."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(
        description="Câu hỏi hiện trên màn hình; độ dài tối đa: ASSISTANT_MAX_QUESTION_CHARS"
    )
    app: str = Field(pattern=_SLUG, max_length=64, description="Gói của mục menu, hay `core` cho mục mẫu")
    item: str = Field(
        pattern=_SLUG, max_length=64, description="Mục menu `component: assistant` có khối `data`"
    )
    # Cùng trần với guard: câu dài hơn bị chặn ngay khi đọc thân yêu cầu, không vào nhật ký hay phản hồi.
    query: str = Field(
        max_length=MAX_QUERY_CHARS,
        description="Câu GraphQL chỉ đọc; phải qua guard (bảng, cột, toán tử, limit theo cấu hình của mục)",
    )


class DataQuestion(BaseModel):
    """Câu hỏi dữ liệu gõ tự do (ADR 0034): mô hình viết câu truy vấn, câu qua cùng guard như `DataQuery`."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(
        description="Câu hỏi người dùng gõ; độ dài tối đa: ASSISTANT_MAX_QUESTION_CHARS. Không gửi bảng "
        "hay câu truy vấn: dịch vụ đọc bảng, cột được phép từ mục `item` và mô hình viết câu."
    )
    app: str = Field(pattern=_SLUG, max_length=64, description="Gói của mục menu, hay `core` cho mục mẫu")
    item: str = Field(
        pattern=_SLUG, max_length=64, description="Mục menu `component: assistant` có khối `data`"
    )


class DataColumn(BaseModel):
    key: str = Field(description="Khóa của ô trong mỗi dòng: tên cột, hay <quan hệ>.<cột>")
    label: str = Field(description="Tiêu đề cột lấy từ cấu hình của gói")


Cell = str | int | float | bool | None


class DataTable(BaseModel):
    title: str = Field(description="Tên bảng lấy từ cấu hình của gói")
    columns: list[DataColumn]
    rows: list[dict[str, Cell]] = Field(
        description="Dòng Hasura trả về theo quyền người hỏi, nguyên giá trị; giao diện hiện như chữ thường"
    )


class DataAnswer(BaseModel):
    """Kết quả của cả câu mẫu (`/data-queries`) và câu hỏi gõ tự do (`/data-questions`)."""

    # Ba trường của câu hỏi gõ tự do có mặc định null cho câu mẫu, nhưng phản hồi luôn mang chúng: OpenAPI ghi
    # là bắt buộc để giao diện không phải đoán trường vắng hay null.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    outcome: Literal["data", "refused"]
    reason: str | None = Field(description="Lý do từ chối, hiển thị được cho người dùng; null khi có dữ liệu")
    query: str = Field(
        description="Câu truy vấn đã chạy, hay câu bị từ chối; đúng chữ, không sửa. Chuỗi rỗng khi mô hình "
        "không viết câu nào (`refused_by` là `model`)"
    )
    tables: list[DataTable] = Field(description="Bảng kết quả; rỗng khi từ chối")
    model: ModelInfo | None = Field(
        default=None, description="Mô hình đã viết câu truy vấn; null với câu mẫu (không qua mô hình)"
    )
    attempts: int | None = Field(
        default=None,
        description="Số lượt mô hình viết câu: 1, hay 2 khi guard từ chối câu đầu và mô hình viết lại; null "
        "với câu mẫu",
    )
    refused_by: Literal["model", "guard", "hasura"] | None = Field(
        default=None,
        description="Bước đã từ chối câu hỏi gõ tự do: mô hình nói không trả lời được, guard chặn câu mô "
        "hình viết, hay Hasura từ chối câu đã qua guard; null khi có dữ liệu và với câu mẫu",
    )


class SemanticsQuery(BaseModel):
    """Điều người hỏi được hỏi về dữ liệu (ADR 0084), theo lớp ngữ nghĩa của gói đang bật ở tenant."""

    model_config = ConfigDict(extra="forbid")

    app: str | None = Field(
        default=None, pattern=_SLUG, max_length=64, description="Chỉ gói này; không gửi thì mọi gói"
    )


class AskableTerm(BaseModel):
    id: str
    label: str = Field(description="Nhãn lấy từ lớp ngữ nghĩa của gói")
    unit: str | None = Field(default=None, description="Đơn vị của số đo, nếu có")
    values: list[str] = Field(default=[], description="Nhãn các giá trị được lọc của chiều, nếu gói liệt kê")


class AskableEntity(BaseModel):
    id: str
    label: str
    rowsets: list[Literal["assigned_to_me", "whole_unit", "child_units", "shared_with_unit"]] = Field(
        description="Tập dòng mà vai trò trong token nhận: dòng giao cho người hỏi, cả đơn vị, đơn vị cấp "
        "dưới, hay dòng đơn vị khác chia sẻ"
    )
    aggregate_only: bool = Field(description="true: chỉ hỏi được số, không liệt kê dòng")
    measures: list[AskableTerm]
    dimensions: list[AskableTerm]
    time_fields: list[AskableTerm]


class AskablePackage(BaseModel):
    app: str
    unit_noun: str | None = Field(description="Từ gọi đơn vị của người hỏi trong câu trả lời")
    entities: list[AskableEntity]


class Askable(BaseModel):
    packages: list[AskablePackage] = Field(
        description="Gói có ít nhất một thực thể mà vai trò trong token hỏi được; không có nguồn, cột "
        "hay vai trò"
    )
