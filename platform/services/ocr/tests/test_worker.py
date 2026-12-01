# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm cách xử lý một tệp bằng động cơ và kho giả: chỉ đưa ảnh và PDF thật cho động cơ (kiểu khai lúc tải lên
# do trình duyệt đặt), lỗi của tệp được ghi kèm lý do, chữ dài bị cắt có ghi chú.

from app import engine, worker

JOB = worker.Job("6f1c2b0e-0000-4000-8000-000000000001", "xa-a")
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 32


class Results:
    def __init__(self):
        self.calls = []

    def done(self, job, pages, engine_name, note):
        self.calls.append(("done", job, pages, engine_name, note))

    def finish(self, job, status, reason):
        self.calls.append((status, job, reason))


def run(data, recognize, limit=1000):
    results = Results()
    status = worker.process(JOB, lambda job: data, recognize, results, "tesseract 5.5.0 (vie)", limit)
    return status, results.calls


def never(data, found):
    raise AssertionError("không được gọi động cơ")


def test_kind_reads_magic_bytes_not_declared_type():
    assert engine.kind(b"%PDF-1.7\n") == "pdf"
    assert engine.kind(PNG) == "image"
    assert engine.kind(b"\xff\xd8\xff\xe0") == "image"
    assert engine.kind(b"II*\x00") == "image"
    assert engine.kind(b"RIFF\0\0\0\0WEBPVP8 ") == "image"
    assert engine.kind(b"<html><script>") is None


def test_file_that_is_not_an_image_is_skipped_without_engine():
    status, calls = run(b"MZ\x90\x00 not an image", never)
    assert status == "skipped"
    assert calls == [("skipped", JOB, "Nội dung tệp không phải ảnh hay PDF nhận dạng được.")]


def test_engine_failure_is_recorded_with_reason():
    def broken(data, found):
        raise engine.EngineError("Nhận dạng quá 120 giây nên dừng.")

    status, calls = run(PNG, broken)
    assert status == "failed"
    assert calls == [("failed", JOB, "Nhận dạng quá 120 giây nên dừng.")]


def test_blank_image_is_skipped():
    status, calls = run(PNG, lambda data, found: engine.Result(["  \n\f"]))
    assert status == "skipped"
    assert calls[0][2] == "Không thấy chữ nào trong tệp."


def test_text_is_tidied_and_saved_per_page():
    status, calls = run(b"%PDF-1.4", lambda data, found: engine.Result(["Trang một\ntiếp", "Trang hai"]))
    assert status == "done"
    assert calls == [("done", JOB, ["Trang một tiếp", "Trang hai"], "tesseract 5.5.0 (vie)", None)]


def test_truncation_is_noted():
    result = engine.Result(["a" * 8, "b" * 8], total_pages=40)
    status, calls = run(b"%PDF-1.4", lambda data, found: result, limit=10)
    assert status == "done"
    assert calls[0][2] == ["a" * 8, "bb"]
    assert (
        calls[0][4]
        == "Chỉ nhận dạng 2 trang đầu trên tổng 40 trang. Chữ dài quá 10 ký tự nên chỉ lưu phần đầu."
    )
