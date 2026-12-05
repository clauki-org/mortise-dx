# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Chọn đường cho màn hình hỏi chung (ADR 0099): văn bản, dữ liệu, cả hai hay chưa rõ. Hàm thuần, không gọi gì
# ra ngoài, để kiểm thử mọi tổ hợp không cần mô hình. Đường chỉ chọn câu hỏi đi tới đâu; quyền và phạm vi vẫn
# do từng đường quyết định như khi hỏi riêng (ADR 0021, ADR 0084), nên chọn sai đường chỉ cho một câu trả lời
# lạc chỗ hay lời từ chối, không bao giờ lộ dữ liệu.

from dataclasses import dataclass

from . import pipeline
from .errors import Denied
from .schemas import Answer, DataAnswer

NO_ROUTE = "Mục trợ lý này không hỏi được {what}; chọn đường khác."
_WHAT = {"documents": "văn bản", "data": "dữ liệu", "both": "cả văn bản lẫn dữ liệu"}


@dataclass(frozen=True)
class Offer:
    """Đường mà mục menu có: `documents` khi cấu hình khai văn bản, `data` khi khai khối dữ liệu."""

    documents: bool
    data: bool

    def has(self, route: str) -> bool:
        return {"documents": self.documents, "data": self.data, "both": self.documents and self.data}[route]


def chosen(offer: Offer, route: str) -> str:
    """Đường người hỏi bấm; mục không có đường đó là 400, không lặng lẽ đổi sang đường khác."""
    if not offer.has(route):
        raise Denied(400, NO_ROUTE.format(what=_WHAT[route]))
    return route


def only(offer: Offer) -> str | None:
    """Mục chỉ có một đường thì không cần chọn."""
    if offer.documents and offer.data:
        return None
    return "documents" if offer.documents else "data"


def by_intent(intent: dict | None) -> str:
    """Đường theo `kind` của ý định. Ý định sai schema (luật V1) là chưa rõ: phần dữ liệu trả K3 kèm nút đổi
    đường, không đoán thay mô hình."""
    kind = (intent or {}).get("kind")
    return kind if kind in ("documents", "data", "both") else "unclear"


# Không dịch ý định thì không có gì để chọn giữa hai đường mà không gọi mô hình. Văn bản đi trước vì đường đó
# từ chối ở bước tìm khi không có đoạn đủ gần, không cần mô hình; câu hỏi dữ liệu thì người hỏi bấm nút đổi
# đường một lần. Đoán theo từ khóa ("bao nhiêu", "mấy") thì sai cả hai chiều: văn bản cũng hỏi thời hạn, diện
# tích.
FALLBACK = "documents"


# Lượt hỏi thêm ở đường kia (ADR 0099, bổ sung 2026-12-05) chỉ khi đường đã chọn không có căn cứ: văn bản
# không có đoạn đủ gần hay mô hình nói các đoạn không đủ; dữ liệu không có thực thể, số đo hợp câu hỏi (V3), ý
# định không đặt lên được thực thể (V2) hay sai dạng (V1). Danh sách cho phép, không danh sách cấm: lời từ
# chối vì quyền hay phạm vi (U1, U2, R1, R2, W1, W2, T1, K2) là câu trả lời đúng, hỏi đường kia thì lách được
# nó, và luật thêm sau mặc nhiên không hỏi thêm. Câu trả lời không qua bước kiểm cũng không: mô hình đã có căn
# cứ.
NO_BASIS_REASONS = (pipeline.NO_EVIDENCE, pipeline.DECLINED)
NO_BASIS_CODES = frozenset({"V1", "V2", "V3"})


def documents_lack_basis(answer: Answer | None) -> bool:
    return answer is not None and answer.outcome == "refused" and answer.reason in NO_BASIS_REASONS


def data_lacks_basis(answer: DataAnswer | None) -> bool:
    if answer is None or answer.outcome != "refused" or answer.refused_by != "rules" or not answer.decision:
        return False
    codes = set(answer.decision.codes)
    return bool(codes) and codes <= NO_BASIS_CODES


def lacks_basis(answer: Answer | DataAnswer | None) -> bool:
    return documents_lack_basis(answer) if isinstance(answer, Answer) else data_lacks_basis(answer)
