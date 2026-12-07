# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Lần quét thông báo chạy nền trong workflow-api (ADR 0073). Task không chỉ sinh ra khi có người gọi API: hẹn
# giờ của BPMN (hết thời hạn công khai) đưa hồ sơ sang bước mới, và hạn của task tới gần mà không ai làm gì.
# Vì vậy mọi thông báo đi qua một đường: cứ NOTIFY_INTERVAL_SECONDS lại hỏi Flowable việc mới tạo, hồ sơ mới
# kết thúc và việc sắp quá hạn, rồi notify.py dựng dòng. Sau khi lập hồ sơ hay hoàn thành bước, main.py gọi
# wake() để quét ngay, nên người nhận không phải chờ hết chu kỳ. Hai lần quét trùng nhau (nhiều bản
# workflow-api, hay khởi động lại) không gửi trùng vì event_key duy nhất. Khởi động trong lifespan của
# main.py, không lúc import: `make contracts` và pytest nhập ứng dụng mà không có Flowable hay CSDL.

import logging
import threading
from datetime import UTC, datetime, timedelta

from . import flowable, notify
from .config import settings
from .policy import Denied

log = logging.getLogger("workflow-api.sweep")

# Lùi mốc thời gian chừng này mỗi lần hỏi: task ghi vào Flowable trong một giao dịch có thể hiện ra sau một
# task tạo muộn hơn. Thiếu phần lùi thì task đó rơi vào khoảng đã quét và không ai được báo.
OVERLAP = timedelta(minutes=2)


def _instant(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def _flowable_date(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.") + f"{value.microsecond // 1000:03d}Z"


class Sweep:
    def __init__(self, now: datetime):
        start = now - timedelta(seconds=settings.notify_lookback)
        self.tasks_since = start
        self.ended_since = start
        # Sự việc đã ghi xong trong khoảng lùi; không giữ thì mỗi lần quét lại hỏi Keycloak cho cùng task.
        self.done: dict[str, datetime] = {}
        # Việc sắp quá hạn đã báo, theo hạn; hạn qua rồi thì bỏ.
        self.due_done: dict[str, datetime] = {}

    def run(self, now: datetime) -> None:
        for name, step in (
            ("việc mới", self._tasks),
            ("hồ sơ kết thúc", self._ended),
            ("sắp quá hạn", self._due),
        ):
            try:
                step(now)
            except Denied as error:
                log.error("Quét thông báo (%s) lỗi: %s", name, error.reason)
        floor = min(self.tasks_since, self.ended_since) - 2 * OVERLAP
        self.done = {key: at for key, at in self.done.items() if at >= floor}
        self.due_done = {key: due for key, due in self.due_done.items() if due >= now}

    def _tasks(self, now: datetime) -> None:
        since = self.tasks_since - OVERLAP
        query = {"createdAfter": _flowable_date(since), "includeProcessVariables": True, "sort": "id"}
        found = flowable.read_all("/query/tasks", query, "đọc việc mới", "mọi tenant")
        self.tasks_since = self._each(found, "createTime", since, "task", notify.new_task, self.tasks_since)

    def _ended(self, now: datetime) -> None:
        since = self.ended_since - OVERLAP
        query = {
            "finished": True,
            "finishedAfter": _flowable_date(since),
            "includeProcessVariables": True,
            # Khóa sắp đã dùng với truy vấn này ở history.py; Flowable trả 400 với khóa sắp nó không nhận.
            "sort": "startTime",
        }
        found = flowable.read_all(
            "/query/historic-process-instances", query, "đọc hồ sơ kết thúc", "mọi tenant"
        )
        self.ended_since = self._each(found, "endTime", since, "ended", notify.ended_case, self.ended_since)

    def _due(self, now: datetime) -> None:
        until = now + timedelta(seconds=settings.notify_due_within)
        query = {
            "dueAfter": _flowable_date(now),
            "dueBefore": _flowable_date(until),
            "includeProcessVariables": True,
            "sort": "id",
        }
        found = flowable.read_all("/query/tasks", query, "đọc việc sắp quá hạn", "mọi tenant")
        # Flowable bỏ qua im lặng khóa lọc nó không biết (history.py): lọc lại theo hạn ở đây.
        for task in found:
            due = _instant(task.get("dueDate"))
            if due is None or not now <= due <= until:
                continue
            # Việc có thời hạn ngắn hơn cửa sổ (bước P1D với cửa sổ một ngày) nằm trong cửa sổ ngay lúc tạo;
            # báo luôn thì "Sắp đến hạn" đi cùng "Việc mới". Chỉ báo khi đã qua nửa thời hạn.
            created = _instant(task.get("createTime"))
            if created is not None and due - now > (due - created) / 2:
                continue
            key = f"{task['id']}:{task['dueDate']}"
            if key not in self.due_done and self._save(notify.due_task, task):
                self.due_done[key] = due

    def _each(
        self, found: list[dict], field: str, since: datetime, prefix: str, build, mark: datetime
    ) -> datetime:
        """Ghi thông báo cho từng dòng mới; trả mốc mới. Dòng lỗi giữ mốc lại để lần sau thử lại dòng đó."""
        latest, failed = mark, None
        for raw in found:
            at = _instant(raw.get(field))
            # Lọc lại theo thời điểm như _due.
            if at is None or at < since:
                continue
            key = f"{prefix}:{raw['id']}"
            if key in self.done:
                latest = max(latest, at)
                continue
            if self._save(build, raw):
                self.done[key] = at
                latest = max(latest, at)
            elif failed is None or at < failed:
                failed = at
        return min(latest, failed) if failed is not None else latest

    @staticmethod
    def _save(build, raw: dict) -> bool:
        try:
            notify.save(build(raw))
        except Denied as error:
            log.error("Không ghi được thông báo cho %s: %s", raw.get("id"), error.reason)
            return False
        return True


_wake = threading.Event()
_stop = threading.Event()


def wake() -> None:
    """Quét ngay thay vì chờ hết chu kỳ; gọi sau khi lập hồ sơ hay hoàn thành bước."""
    _wake.set()


def start() -> threading.Thread | None:
    if settings.notify_interval <= 0:
        log.warning("NOTIFY_INTERVAL_SECONDS là 0: không có thông báo trong ứng dụng")
        return None
    _stop.clear()
    thread = threading.Thread(target=_loop, name="notify-sweep", daemon=True)
    thread.start()
    return thread


def stop() -> None:
    _stop.set()
    _wake.set()


def _loop() -> None:
    sweep = Sweep(datetime.now(UTC))
    while not _stop.is_set():
        _wake.clear()
        try:
            sweep.run(datetime.now(UTC))
        # Lỗi lạ (dữ liệu Flowable khác dạng) không được làm chết luồng: thông báo ngừng hẳn tới khi khởi động
        # lại.
        except Exception:
            log.exception("Lần quét thông báo lỗi bất ngờ")
        _wake.wait(settings.notify_interval)
