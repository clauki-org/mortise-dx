# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đường ống cố định của ADR 0021: kiểm đầu vào, tìm, phân loại bằng điểm tìm, sinh, kiểm, trả. Thứ tự không
# đổi theo câu hỏi và mô hình không gọi công cụ nào, để mọi câu trả lời đi qua cùng các bước kiểm.

from . import file_texts, library, retrieval, semantic
from .config import settings
from .errors import Denied
from .model import Model, one_turn
from .retrieval import Caller
from .schemas import Answer, Citation, ModelInfo, Question
from .verify import Unverified, check

NO_EVIDENCE = "Không tìm thấy đoạn nào trong các văn bản được hỏi đủ gần câu hỏi; trợ lý không trả lời."
DECLINED = "Các đoạn tìm được không đủ để trả lời câu hỏi này."


def refuse(reason: str, model: ModelInfo | None = None) -> Answer:
    return Answer(outcome="refused", answer=None, reason=reason, citations=[], model=model)


def _evidence(caller: Caller, question: Question, text: str) -> list[retrieval.Sentence]:
    # Chữ nhận dạng của tệp tải lên (ADR 0092) không có véc-tơ, nên luôn tìm theo từ khóa; rẽ trước nhánh tìm
    # kết hợp, nếu không hàm tìm theo nghĩa chỉ tìm trong văn bản của gói và trả rỗng.
    if question.app == file_texts.FILES:
        if library.is_unit(question.documents):
            raise Denied(400, "Với app files, documents là danh sách mã tệp, không phải unit.")
        return retrieval.evidence(text, file_texts.fetch(caller, question.documents, question.source))
    if question.source is not None:
        raise Denied(400, "source chỉ dùng cho câu hỏi về tệp tải lên (app là files).")
    # Kho tài liệu chung (`documents: unit`) gồm văn bản của nhiều gói: tìm từng gói rồi xếp chung, nên trần
    # số đoạn (top_passages) áp trên cả kho, không trên từng gói.
    shelves = library.groups(caller, question.app, question.documents)
    # Tìm kết hợp chỉ khi bật (ADR 0080); không dùng được thì semantic.ranked trả None và câu hỏi đi đúng
    # đường từ khóa của ADR 0021, nên mặc định và lúc thiếu mô hình cho cùng kết quả như trước.
    if settings.retrieval == "hybrid":
        scored = semantic.ranked(caller, shelves, text)
        if scored is not None:
            passing = [passage for score, passage in scored if score >= settings.hybrid_min_score]
            return retrieval.sentences(passing[: settings.top_passages])
    passages = [p for app, documents in shelves.items() for p in retrieval.fetch(caller, app, documents)]
    return retrieval.evidence(text, passages)


def ask(caller: Caller, question: Question, model: Model, timeout: float | None = None) -> Answer:
    text = question.question.strip()
    if not text:
        raise Denied(400, "Câu hỏi trống.")
    if len(text) > settings.max_question_chars:
        raise Denied(400, f"Câu hỏi dài quá {settings.max_question_chars} ký tự; hỏi ngắn hơn.")
    sentences = _evidence(caller, question, text)
    if not sentences:
        return refuse(NO_EVIDENCE)
    with one_turn():
        # Hạn riêng chỉ khi màn hình hỏi chung (ADR 0099) đã dùng một phần hạn để dịch ý định.
        reply = (
            model.generate(text, sentences) if timeout is None else model.generate(text, sentences, timeout)
        )
    if not reply["answerable"]:
        return refuse(DECLINED, model.info)
    try:
        cited = check(reply, sentences)
    except Unverified as problem:
        return refuse(f"Câu trả lời không qua bước kiểm: {problem}", model.info)
    citations = [
        Citation(
            document_id=s.passage.document_id,
            title=s.passage.title,
            passage_id=s.passage.passage_id,
            label=s.passage.label,
            sentence=s.text,
            ocr=s.passage.ocr,
        )
        for s in cited
    ]
    return Answer(
        outcome="answered", answer=reply["answer"].strip(), reason=None, citations=citations, model=model.info
    )
