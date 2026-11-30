# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Lời trả lời tự do của trợ lý trong khung chat soạn bản nháp cấu hình gói (ADR 0071): dạng mô hình
# phải trả (draft_prompt.py ghép vào DRAFT_SCHEMA), cách viết dặn mô hình, và bước lọc trước khi trả cho
# người dùng. Người đọc là nhân viên, trưởng nhóm, quản lý; chữ kỹ thuật thuộc khối chi tiết của giao diện.

import logging
import re

log = logging.getLogger("assistant.draft")

SCHEMA = {"type": "string"}

RULES = [
    "reply: lời bạn nói với người dùng trong khung chat, như một người đồng nghiệp hiểu việc, xưng "
    "mình, gọi bạn, tiếng Việt có dấu, câu tự nhiên, ngắn gọn. Trả lời đúng điều người dùng vừa nói: "
    "nhu cầu có thể gồm nhiều tin, tin cũ trước, cách nhau một dòng trống; tin cuối là điều người dùng "
    "vừa nói. Tin cuối là một câu hỏi hay lời nhờ gợi ý thì trả lời thẳng câu đó bằng nội dung cụ thể, "
    "kể cả khi không soạn được gì. Vào thẳng nội dung, không mở đầu bằng lời chào.",
    "- concerns có phần tử thì reply nói từng chỗ đó bằng lời thường, trích lại đúng đoạn của người "
    "dùng trong ngoặc kép, nói bạn đã làm theo cách hiểu nào và hỏi họ có đúng ý không.",
    "- Người dùng nhờ gợi ý thì tự đề xuất cụ thể từ điều đã biết, chỗ còn để trống thì nêu vài ví dụ "
    "hay gặp (loại đối tượng, thông tin nên lưu, ai làm bước nào, cần xem số liệu gì), rồi hỏi họ chọn "
    "hay sửa; không chỉ hỏi ngược lại.",
    "- Đoạn đầu nói ngay kết quả: soạn được thì nói đã tạo bản nháp gồm những màn hình nào; có chỗ "
    "mâu thuẫn hay chưa rõ thì nói chỗ chưa ổn đó; không soạn được thì nói vì sao. Giao diện liệt kê các "
    "tệp ngay sau lời của bạn, nên không kể lại từng tệp.",
    "- Khi hợp với điều người dùng nói, reply có thể gồm: bạn hiểu ứng dụng cần làm gì; người dùng sẽ "
    "thấy và làm được gì trên ứng dụng; phần nào còn phải hoàn thiện trước khi dùng thật; một câu hỏi "
    "lại để làm tiếp. Đó là các ý nên có, không phải mẫu cố định: chỉ nói ý nào cần, theo thứ tự tự "
    "nhiên, không đặt tiêu đề.",
    "- reply không thay cho việc soạn: nhu cầu đủ để dựng màn hình thì vẫn soạn mọi phần làm được, điều "
    "còn muốn hỏi thì hỏi trong reply. Chỉ khi nhu cầu thiếu tới mức không soạn được mới nói cần thêm gì, "
    "kèm ví dụ cách viết từ chính nhu cầu đó.",
    "- Nói bằng việc của người dùng: ai nhập, ai xem, ai duyệt, trạng thái đổi thế nào. Không nhắc tên "
    "tệp, đường dẫn, khóa cấu hình hay thuật ngữ lập trình. Phần còn phải làm thêm trước khi dùng thật "
    "thì chỉ nói bằng lời thường, ví dụ bộ phận kỹ thuật cần làm thêm phần lưu dữ liệu và các bước duyệt; "
    "không kể tên loại tệp hay công cụ.",
    "- Viết hoa đầu câu như thường lệ; không dùng dấu sao, dấu thăng hay tiêu đề. Đoạn cách nhau một "
    "dòng trống; liệt kê thì mỗi ý một dòng bắt đầu bằng dấu gạch ngang và dấu cách. Tối đa khoảng 150 từ.",
]

# Chữ kỹ thuật mà người đọc phổ thông không hiểu. Mô hình được dặn không viết, nhưng lời dặn không bảo
# đảm gì; câu có chữ đó thì bỏ câu, phần còn lại vẫn hiện. Bỏ cả lời thì đã thử ngày 2026-11-29: mô hình hay
# nhắc tên công cụ ở câu "bộ phận kỹ thuật cần làm thêm", nên một nửa số lời bị bỏ và người dùng chỉ thấy câu
# dự phòng của giao diện. Không liệt kê các chữ này trong RULES: cùng ngày, mô hình đọc "apps/" trong lời dặn
# rồi đặt mọi tệp vào apps/<gói>/, nên cả ba câu mẫu đều thiếu app.yaml ở gốc.
_TECHNICAL = re.compile(
    r"\b(yaml|yml|xml|bpmn|schema|migration|hasura|graphql|json|sql)\b"
    r"|apps/|make |\.ya?ml\b|\b[a-z]+_[a-z_]+\b",
    re.IGNORECASE,
)
# Lời dài hơn thế này là mô hình kể lại cả bản nháp thay vì trả lời; gấp vài lần 150 từ mà RULES dặn.
_MAX_CHARS = 3000
# Mô hình vẫn có thể viết in đậm hay tiêu đề kiểu markdown; giao diện hiện chữ thường nên bỏ ký hiệu đó.
_MARKUP = re.compile(r"\*\*|__|^#+\s*", re.MULTILINE)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_ITEM = re.compile(r"^[-*•]\s+")


def clean(raw: object) -> str | None:
    """Lời trả cho người dùng, bỏ câu có chữ kỹ thuật; None khi mô hình không viết, lời quá dài hay không còn
    câu nào."""
    if not isinstance(raw, str):
        return None
    text = _MARKUP.sub("", raw)
    if len(text) > _MAX_CHARS:
        return None
    lines = _without_dangling_leads([_plain_line(line) for line in text.splitlines()])
    # Giữ dòng trống làm chỗ ngắt đoạn, bỏ dòng trống lặp lại.
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return text or None


def _plain_line(line: str) -> str:
    """Dòng đã gộp khoảng trắng, bỏ các câu có chữ kỹ thuật; chuỗi rỗng khi không còn câu nào."""
    line = " ".join(line.split())
    marker = _ITEM.match(line)
    prefix = marker.group(0) if marker else ""
    sentences = _SENTENCE_END.split(line[len(prefix) :])
    kept = [sentence for sentence in sentences if not _technical(sentence)]
    return f"{prefix}{' '.join(kept)}" if kept else ""


def _technical(sentence: str) -> bool:
    found = _TECHNICAL.search(sentence)
    if found:
        # Chỉ ghi chữ bị bắt, không ghi câu: câu có thể chép lại nhu cầu của người dùng.
        log.info("Bỏ một câu trong lời của mô hình vì có chữ kỹ thuật %r", found.group(0))
    return found is not None


def _without_dangling_leads(lines: list[str]) -> list[str]:
    """Bỏ câu dẫn kết thúc bằng dấu hai chấm khi mọi ý của danh sách sau nó đã bị bỏ, để lời không cụt."""
    kept = []
    for index, line in enumerate(lines):
        following = next((after for after in lines[index + 1 :] if after), "")
        if line.endswith(":") and not _ITEM.match(line) and not _ITEM.match(following):
            continue
        kept.append(line)
    return kept
