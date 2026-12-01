# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Route soạn bản nháp cấu hình gói (ADR 0071): nhận nhu cầu của quản trị đơn vị, trả bản nháp của drafts.py
# và ghi một dòng nhật ký (draft_journal.py) cho mọi lần soạn, kể cả lần lỗi phía máy chủ. main.py gắn router
# này vào ứng dụng.

import logging
import time

from fastapi import APIRouter

from . import draft_journal, drafts
from .deps import UNEXPECTED, CallerDep, ModelDep, elapsed_ms
from .draft_schemas import DraftRequest, PackageDraft
from .errors import Denied
from .runs import monitored
from .schemas import ErrorBody

router = APIRouter()
log = logging.getLogger("assistant")


@router.post(
    "/v1/assistant/package-drafts",
    response_model=PackageDraft,
    responses={code: {"model": ErrorBody} for code in (400, 401, 403, 500, 502, 503, 504)},
)
@monitored("drafts")
def package_drafts(request: DraftRequest, caller: CallerDep, chosen: ModelDep) -> PackageDraft:
    """Soạn bản nháp app.yaml và cấu hình các mục menu cho một nhu cầu; chỉ quản trị đơn vị (tenant_admin).

    Mô hình chỉ nhận nhu cầu, tài liệu nền tảng và bản mô tả, ví dụ của các thành phần trong contracts/,
    không nhận dữ liệu nào của đơn vị. Bản nháp được kiểm theo luật của bộ kiểm gói áp được cho nó; có lỗi
    thì mô hình sửa một lần. Không ghi gì vào apps/. Mô hình nói không soạn được thì `outcome` là `refused`;
    vẫn còn lỗi thì `partial` với phần đã qua bước kiểm, hay `invalid` khi không tách được phần nào (mã 200).
    Mỗi lần soạn được ghi nhật ký kèm nhu cầu, đường dẫn tệp, số lỗi, mô hình và số lượt, không kèm nội dung
    tệp.
    """
    started = time.monotonic()
    # Nhật ký ghi đúng chữ mô hình nhận, gồm cả các tin trước còn vừa ngân sách.
    need = drafts.conversation(request.earlier, request.need.strip())
    progress = drafts.Progress()
    try:
        answer = drafts.draft(caller, request, chosen, progress)
    except Denied as error:
        if error.status >= 500:
            draft_journal.record_draft(
                caller, need, elapsed_ms(started), None, error.reason, progress.attempts
            )
        raise
    except Exception as error:
        log.exception("Lỗi không lường trước khi soạn bản nháp cấu hình gói")
        draft_journal.record_draft(caller, need, elapsed_ms(started), None, UNEXPECTED, progress.attempts)
        raise Denied(500, UNEXPECTED) from error
    draft_journal.record_draft(caller, need, elapsed_ms(started), answer)
    return answer
