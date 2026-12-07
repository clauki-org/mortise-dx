# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử lần quét thông báo (ADR 0073): hỏi Flowable với mốc lùi, lọc lại dòng cũ mà Flowable trả, không
# dựng lại sự việc đã ghi, giữ mốc khi ghi lỗi để lần sau thử lại, chỉ báo việc có hạn trong cửa sổ, lỗi của
# một phần không chặn phần khác. Flowable và notify.py được thay bằng bản giả.

from datetime import UTC, datetime, timedelta

import pytest

from app import flowable, notify, sweep
from app.policy import Denied

NOW = datetime(2026, 11, 28, 12, 0, tzinfo=UTC)


def at(minutes: float) -> str:
    return (NOW + timedelta(minutes=minutes)).isoformat(timespec="milliseconds")


@pytest.fixture
def world(monkeypatch):
    state = {"tasks": [], "ended": [], "due": [], "queries": [], "built": [], "saved": [], "fail": set()}

    def read_all(path, query, _action, _who, **_):
        state["queries"].append((path, query))
        if path == "/query/historic-process-instances":
            return state["ended"]
        return state["due"] if "dueBefore" in query else state["tasks"]

    def build(kind):
        def make(raw):
            state["built"].append((kind, raw["id"]))
            if raw["id"] in state["fail"]:
                raise Denied(503, "CSDL lỗi")
            return [{"key": f"{kind}:{raw['id']}"}]

        return make

    monkeypatch.setattr(flowable, "read_all", read_all)
    monkeypatch.setattr(notify, "new_task", build("task"))
    monkeypatch.setattr(notify, "ended_case", build("ended"))
    monkeypatch.setattr(notify, "due_task", build("due"))
    monkeypatch.setattr(notify, "save", lambda rows: state["saved"].extend(rows))
    return state


def test_first_sweep_looks_back_only_the_configured_window(world):
    sweep.Sweep(NOW).run(NOW)
    queries = dict((path + ("?due" if "dueBefore" in q else ""), q) for path, q in world["queries"])
    # Mặc định một giờ, lùi thêm hai phút.
    assert queries["/query/tasks"]["createdAfter"] == "2026-11-28T10:58:00.000Z"
    assert queries["/query/historic-process-instances"]["finishedAfter"] == "2026-11-28T10:58:00.000Z"
    assert queries["/query/tasks?due"]["dueAfter"] == "2026-11-28T12:00:00.000Z"


def test_new_tasks_are_built_once_and_old_rows_ignored(world):
    world["tasks"] = [{"id": "t1", "createTime": at(-1)}, {"id": "old", "createTime": at(-600)}]
    run = sweep.Sweep(NOW)
    run.run(NOW)
    run.run(NOW + timedelta(seconds=10))
    assert world["built"] == [("task", "t1")]
    assert run.tasks_since == NOW - timedelta(minutes=1)


def test_a_failed_task_keeps_the_mark_and_is_retried(world):
    world["tasks"] = [{"id": "t1", "createTime": at(-5)}, {"id": "t2", "createTime": at(-1)}]
    world["fail"] = {"t1"}
    run = sweep.Sweep(NOW)
    run.run(NOW)
    assert run.tasks_since == NOW - timedelta(minutes=5)
    world["fail"] = set()
    run.run(NOW)
    assert world["built"] == [("task", "t1"), ("task", "t2"), ("task", "t1")]
    assert run.tasks_since == NOW - timedelta(minutes=1)


def test_ended_cases_follow_the_end_time(world):
    world["ended"] = [{"id": "c1", "endTime": at(-2)}, {"id": "c0", "endTime": None}]
    sweep.Sweep(NOW).run(NOW)
    assert world["built"] == [("ended", "c1")]


def test_due_window_is_filtered_again_and_not_repeated(world):
    world["due"] = [
        {"id": "soon", "dueDate": at(60)},
        {"id": "late", "dueDate": at(60 * 48)},
        {"id": "past", "dueDate": at(-1)},
        {"id": "none", "dueDate": None},
    ]
    run = sweep.Sweep(NOW)
    run.run(NOW)
    run.run(NOW + timedelta(seconds=10))
    assert world["built"] == [("due", "soon")]


def test_short_deadline_is_not_due_soon_right_after_creation(world):
    # Bước P1D vừa tạo đã nằm trong cửa sổ một ngày: chưa báo, tới nửa thời hạn mới báo, và chỉ một lần.
    world["due"] = [{"id": "fresh", "createTime": at(-1), "dueDate": at(60 * 24 - 1)}]
    run = sweep.Sweep(NOW)
    run.run(NOW)
    assert world["built"] == []
    later = NOW + timedelta(hours=12)
    run.run(later)
    run.run(later + timedelta(seconds=10))
    assert world["built"] == [("due", "fresh")]


def test_long_deadline_is_due_soon_when_it_enters_the_window(world):
    world["due"] = [{"id": "old", "createTime": at(-60 * 24 * 9), "dueDate": at(60 * 23)}]
    sweep.Sweep(NOW).run(NOW)
    assert world["built"] == [("due", "old")]


def test_one_failing_query_does_not_stop_the_others(world, monkeypatch):
    original = flowable.read_all

    def broken(path, query, *args, **kwargs):
        if path == "/query/historic-process-instances":
            raise Denied(503, "Flowable lỗi")
        return original(path, query, *args, **kwargs)

    monkeypatch.setattr(flowable, "read_all", broken)
    world["tasks"] = [{"id": "t1", "createTime": at(-1)}]
    sweep.Sweep(NOW).run(NOW)
    assert world["built"] == [("task", "t1")]


def test_disabled_sweep_does_not_start():
    # conftest.py đặt NOTIFY_INTERVAL_SECONDS=0.
    assert sweep.start() is None
