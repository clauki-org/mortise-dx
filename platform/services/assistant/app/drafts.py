# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bản nháp gói (ADR 0071, ADR 0115): quản trị đơn vị gõ nhu cầu; mô hình soạn một model.yaml (mô hình dữ liệu
# khai báo, ADR 0088) từ tài liệu nền tảng, schema và một mẫu (draft_prompt.py); bản nháp được kiểm như `make
# model-gen` kiểm (draft_model.py); có lỗi thì mô hình được sửa một lần theo đúng lỗi đó; còn lỗi thì trả bản
# nháp cuối kèm lỗi và câu giải thích do dịch vụ viết (draft_report.py). Phần nhu cầu mà model.yaml không diễn
# đạt được (bản đồ, quy trình duyệt...) đi vào `to_write`. Dịch vụ chỉ trả bản nháp, không ghi vào apps/:
# người viết gói chép tệp vào apps/<gói>/model.yaml, chạy make model-gen rồi make app-install. draft_routes.py
# ghi nhật ký mỗi lần soạn (draft_journal.py). Hai lời gọi mô hình chung một hạn (ASSISTANT_TIMEOUT_SECONDS)
# và giữ lượt sinh dùng chung với các đường khác của trợ lý.

import logging
import time
from dataclasses import dataclass

from . import draft_contracts, draft_icons, draft_model, draft_prompt, draft_reply, draft_report
from .config import settings
from .draft_schemas import DraftFile, DraftProblem, DraftRequest, PackageDraft
from .errors import Denied
from .model import TRUNCATED, Model, one_turn
from .retrieval import Caller

log = logging.getLogger("assistant.draft")

ADMIN_ROLE = "tenant_admin"
NOT_ADMIN = (
    "Chỉ quản trị đơn vị (vai trò tenant_admin) được soạn bản nháp gói: cấu hình hệ thống cần quản trị viên "
    "chấp nhận."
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
    """Một lượt mô hình viết: câu trả lời đã kiểm dạng và kết quả kiểm như make model-gen."""

    reply: dict
    checked: draft_model.Checked

    @property
    def declined(self) -> bool:
        return not self.reply["answerable"]


def draft(caller: Caller, request: DraftRequest, model: Model, progress: Progress) -> PackageDraft:
    if ADMIN_ROLE not in caller.roles:
        raise Denied(403, NOT_ADMIN)
    need = conversation(request.earlier, need_text(request.need))
    contracts = draft_contracts.load()
    icons = draft_icons.free(contracts, draft_icons.used(caller))
    with one_turn():
        return _write(model, contracts, need, progress, icons)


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


def _write(
    model: Model, contracts: draft_contracts.Contracts, need: str, progress: Progress, icons: list[str]
) -> PackageDraft:
    deadline = clock() + settings.timeout_seconds
    messages = draft_prompt.messages(contracts, need, icons)
    content = _chat(model, messages, settings.timeout_seconds)
    first = _take(content, contracts, progress, icons)
    if first.declined or not first.checked.problems:
        return _answer(first, model, need, 1)
    remaining = deadline - clock()
    if remaining <= 0:
        return _answer(first, model, need, 1, draft_report.NO_TIME)
    try:
        content = _chat(model, draft_prompt.repair(messages, content, first.checked.problems), remaining)
        second = _take(content, contracts, progress, icons)
    except Denied as error:
        # Lượt đầu đã có bản nháp đã kiểm: lượt sửa hỏng vì bất cứ lý do gì (hết hạn chung, bị cắt vì hết
        # token, trả sai dạng, API lỗi) thì người gọi nhận bản nháp đó kèm lỗi và nguyên nhân, thay vì một lỗi
        # không có gì để sửa tay. Lượt sửa có prompt dài hơn lượt đầu nên dễ bị cắt hơn.
        log.warning("Lượt sửa bản nháp gói hỏng: %s %s", error.status, error.reason)
        why = draft_report.NO_TIME if error.status == 504 else draft_report.repair_failed(error.reason)
        return _answer(first, model, need, 1, why)
    # Lượt sửa nói không soạn được thì trả bản nháp lượt đầu: dù còn lỗi, nó vẫn có ích hơn lời từ chối.
    # Nhận xét về nhu cầu lấy từ cả hai lượt: lượt sửa chỉ được nhắc lỗi của bước kiểm, hay bỏ mất nhận xét
    # đúng của lượt đầu.
    raised = first.reply["concerns"] + second.reply["concerns"]
    gaps = first.reply["to_write"] + second.reply["to_write"]
    chosen = first if second.declined else second
    return _answer(chosen, model, need, 2, draft_report.AFTER_REPAIR, raised, gaps)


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


def _take(
    content: str | None, contracts: draft_contracts.Contracts, progress: Progress, icons: list[str]
) -> _Turn:
    reply = draft_prompt.parse(content)
    progress.attempts = (progress.attempts or 0) + 1
    # Biểu tượng gói khác đã dùng thì đổi trước khi kiểm, để tệp trả về là tệp đã kiểm.
    if reply["answerable"]:
        reply["model"] = draft_icons.choose(reply["model"], icons)
    checked = draft_model.check(reply["model"], contracts) if reply["answerable"] else draft_model.Checked()
    log.info("Bản nháp gói: %s lỗi", len(checked.problems))
    return _Turn(reply, checked)


def _answer(
    turn: _Turn,
    model: Model,
    need: str,
    attempts: int,
    why: str = "",
    raised: list[dict] | None = None,
    gaps: list[dict] | None = None,
) -> PackageDraft:
    """Bản nháp trả cho người gọi; `why` nói vì sao lượt cuối còn lỗi mà không sửa tiếp, `raised` và `gaps` là
    nhận xét về nhu cầu và phần ngoài model.yaml của mọi lượt (mặc định: của chính lượt đó). Lượt sửa chỉ được
    nhắc lỗi của bước kiểm, hay bỏ mất phần ngoài model.yaml mà lượt đầu đã nêu đúng."""
    concerns = draft_report.concerns(turn.reply["concerns"] if raised is None else raised, need)
    reply = draft_reply.clean(turn.reply.get("reply"))
    answer = {"model": model.info, "attempts": attempts, "concerns": concerns}
    if turn.declined:
        empty = {"package": None, "files": [], "problems": [], "to_write": []}
        return PackageDraft(
            outcome="refused", reason=draft_report.refused(concerns), reply=reply, **empty, **answer
        )
    checked = turn.checked
    drafted = not checked.problems
    return PackageDraft(
        outcome="drafted" if drafted else "invalid",
        reason=None if drafted else draft_report.invalid(why),
        package=checked.package,
        files=[
            DraftFile(
                path=draft_model.PATH, content=draft_model.document(turn.reply["model"], checked.package)
            )
        ],
        problems=[DraftProblem(path=draft_model.PATH, message=problem) for problem in checked.problems],
        to_write=draft_report.gaps(turn.reply["to_write"] if gaps is None else gaps, need),
        # Mô hình viết lời trước bước kiểm: khi bản nháp còn lỗi, lời đó có thể nói đã xong, nên chỉ giữ khi
        # qua.
        reply=reply if drafted else None,
        **answer,
    )
