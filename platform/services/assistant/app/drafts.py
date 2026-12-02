# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bản nháp cấu hình gói (ADR 0071): quản trị đơn vị gõ nhu cầu; mô hình soạn app.yaml và cấu hình của từng mục
# menu, khối từ tài liệu nền tảng, bản mô tả và ví dụ trong contracts/ (draft_prompt.py); bản nháp được kiểm
# theo luật của bộ kiểm gói (draft_check.py); có lỗi thì mô hình được sửa một lần theo đúng lỗi đó; còn lỗi
# thì phần lỗi được tách ra, phần qua bước kiểm vẫn trả về (draft_trim.py), kèm câu giải thích do dịch vụ viết
# (draft_report.py). Dịch vụ chỉ trả bản nháp, không ghi vào apps/: cấu hình hệ thống do quản trị viên tự xem
# rồi tự cài (`make app-install`). draft_routes.py ghi nhật ký mỗi lần soạn (draft_journal.py). Hai lời gọi
# mô hình chung một hạn (ASSISTANT_TIMEOUT_SECONDS) và giữ lượt sinh dùng chung với các đường khác của trợ lý.

import logging
import time
from dataclasses import dataclass, field

from . import draft_check, draft_contracts, draft_prompt, draft_reply, draft_report, draft_trim
from .config import settings
from .draft_schemas import DraftFile, DraftProblem, DraftRequest, DraftSetAside, PackageDraft
from .errors import Denied
from .model import TRUNCATED, Model, one_turn
from .retrieval import Caller

log = logging.getLogger("assistant.draft")

ADMIN_ROLE = "tenant_admin"
NOT_ADMIN = (
    "Chỉ quản trị đơn vị (vai trò tenant_admin) được soạn bản nháp cấu hình gói: cấu hình hệ thống cần quản "
    "trị viên chấp nhận."
)
# Bản nháp có trần token sinh riêng: lời báo chung của model.py chỉ tới ASSISTANT_NUM_PREDICT, sửa số đó không
# giúp gì.
DRAFT_TRUNCATED = (
    "Mô hình dừng giữa chừng vì hết số token được sinh cho bản nháp; người vận hành tăng "
    "ASSISTANT_DRAFT_NUM_PREDICT (và ASSISTANT_DRAFT_NUM_CTX với Ollama) trong compose.yaml rồi chạy make up."
)
# Đồng hồ đặt tên riêng để kiểm thử hạn chung mà không phải chờ thật.
clock = time.monotonic


@dataclass
class Progress:
    """Phần đã có trước khi một lỗi chặn trả lời: dòng nhật ký của lần lỗi vẫn ghi số lượt mô hình đã trả."""

    attempts: int | None = None


@dataclass(frozen=True)
class _Turn:
    """Một lượt mô hình viết: câu trả lời đã kiểm dạng và kết quả kiểm theo hợp đồng."""

    reply: dict
    checked: draft_check.Checked

    @property
    def declined(self) -> bool:
        return not self.reply["answerable"]


def draft(caller: Caller, request: DraftRequest, model: Model, progress: Progress) -> PackageDraft:
    if ADMIN_ROLE not in caller.roles:
        raise Denied(403, NOT_ADMIN)
    need = conversation(request.earlier, need_text(request.need))
    contracts = draft_contracts.load()
    with one_turn():
        return _write(model, contracts, need, progress)


def need_text(need: str) -> str:
    text = need.strip()
    if not text:
        raise Denied(400, "Mô tả nhu cầu trống.")
    limit = settings.draft_max_message_chars
    if len(text) > limit:
        raise Denied(400, f"Tin nhắn dài quá {limit} ký tự; viết ngắn hơn hay chia thành nhiều tin.")
    return text


def conversation(earlier: list[str], latest: str) -> str:
    """Nhu cầu gửi mô hình: các tin trước còn vừa ngân sách, cũ trước, rồi tin vừa gửi, cách nhau một dòng
    trống như lời dặn của draft_reply.py. Tin cũ nhất bị bỏ trước: tin gần đây là điều người dùng đang sửa."""
    kept: list[str] = []
    budget = settings.draft_max_earlier_chars
    for text in reversed([message.strip() for message in earlier if message.strip()]):
        if len(text) > budget:
            break
        kept.insert(0, text)
        budget -= len(text)
    return "\n\n".join([*kept, latest])


def _write(model: Model, contracts: draft_contracts.Contracts, need: str, progress: Progress) -> PackageDraft:
    deadline = clock() + settings.timeout_seconds
    messages = draft_prompt.messages(contracts, need)
    content = _chat(model, messages, settings.timeout_seconds)
    first = _take(content, contracts, progress)
    if first.declined or not first.checked.problems:
        return _answer(first, contracts, model, need, 1)
    remaining = deadline - clock()
    if remaining <= 0:
        return _answer(first, contracts, model, need, 1, draft_report.NO_TIME)
    problems = [f"{p.path}: {p.message}" for p in first.checked.problems]
    try:
        content = _chat(model, draft_prompt.repair(messages, content, problems), remaining)
        second = _take(content, contracts, progress)
    except Denied as error:
        # Lượt đầu đã có bản nháp đã kiểm: lượt sửa hỏng vì bất cứ lý do gì (hết hạn chung, bị cắt vì hết
        # token, trả sai dạng, API lỗi) thì người gọi nhận bản nháp đó kèm lỗi và nguyên nhân, thay vì một lỗi
        # không có gì để sửa tay. Lượt sửa có prompt dài hơn lượt đầu nên dễ bị cắt hơn.
        log.warning("Lượt sửa bản nháp cấu hình gói hỏng: %s %s", error.status, error.reason)
        why = draft_report.NO_TIME if error.status == 504 else draft_report.repair_failed(error.reason)
        return _answer(first, contracts, model, need, 1, why)
    # Lượt sửa nói không soạn được thì trả bản nháp lượt đầu: dù còn lỗi, nó vẫn có ích hơn lời từ chối.
    # Nhận xét về nhu cầu lấy từ cả hai lượt: lượt sửa chỉ được nhắc lỗi của bước kiểm, hay bỏ mất nhận xét
    # đúng của lượt đầu.
    raised = first.reply["concerns"] + second.reply["concerns"]
    chosen = first if second.declined else second
    return _answer(chosen, contracts, model, need, 2, draft_report.AFTER_REPAIR, raised)


