# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử luồng gửi (ADR 0085): gửi được thì ghi đã gửi, lỗi tạm thì hẹn lại với thời gian chờ tăng dần, hết
# lượt hay lỗi không thể sửa thì bỏ; người dùng đã tắt email trước lúc gửi thì không gửi; trình duyệt đã hủy
# đăng ký thì xóa đăng ký. Hàng đợi, SMTP và dịch vụ đẩy được thay bằng bản giả.

import pytest

from app import channel_store, deliver, mailer, webpush
from app.mailer import SendError


@pytest.fixture
def world(monkeypatch):
    state = {"marks": [], "sent": [], "dropped": [], "error": None}

    def send(*args):
        state["sent"].append(args)
        if state["error"]:
            raise state["error"]

    monkeypatch.setattr(
        channel_store, "mark", lambda i, outcome, error, wait: state["marks"].append((outcome, wait))
    )
    monkeypatch.setattr(channel_store, "drop_subscription", state["dropped"].append)
    monkeypatch.setattr(mailer, "configured", lambda: True)
    monkeypatch.setattr(mailer, "send", send)
    monkeypatch.setattr(webpush, "configured", lambda: True)
    monkeypatch.setattr(webpush, "send", lambda endpoint, p, a, body: send(endpoint))
    return state


def email(attempts=1, address="manager.a@demo.invalid", on=True):
    return (1, "email", attempts, "n-1", "Việc mới: Duyệt yêu cầu", address, on, None)


def push(attempts=1):
    return (2, "push", attempts, "n-1", "Việc mới", None, True, ["https://fcm.googleapis.com/x", "k", "a"])


def test_sent_mail_is_marked_sent(world):
    assert deliver.deliver_one(email()) == "sent"
    assert world["sent"][0][0]["To"] == "manager.a@demo.invalid"


def test_temporary_error_retries_with_growing_wait(world):
    world["error"] = SendError("máy chủ thư bận")
    deliver.deliver_one(email(attempts=1))
    deliver.deliver_one(email(attempts=3))
    assert world["marks"] == [("retry", deliver.BACKOFF[0]), ("retry", deliver.BACKOFF[2])]


def test_last_attempt_and_final_errors_are_dropped(world):
    world["error"] = SendError("máy chủ thư bận")
    assert deliver.deliver_one(email(attempts=len(deliver.BACKOFF) + 1)) == "dropped"
    world["error"] = SendError("địa chỉ bị từ chối", final=True)
    assert deliver.deliver_one(email()) == "dropped"


def test_mail_turned_off_before_sending_is_not_sent(world):
    assert deliver.deliver_one(email(on=False)) == "dropped"
    assert deliver.deliver_one(email(address=None)) == "dropped"
    assert world["sent"] == []


def test_expired_subscription_is_removed(world):
    world["error"] = SendError("410", final=True)
    assert deliver.deliver_one(push()) == "dropped"
    assert world["dropped"] == ["https://fcm.googleapis.com/x"]


def test_push_retries_on_service_error(world):
    world["error"] = SendError("503")
    assert deliver.deliver_one(push()) == "retry"
    assert world["dropped"] == []


def test_unexpected_error_counts_as_a_failed_attempt(world):
    world["error"] = KeyError("x")
    assert deliver.deliver_one(email()) == "retry"
