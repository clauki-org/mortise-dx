# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm một vòng của dịch vụ với kho giả: lỗi hạ tầng sau khi đã nhận tệp thì tệp được trả về hàng chờ để nhận
# lại sau ít phút, không phải đứng ở "đang nhận dạng" tới hết hạn của tệp làm dở; CSDL từ chối chính câu lệnh
# thì nghỉ lâu và ghi lỗi cho tệp, không thử lại mỗi vòng.

from app import engine, main, worker

JOB = worker.Job("6f1c2b0e-0000-4000-8000-000000000001", "xa-a")
OPTIONS = engine.Options("vie", 5, 1, 100)


class Store:
    def __init__(self, job, read=None, release=None):
        self.job, self._read, self._release, self.released = job, read, release, []

    def claim(self):
        return self.job

    def read(self, job):
        return self._read(job)

    def release(self, job):
        if self._release:
            raise self._release
        self.released.append(job)

    def done(self, job, pages, engine_name, note):
        raise AssertionError("không được ghi kết quả")

    def finish(self, job, status, reason):
        raise AssertionError("không được ghi kết quả")


def unavailable(job):
    raise worker.Unavailable("SeaweedFS không trả lời")


def test_empty_queue_sleeps_one_poll():
    assert main.cycle(Store(None), OPTIONS, "tesseract", 100, 5) == 5


def test_storage_failure_returns_the_file_to_the_queue():
    store = Store(JOB, read=unavailable)
    assert main.cycle(store, OPTIONS, "tesseract", 100, 5) == 5
    assert store.released == [JOB]


def test_release_failure_is_only_logged():
    store = Store(JOB, read=unavailable, release=worker.Unavailable("CSDL không trả lời"))
    assert main.cycle(store, OPTIONS, "tesseract", 100, 5) == 5


class RejectingStore(Store):
    def __init__(self, job):
        super().__init__(job)
        self.finished = []

    def claim(self):
        if self.job is None:
            raise worker.Rejected('syntax error at or near ":"')
        return self.job

    def read(self, job):
        raise worker.Rejected("permission denied for table file_texts")

    def finish(self, job, status, reason):
        self.finished.append((job, status))


def test_rejected_statement_backs_off_instead_of_retrying_each_poll():
    assert main.cycle(RejectingStore(None), OPTIONS, "tesseract", 100, 5) == main.REJECTED_BACKOFF_SECONDS
    assert main.REJECTED_BACKOFF_SECONDS >= 60


def test_rejected_after_claim_marks_the_file_failed():
    store = RejectingStore(JOB)
    assert main.cycle(store, OPTIONS, "tesseract", 100, 5) == main.REJECTED_BACKOFF_SECONDS
    assert store.finished == [(JOB, "failed")]
