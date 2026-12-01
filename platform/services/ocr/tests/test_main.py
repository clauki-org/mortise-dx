# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm một vòng của dịch vụ với kho giả: lỗi hạ tầng sau khi đã nhận tệp thì tệp được trả về hàng chờ để nhận
# lại sau ít phút, không phải đứng ở "đang nhận dạng" tới hết hạn của tệp làm dở.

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


def test_empty_queue_sleeps():
    assert main.cycle(Store(None), OPTIONS, "tesseract", 100) is False


def test_storage_failure_returns_the_file_to_the_queue():
    store = Store(JOB, read=unavailable)
    assert main.cycle(store, OPTIONS, "tesseract", 100) is False
    assert store.released == [JOB]


def test_release_failure_is_only_logged():
    store = Store(JOB, read=unavailable, release=worker.Unavailable("CSDL không trả lời"))
    assert main.cycle(store, OPTIONS, "tesseract", 100) is False
