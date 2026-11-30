# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Hình dạng yêu cầu và phản hồi của đường soạn bản nháp cấu hình gói (ADR 0071), tách khỏi schemas.py vì là
# một đường riêng; main.py dùng chúng để sinh contracts/assistant.openapi.json cùng các model khác. Đổi model
# thì chạy `make contracts`.

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .schemas import ModelInfo


class DraftRequest(BaseModel):
    """Nhu cầu cần soạn bản nháp cấu hình gói (ADR 0071)."""

    model_config = ConfigDict(extra="forbid")

    need: str = Field(
        description="Tin người dựng hệ thống vừa gõ: gói cần những màn hình nào, quản lý gì, hay một câu "
        "hỏi, lời nhờ gợi ý; độ dài tối đa: ASSISTANT_DRAFT_MAX_MESSAGE_CHARS"
    )
    earlier: list[str] = Field(
        default_factory=list,
        description="Các tin người đó đã gửi trước trong cùng cuộc trò chuyện, cũ trước, làm ngữ cảnh; tin "
        "cũ nhất bị bỏ khi tổng vượt ASSISTANT_DRAFT_MAX_EARLIER_CHARS. Dịch vụ không lưu hội thoại (#288)",
    )


class DraftFile(BaseModel):
    path: str = Field(description="Đường dẫn tương đối trong thư mục gói apps/<gói>/")
    component: str | None = Field(
        description="Thành phần mà mục menu trỏ tới tệp này khai trong app.yaml; null với app.yaml, tệp "
        "không mục nào trỏ tới, và tệp của mục khai thành phần chưa có bản mô tả"
    )
    item: str | None = Field(
        description="id của mục menu hay khối trỏ tới tệp này trong app.yaml; null với app.yaml và tệp không "
        "mục nào trỏ tới"
    )
    content: str = Field(
        description="Nội dung YAML do mô hình viết, đúng chữ; riêng app.yaml của bản nháp partial là bản "
        "dịch vụ viết lại sau khi bỏ các mục đã tách ra"
    )


class DraftProblem(BaseModel):
    path: str = Field(description="Tệp có lỗi")
    message: str = Field(description="Lỗi khi kiểm theo contracts/, như `make check-fast` báo")


class DraftArgument(BaseModel):
    need: str = Field(description="Đoạn của nhu cầu mà lập luận dựa vào; dịch vụ đã kiểm có trong nhu cầu")
    capability: str = Field(
        description="Câu nguyên văn trong contracts/<thành phần>.component.yaml mô tả công dụng đáp ứng đoạn "
        "đó; dịch vụ chép theo mã mô hình chỉ ra"
    )
    why: str = Field(description="Câu mô hình viết nối đoạn nhu cầu với công dụng; không qua bước kiểm nào")


class DraftChoice(BaseModel):
    item: str = Field(description="id của mục menu hay khối trong app.yaml")
    component: str = Field(description="Thành phần mục đó dùng, đọc từ app.yaml")
    arguments: list[DraftArgument] = Field(
        description="Tối đa ba lập luận vì sao thành phần hợp với nhu cầu; lập luận có đoạn nhu cầu không "
        "có trong nhu cầu hay mã câu không có trong bản mô tả bị bỏ"
    )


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


class DraftSetAside(BaseModel):
    item: str | None = Field(description="id của mục đã tách ra; null với tệp không thuộc mục nào")
    component: str | None = Field(description="Thành phần mục đó khai trong app.yaml của mô hình")
    files: list[DraftFile] = Field(description="Tệp cấu hình của mục, đúng chữ mô hình viết, để sửa tay")
    reasons: list[str] = Field(description="Vì sao mục bị tách ra, câu do dịch vụ viết từ lỗi khi kiểm")


class PackageDraft(BaseModel):
    """Bản nháp app.yaml và cấu hình của các mục menu, khối. Không có migration, quyền Hasura, BPMN hay văn
    bản, nên chưa cài được ngay; dịch vụ không ghi gì vào apps/, chỉ ghi một dòng nhật ký."""

    outcome: Literal["drafted", "partial", "invalid", "refused"] = Field(
        description="drafted: mọi tệp qua bước kiểm; partial: các mục còn lỗi sau lượt sửa đã được tách ra "
        "(`set_aside`), phần còn lại trong `files` qua bước kiểm; invalid: lỗi ở phần chung của app.yaml nên "
        "không tách được, xem `problems`; refused: mô hình nói không soạn được"
    )
    reason: str | None = Field(
        description="Câu tiếng Việt do dịch vụ viết cho người gửi khi partial, invalid hay refused: phần nào "
        "chưa dùng được và vì sao; lỗi của bước kiểm luôn ghi là lỗi của bản nháp. null khi drafted"
    )
    files: list[DraftFile] = Field(
        description="Các tệp của bản nháp; với partial chỉ gồm phần qua bước kiểm; rỗng khi refused"
    )
    problems: list[DraftProblem] = Field(
        description="Lỗi khi kiểm: với invalid là mọi lỗi, với partial là lỗi của phần đã tách ra; rỗng khi "
        "drafted"
    )
    set_aside: list[DraftSetAside] = Field(
        description="Mục và tệp đã tách ra kèm lý do: khi partial, và khi invalid vì mọi mục đều lỗi"
    )
    concerns: list[DraftConcern] = Field(
        description="Chỗ mô hình thấy nhu cầu chưa rõ hay mâu thuẫn, chỉ khi có đoạn chép đúng từ nhu cầu"
    )
    to_write: list[DraftProblem] = Field(
        description="Tệp app.yaml khai (quy trình, luật, văn bản, bảng thẩm quyền) mà bản nháp không có; "
        "viết trước khi cài. Không làm bản nháp thành invalid"
    )
    choices: list[DraftChoice] = Field(description="Lý do chọn thành phần của từng mục menu hay khối")
    reply: str | None = Field(
        description="Lời trả lời của mô hình cho người dùng, viết tự do, chưa kiểm nghĩa; câu có chữ kỹ "
        "thuật đã bị bỏ. null khi mô hình không viết, không còn câu nào, hay bản nháp còn lỗi hoặc bị tách "
        "một phần (lời viết trước bước kiểm)"
    )
    model: ModelInfo | None = Field(description="Mô hình đã soạn bản nháp")
    attempts: int = Field(description="Số lượt mô hình đã trả bản nháp: 1, hay 2 khi có lượt sửa trả về")
