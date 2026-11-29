# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Lời trả cho người gửi nhu cầu của bản nháp cấu hình gói (ADR 0071): câu tiếng Việt do dịch vụ viết từ kết
# quả của bước kiểm, và nhận xét của mô hình về nhu cầu sau khi kiểm bằng chứng. Ai sai do dịch vụ quyết,
# không do mô hình: lỗi của bước kiểm là chữ mô hình viết sai (YAML, tệp, mục trỏ tới nhau), nhu cầu không gây
# ra được, nên lời trả luôn nói lỗi nằm ở bản nháp. Mô hình chỉ được nói nhu cầu chưa rõ hay mâu thuẫn khi
# chép đúng đoạn của nhu cầu; nhận xét không có đoạn nào khớp thì bị bỏ, để mô hình không đổ lỗi cho người
# dùng khi người dùng viết đúng. Lập luận chọn component cũng qua cùng cách so đoạn nhu cầu. drafts.py gọi các
# hàm này khi trả bản nháp.

import unicodedata

from .draft_contracts import Contracts
from .draft_schemas import DraftArgument, DraftChoice, DraftConcern

# Số đoạn nhu cầu tối thiểu của mỗi loại nhận xét: mâu thuẫn là giữa hai đoạn.
QUOTES_NEEDED = {"unclear": 1, "contradictory": 2}
MAX_CONCERNS = 3
# Lập luận đọc được trong một lần xem; mô hình trả nhiều hơn thì giữ các lập luận đầu.
MAX_ARGUMENTS = 3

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
        "Trợ lý không soạn bản nháp: theo nhận định chưa kiểm của trợ lý, nhu cầu này không phải dựng màn "
        "hình cho một gói, hay cần điều mà các component hiện có không làm được. Nếu nhu cầu thật ra là dựng "
        "màn hình bằng các component đó thì trợ lý đã nhầm, không phải nhu cầu sai."
    )


def partial(total: int, items_set_aside: int, files_set_aside: int, why: str) -> str:
    if items_set_aside == 0:
        return (
            f"Trợ lý viết thêm {files_set_aside} tệp không thuộc mục nào và chưa bỏ được {why}; các tệp đó "
            f"đã được tách ra, cả {total} mục qua bước kiểm và dùng được. {NOT_THE_NEED}"
        )
    return (
        f"Trợ lý viết sai {items_set_aside} trong {total} mục và chưa sửa được {why}. Các mục đó đã được "
        f"tách ra kèm lý do; {total - items_set_aside} mục còn lại qua bước kiểm và dùng được. {NOT_THE_NEED}"
    )


def none_usable(total: int, why: str) -> str:
    return (
        f"Trợ lý viết sai cả {total} mục và chưa sửa được {why}, nên chưa có phần nào dùng được; lý do của "
        f"từng mục nằm trong `set_aside`. {NOT_THE_NEED}"
    )


def invalid(why: str) -> str:
    return (
        f"Trợ lý viết sai phần chung của app.yaml và chưa sửa được {why}, nên không tách được phần dùng "
        f"được; xem các lỗi và sửa tay. {NOT_THE_NEED}"
    )


def choices(chosen: list[dict], items: dict[str, str], contracts: Contracts, need: str) -> list[DraftChoice]:
    """Lập luận chọn thành phần của từng mục: đoạn nhu cầu phải có trong nhu cầu, công dụng là câu chép từ bản
    mô tả theo mã mô hình chỉ ra; lập luận trượt một trong hai thì bị bỏ, vì phần đó là chữ mô hình bịa."""
    said = comparable(need)
    by_item: dict[str, DraftChoice] = {}
    for choice in chosen:
        item = choice["item"]
        component = items.get(item)
        if component is None or item in by_item:
            continue
        arguments = _arguments(choice["arguments"], contracts.components[component].lines, said)
        by_item[item] = DraftChoice(item=item, component=component, arguments=arguments)
    return list(by_item.values())


def _arguments(arguments: list[dict], lines: dict[str, str], said: str) -> list[DraftArgument]:
    kept: list[DraftArgument] = []
    for argument in arguments:
        if len(kept) == MAX_ARGUMENTS:
            break
        quote, code = argument["need"].strip(), argument["code"].strip().strip("[]")
        if code in lines and _in_need(comparable(quote), said):
            kept.append(DraftArgument(need=quote, capability=lines[code], why=argument["why"].strip()))
    return kept