def _chat(model: Model, messages: list[dict], timeout: float) -> str | None:
    try:
        return model.chat(
            messages,
            draft_prompt.DRAFT_SCHEMA,
            "package_draft",
            timeout,
            settings.draft_num_predict,
            settings.draft_num_ctx,
        )
    except Denied as error:
        if error.reason == TRUNCATED:
            raise Denied(502, DRAFT_TRUNCATED) from error
        raise


def _take(content: str | None, contracts: draft_contracts.Contracts, progress: Progress) -> _Turn:
    reply = draft_prompt.parse(content)
    progress.attempts = (progress.attempts or 0) + 1
    files = [(f["path"], f["content"]) for f in reply["files"]]
    checked = draft_check.check(files, contracts) if reply["answerable"] else draft_check.Checked()
    log.info("Bản nháp cấu hình gói: %s tệp, %s lỗi", len(files), len(checked.problems))
    return _Turn(reply, checked)


def _answer(
    turn: _Turn,
    contracts: draft_contracts.Contracts,
    model: Model,
    need: str,
    attempts: int,
    why: str = "",
    raised: list[dict] | None = None,
) -> PackageDraft:
    """Bản nháp trả cho người gọi; `why` nói vì sao lượt cuối còn lỗi mà không sửa tiếp, `raised` là nhận xét
    về nhu cầu của mọi lượt (mặc định: của chính lượt đó)."""
    concerns = draft_report.concerns(turn.reply["concerns"] if raised is None else raised, need)
    reply = draft_reply.clean(turn.reply.get("reply"))
    answer = {"model": model.info, "attempts": attempts, "concerns": concerns}
    if turn.declined:
        empty = {"files": [], "problems": [], "to_write": [], "choices": [], "set_aside": []}
        reason = draft_report.refused(concerns)
        return PackageDraft(outcome="refused", reason=reason, reply=reply, **empty, **answer)
    result = _outcome(turn, contracts, why)
    checked = result.checked
    return PackageDraft(
        outcome=result.outcome,
        reason=result.reason,
        files=[
            DraftFile(
                path=path,
                component=checked.components.get(path),
                item=checked.owners.get(path),
                content=text,
            )
            for path, text in result.files
        ],
        problems=[DraftProblem(path=p.path, message=p.message) for p in result.problems],
        to_write=[DraftProblem(path=p.path, message=p.message) for p in checked.to_write],
        choices=draft_report.choices(turn.reply["choices"], checked.items, contracts, need),
        set_aside=result.set_aside,
        # Mô hình viết lời trước bước kiểm: khi một phần bị tách ra hay còn lỗi, lời đó có thể kể màn hình
        # không còn trong bản nháp hay nói đã xong, nên chỉ giữ khi mọi tệp qua bước kiểm.
        reply=reply if result.outcome == "drafted" else None,
        **answer,
    )


@dataclass(frozen=True)
class _Outcome:
    outcome: str
    reason: str | None
    files: list[tuple[str, str]]
    checked: draft_check.Checked
    problems: list[draft_check.Problem]
    set_aside: list[DraftSetAside] = field(default_factory=list)


def _outcome(turn: _Turn, contracts: draft_contracts.Contracts, why: str) -> _Outcome:
    files = [(f["path"], f["content"]) for f in turn.reply["files"]]
    checked = turn.checked
    if not checked.problems:
        return _Outcome("drafted", None, files, checked, [])
    trimmed = draft_trim.trim(files, checked, contracts)
    if trimmed is None:
        return _Outcome("invalid", draft_report.invalid(why), files, checked, checked.problems)
    set_aside = [_set_aside(part) for part in trimmed.set_aside]
    if trimmed.nothing_left:
        reason = draft_report.none_usable(trimmed.total, why)
        return _Outcome("invalid", reason, files, checked, checked.problems, set_aside)
    items = sum(1 for part in trimmed.set_aside if part.item is not None)
    reason = draft_report.partial(trimmed.total, items, len(trimmed.set_aside) - items, why)
    return _Outcome("partial", reason, trimmed.files, trimmed.checked, trimmed.problems, set_aside)


def _set_aside(part: draft_trim.SetAside) -> DraftSetAside:
    files = [
        DraftFile(path=path, component=part.component, item=part.item, content=text)
        for path, text in part.files
    ]
    return DraftSetAside(item=part.item, component=part.component, files=files, reasons=part.reasons)
