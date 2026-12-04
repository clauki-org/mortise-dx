# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Lời trả cho người gửi nhu cầu của bản nháp gói (ADR 0115): câu tiếng Việt do dịch vụ viết từ kết quả của
# bước kiểm, phần nhu cầu mà model.yaml không diễn đạt được, và nhận xét của mô hình về nhu cầu sau khi kiểm
# bằng chứng. Ai sai do dịch vụ quyết, không do mô hình: lỗi của bước kiểm là chữ mô hình viết sai (YAML, mã,
# quan hệ), nhu cầu không gây ra được, nên lời trả luôn nói lỗi nằm ở bản nháp. Mô hình chỉ được nói nhu cầu
# chưa rõ hay mâu thuẫn khi chép đúng đoạn của nhu cầu; nhận xét không có đoạn nào khớp thì bị bỏ, để mô hình
# không đổ lỗi cho người dùng khi người dùng viết đúng. drafts.py gọi các hàm này khi trả bản nháp.

import unicodedata

from .draft_schemas import DraftConcern, DraftGap

# Số đoạn nhu cầu tối thiểu của mỗi loại nhận xét: mâu thuẫn là giữa hai đoạn.
QUOTES_NEEDED = {"unclear": 1, "contradictory": 2}
MAX_CONCERNS = 3
# Câu cho từng loại phần mà model.yaml không có (draft_prompt.GAP_KINDS). Dịch vụ viết, không phải mô hình, để
# người đọc không gặp chữ kỹ thuật hay lời hứa mà nền tảng không làm.
GAPS = {
    "map": ("Bản đồ: dữ liệu chưa có vị trí trên bản đồ; bộ phận kỹ thuật bổ sung lớp bản đồ cho ứng dụng."),
    "workflow": (
        "Quy trình duyệt nhiều bước: bản nháp chỉ có trạng thái để chọn; bộ phận kỹ thuật bổ sung quy trình "
        "duyệt cho ứng dụng."
    ),
    "device": "Số đo thiết bị và cảnh báo vượt ngưỡng: bộ phận kỹ thuật bổ sung luật ngưỡng cho ứng dụng.",
    "report": "Mẫu báo cáo để in hay trình ký: bộ phận kỹ thuật bổ sung mẫu báo cáo cho ứng dụng.",
    "other": "Phần này nằm ngoài mô hình dữ liệu; bộ phận kỹ thuật bổ sung sau khi cài.",
}

AFTER_REPAIR = "sau một lượt sửa"
NO_TIME = "vì không còn thời gian cho lượt sửa"
NOT_THE_NEED = "Lỗi nằm ở bản nháp trợ lý viết, không phải ở nhu cầu."


def repair_failed(cause: str) -> str:
    return f"vì lượt sửa hỏng ({cause.rstrip('.')})"


def comparable(text: str) -> str:
    # Mô hình hiếm khi chép đúng từng byte: dạng Unicode khác (dấu tổ hợp hay dựng sẵn), hoa thường, khoảng
    # trắng, ngoặc kép và dấu câu ở hai đầu. So sau khi bỏ những khác biệt đó, không bỏ chữ nào ở giữa.
    folded = " ".join(unicodedata.normalize("NFC", text).casefold().split())
    return folded.strip(" \"'“”‘’.,;:!?")


def concerns(raw: list[dict], need: str) -> list[DraftConcern]:
    """Nhận xét của mô hình về nhu cầu, chỉ giữ nhận xét có đủ đoạn chép đúng từ nhu cầu."""
    said = comparable(need)
    kept: list[DraftConcern] = []
    seen = set()
    for concern in raw:
        if len(kept) == MAX_CONCERNS:
            break
        quotes = _quotes(concern["quotes"], said)
        # Lượt đầu và lượt sửa hay nêu lại cùng một chỗ: cùng loại, cùng các đoạn thì chỉ giữ lần đầu.
        key = (concern["kind"], frozenset(comparable(q) for q in quotes))
        if len(quotes) >= QUOTES_NEEDED[concern["kind"]] and key not in seen:
            seen.add(key)
            kept.append(
                DraftConcern(kind=concern["kind"], quotes=quotes, explanation=concern["explanation"].strip())
            )
    return kept


def _in_need(heard: str, said: str) -> bool:
    return bool(heard) and heard in said


def _quotes(quotes: list[str], said: str) -> list[str]:
    # Cùng một đoạn chép hai lần (khác hoa thường, dấu câu) không phải hai đoạn mâu thuẫn nhau.
    kept, seen = [], set()
    for quote in quotes:
        heard = comparable(quote)
        if _in_need(heard, said) and heard not in seen:
            seen.add(heard)
            kept.append(quote.strip())
    return kept


def refused(found: list[DraftConcern]) -> str:
    if found:
        return (
            "Trợ lý không soạn bản nháp vì thấy nhu cầu chưa rõ hay mâu thuẫn ở các đoạn nêu trong "
            "`concerns`; viết rõ các đoạn đó rồi gửi lại."
        )
    # Không có đoạn nào làm bằng chứng: câu chỉ nói điều mô hình đã nhận định, đúng cả khi nhu cầu ngoài phạm
    # vi (một bài thơ) lẫn khi mô hình từ chối nhầm, và không kết luận nhu cầu sai.
    return (
        "Trợ lý không soạn bản nháp: theo nhận định chưa kiểm của trợ lý, nhu cầu này không có dữ liệu nào "
        "cần lưu trong một ứng dụng. Nếu nhu cầu thật ra có dữ liệu cần lưu thì trợ lý đã nhầm, không phải "
        "nhu cầu sai."
    )


def invalid(why: str) -> str:
    return (
        f"Trợ lý viết model.yaml còn lỗi và chưa sửa được {why}, nên bộ sinh chưa nhận tệp này; xem các lỗi "
        f"và sửa tay trước khi chạy make model-gen. {NOT_THE_NEED}"
    )


def gaps(raw: list[dict], need: str) -> list[DraftGap]:
    """Phần nhu cầu mà model.yaml không có, mỗi loại một phần, kèm các đoạn nhu cầu nói phần đó. Đoạn không có
    trong nhu cầu thì bỏ đoạn, giữ phần: đoạn trích sai không làm phần đó bớt thiếu."""
    said = comparable(need)
    quotes: dict[str, list[str]] = {}
    for gap in raw:
        found = quotes.setdefault(gap["kind"], [])
        found += [q for q in _quotes([gap["quote"]], said) if comparable(q) not in map(comparable, found)]
    return [DraftGap(kind=kind, quotes=found, explanation=GAPS[kind]) for kind, found in quotes.items()]
