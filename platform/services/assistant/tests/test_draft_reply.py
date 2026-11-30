# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm bước lọc lời trả lời tự do của trợ lý soạn bản nháp cấu hình gói (app/draft_reply.py): lời
# thường giữ nguyên đoạn, ký hiệu markdown bị bỏ, câu có chữ kỹ thuật bị bỏ mà phần còn lại vẫn giữ, lời
# quá dài hay không còn câu nào thì giao diện tự nói.

from app import draft_reply

PLAIN = (
    "Mình hiểu bạn cần một danh sách thiết bị mà nhân viên thêm, trưởng nhóm duyệt.\n\n"
    "- Nhân viên thêm thiết bị mới.\n- Trưởng nhóm duyệt hay trả lại.\n\n"
    "Bạn muốn thêm thông tin nào cho mỗi thiết bị?"
)


def test_plain_reply_keeps_paragraphs_and_list_lines():
    assert draft_reply.clean(PLAIN) == PLAIN


def test_markup_and_extra_whitespace_are_removed():
    raw = "## Tóm tắt\n**Mình  hiểu** bạn cần   một danh sách.\n\n\n\nBạn muốn thêm gì?"
    assert draft_reply.clean(raw) == "Tóm tắt\nMình hiểu bạn cần một danh sách.\n\nBạn muốn thêm gì?"


def test_technical_sentences_are_dropped_and_the_rest_kept():
    raw = (
        "Mình đã soạn danh sách thiết bị. Bộ phận kỹ thuật cần viết quyền Hasura và tệp BPMN.\n\n"
        "- Nhân viên thêm thiết bị.\n- Cột status_code lưu trạng thái.\n\nBạn muốn thêm gì?"
    )
    expected = "Mình đã soạn danh sách thiết bị.\n\n- Nhân viên thêm thiết bị.\n\nBạn muốn thêm gì?"
    assert draft_reply.clean(raw) == expected


def test_lead_in_without_items_is_dropped():
    raw = "Mình đã soạn xong.\n\nCòn phải làm thêm:\n- Chạy make check-fast.\n- Viết tệp app.yaml."
    assert draft_reply.clean(raw) == "Mình đã soạn xong."


def test_reply_with_only_technical_sentences_is_dropped():
    assert draft_reply.clean("Tệp app.yaml đã có. Quy trình BPMN chưa có.") is None


def test_missing_empty_or_long_reply_is_dropped():
    assert draft_reply.clean(None) is None
    assert draft_reply.clean("   \n ") is None
    assert draft_reply.clean("Một câu dài. " * 400) is None
