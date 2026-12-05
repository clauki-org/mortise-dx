# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Hình dạng yêu cầu và phản hồi của assistant, dùng để sinh contracts/assistant.openapi.json. Đổi model thì
# chạy `make contracts`.

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .guard import MAX_QUERY_CHARS

_SLUG = r"^[a-z0-9]+(-[a-z0-9]+)*$"
# Tên trường gốc GraphQL của một bảng (<lược đồ>_<bảng>); ghép vào câu truy vấn nên chỉ nhận chữ không dấu,
# số, gạch dưới.
_IDENTIFIER = r"^[A-Za-z_][A-Za-z0-9_]*$"


_DocumentIds = Annotated[
    list[Annotated[str, Field(pattern=_SLUG, max_length=64)]], Field(min_length=1, max_length=50)
]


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
    # Mã văn bản cùng dạng với `documents` của cấu hình trợ lý: chỉ chữ thường, số, gạch ngang; hay `unit`,
    # kho tài liệu chung của đơn vị (library.py). `unit` không mở thêm gì: người hỏi vốn đọc được mọi văn bản
    # của đơn vị mình qua Hasura.
    documents: _DocumentIds | Literal["unit"] = Field(
        description="Mã văn bản được hỏi: `documents` của cấu hình trợ lý (contracts/assistant.schema.json); "
        "`unit` là mọi văn bản đã nạp cho đơn vị của người hỏi, của các gói đang bật, trừ văn bản mẫu của "
        "lõi khi `app` không phải `core`",
    )
    source: str | None = Field(
        default=None,
        pattern=_IDENTIFIER,
        max_length=128,
        description="Chỉ với `files`, và bắt buộc khi đó: bảng nối gắn tệp vào một dòng (`source` của phần "
        "tài liệu đính kèm, ADR 0041). Chữ nhận dạng chỉ đọc qua dòng nối mà token người hỏi đọc được "
        "(ADR 0092)",
    )
    conversation_id: UUID | None = Field(
        default=None,
        description="Cuộc hội thoại do giao diện sinh (ADR 0101): câu hỏi tiếp được viết lại thành câu "
        "đầy đủ từ các câu trước của chính người hỏi, rồi xét như câu mới; không gửi thì không nhớ gì",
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
    # `understood_as` có mặc định cho mã cũ tạo Answer, nhưng phản hồi luôn mang nó: OpenAPI ghi là bắt buộc.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    outcome: Literal["answered", "refused"]
    answer: str | None = Field(description="Câu trả lời của mô hình; null khi từ chối")
    reason: str | None = Field(description="Lý do từ chối, hiển thị được cho người dùng; null khi trả lời")
    citations: list[Citation] = Field(description="Câu làm căn cứ; rỗng khi từ chối")
    model: ModelInfo | None = Field(
        description="Mô hình đã được hỏi; null khi từ chối mà không gọi mô hình (không có đoạn đủ gần)"
    )
    understood_as: str | None = Field(
        default=None,
        description='Câu đầy đủ trợ lý đã hỏi thay cho câu hỏi tiếp, hiện dạng "Hiểu là: ..." (ADR 0101); '
        "null khi câu hỏi được hỏi nguyên văn",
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
    conversation_id: UUID | None = Field(
        default=None,
        description="Cuộc hội thoại do giao diện sinh (ADR 0101): câu mẫu đã chạy được nhớ như một câu đã "
        'hỏi, để câu hỏi tiếp ("xe đó") hiểu theo nó; không gửi thì không nhớ gì',
    )


Rowset = Literal["assigned_to_me", "whole_unit", "child_units", "shared_with_unit"]


class IntentPin(BaseModel):
    """Lựa chọn người hỏi bấm ở lời hỏi lại K1 (ADR 0084, luật A3). Chỉ thay thực thể, tập dòng hay đơn vị
    mà mô hình dịch ra; bộ luật vẫn xét quyền như mọi câu hỏi."""

    model_config = ConfigDict(extra="forbid")

    entity: str | None = Field(default=None, pattern=_SLUG, max_length=64)
    rowset: Rowset | None = None
    own_unit: bool = Field(default=False, description="true: hỏi về đơn vị của chính người hỏi")
    unit: str | None = Field(
        default=None,
        max_length=200,
        description="Tên đơn vị người hỏi đọc được, chọn ở lời hỏi lại của luật U2: thành điều kiện lọc theo "
        "đơn vị; bộ luật vẫn xét tên đó như U1",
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
    pin: IntentPin | None = Field(
        default=None,
        description="Chỉ khi ASSISTANT_DATA_MODE=intents: lựa chọn đã bấm ở lời hỏi lại; bỏ qua ở chế độ "
        "graphql",
    )
    conversation_id: UUID | None = Field(
        default=None,
        description="Cuộc hội thoại do giao diện sinh (ADR 0101): câu hỏi tiếp được viết lại thành câu "
        "đầy đủ từ các câu trước của chính người hỏi, rồi xét như câu mới; không gửi thì không nhớ gì",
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


class IntentChoice(BaseModel):
    label: str = Field(description="Chữ của nút hỏi lại, do dịch vụ viết")
    pin: IntentPin


class IntentDecision(BaseModel):
    kind: Literal["answer", "K1", "K2", "K3"] = Field(
        description="answer: trả lời; K1: hỏi lại kèm nút; K2: ngoài phạm vi tài khoản; K3: chưa hỗ trợ"
    )
    codes: list[str] = Field(
        description="Mã luật đã quyết định (ADR 0084), ví dụ A1, R1, E4; với câu trả lời có dữ liệu thêm X "
        "khi lời giải thích qua bước kiểm, hay mã đã chặn nó (X0 tới X5, ADR 0100)"
    )
    choices: list[IntentChoice] = Field(description="Nút hỏi lại của K1; rỗng với loại khác")
    askable: list[str] = Field(description="Điều hỏi được, sinh từ lớp ngữ nghĩa; chỉ có ở K3")


class IntentEvidence(BaseModel):
    entity: str = Field(description="Nhãn thực thể đã đọc")
    rowset: Rowset = Field(description="Tập dòng đã đọc, theo vai trò mà luật chọn, không theo mô hình")
    measure: str | None = Field(description="Nhãn số đo; null khi trả danh sách")
    filters: list[str] = Field(description="Điều kiện lọc đã áp, dạng `nhãn: giá trị`")


class Explanation(BaseModel):
    """Lời giải thích của mô hình đã qua bước kiểm X1 tới X5 (ADR 0100)."""

    text: str = Field(
        description="Một đoạn ngắn, chữ của mô hình; mọi số và tên trong đoạn có trong câu trả lời"
    )
    numbers: list[str] = Field(description="Các số đoạn nhắc tới, đúng chữ trong đoạn")
    names: list[str] = Field(description="Các tên riêng (cụm viết hoa) đoạn nhắc tới")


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
        default=None,
        description="Mô hình đã viết câu truy vấn, hay đã dịch câu hỏi thành ý định ở chế độ intents (câu do "
        "mã dựng); null với câu mẫu (không qua mô hình)",
    )
    attempts: int | None = Field(
        default=None,
        description="Số lượt mô hình viết câu: 1, hay 2 khi guard từ chối câu đầu và mô hình viết lại; 1 ở "
        "chế độ intents (một lượt dịch); null với câu mẫu",
    )
    refused_by: Literal["model", "guard", "hasura", "rules"] | None = Field(
        default=None,
        description="Bước đã từ chối câu hỏi gõ tự do: mô hình nói không trả lời được, guard chặn câu mô "
        "hình viết, Hasura từ chối câu đã qua guard, hay bộ luật của ADR 0084 (chế độ intents); null khi có "
        "dữ liệu và với câu mẫu",
    )
    # Năm trường dưới chỉ có giá trị ở chế độ ASSISTANT_DATA_MODE=intents (ADR 0084, ADR 0100).
    answer: str | None = Field(
        default=None, description="Câu trả lời theo mẫu, dòng phạm vi đứng đầu; null khi từ chối"
    )
    scope: str | None = Field(default=None, description="Dòng phạm vi do mã viết; null khi từ chối")
    decision: IntentDecision | None = Field(default=None, description="Loại quyết định và mã luật")
    evidence: IntentEvidence | None = Field(
        default=None, description="Căn cứ của câu trả lời; null khi từ chối"
    )
    explanation: Explanation | None = Field(
        default=None,
        description="Lời giải thích của mô hình sau câu theo mẫu, chỉ có khi qua bước kiểm (ADR 0100); null "
        "khi tắt, khi gói giữ dữ liệu cần bảo vệ mà mô hình là API ngoài, hay khi không qua",
    )
    understood_as: str | None = Field(
        default=None,
        description='Câu đầy đủ trợ lý đã hỏi thay cho câu hỏi tiếp, hiện dạng "Hiểu là: ..." (ADR 0101); '
        "null khi câu hỏi được hỏi nguyên văn",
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


class ConversationTurn(BaseModel):
    question: str = Field(description="Chữ người hỏi đã gõ")
    resolved: str | None = Field(description="Câu đầy đủ trợ lý đã hỏi thay; null khi hỏi nguyên văn")
    asked_at: datetime


class Conversation(BaseModel):
    conversation_id: UUID
    kind: Literal["documents", "data"]
    app: str
    turns: list[ConversationTurn] = Field(description="Câu hỏi, cũ trước mới sau; không có câu trả lời")


class Conversations(BaseModel):
    conversations: list[Conversation] = Field(
        description="Cuộc hội thoại của chính người hỏi còn trong hạn giữ (ASSISTANT_MEMORY_DAYS), mới nhất "
        "trước"
    )


class ForgetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: UUID | None = Field(
        default=None, description="Cuộc hội thoại cần xóa; không gửi thì xóa mọi cuộc của người hỏi"
    )


class Forgotten(BaseModel):
    removed: int = Field(description="Số câu đã xóa; 0 khi mã không có hay không phải của người hỏi")
