# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm câu SQL của hàng chờ mà không cần CSDL: mỗi lời gọi đi qua đúng bước đổi tham số `:tên` của
# pg8000.native, không còn tham số nào chưa đổi, không thiếu giá trị, không dùng tên mà Connection.run giữ cho
# mình (`types` từng làm `:types` lọt nguyên tới CSDL thành lỗi cú pháp). CSDL từ chối chính câu lệnh (lớp 42)
# thì báo Rejected, không phải Unavailable, để vòng lặp không thử lại mỗi vài giây.

import inspect
import re

import pg8000.native
import pytest
from pg8000.exceptions import DatabaseError
from pg8000.native import to_statement

from app import store as store_module
from app.config import Settings
from app.worker import Job, Rejected, Unavailable

SETTINGS = Settings(
    db_host="db.invalid",
    db_name="mortise",
    db_user="ocr",
    db_password="unused",  # noqa: S106
    s3_url="http://s3.invalid",
    s3_access_key="unused",
    s3_secret_key="unused",  # noqa: S106
    bucket="mortise-files",
    lang="vie",
    poll_seconds=5,
    timeout=120,
    max_pages=20,
    max_chars=1000,
    dpi=300,
    max_attempts=3,
    heartbeat="/tmp/unused",  # noqa: S108
)
JOB = Job("6f1c2b0e-0000-4000-8000-000000000001", "xa-a")
# Đối số có tên của Connection.run ngoài **params.
RESERVED = set(inspect.signature(pg8000.native.Connection.run).parameters) - {"self", "sql", "params"}


@pytest.fixture
def calls(monkeypatch) -> list[tuple[str, dict]]:
    seen: list[tuple[str, dict]] = []

    def run(self, sql, **params):
        seen.append((sql, params))
        return []

    monkeypatch.setattr(store_module.Store, "_run", run)
    return seen


def every_call(calls) -> list[tuple[str, dict]]:
    store = store_module.Store(SETTINGS)
    store.claim()
    store.release(JOB)
    store.done(JOB, ["Trang một"], "tesseract 5.5.0 (vie)", None)
    store.finish(JOB, "failed", "lý do")
    return calls


def test_every_statement_converts_with_matching_parameters(calls):
    found = every_call(calls)
    assert len(found) == 6
    for sql, params in found:
        assert not RESERVED & set(params), sql
        statement, make_vals = to_statement(sql)
        make_vals(params)
        # Sau khi đổi, dấu `:` chỉ còn trong phép ép kiểu `::`.
        assert not re.search(r"(?<!:):(?!:)", statement), statement
        named = set(re.findall(r"(?<!:):([a-z_]+)", sql))
        assert named == set(params), sql


class FakeConnection:
    def __init__(self, error):
        self.error = error

    def run(self, sql, **params):
        raise self.error

    def close(self):
        pass


@pytest.mark.parametrize(
    ("code", "expected"),
    [("42601", Rejected), ("42501", Rejected), ("57P01", Unavailable), ("40001", Unavailable)],
)
def test_statement_errors_are_classified(monkeypatch, code, expected):
    error = DatabaseError({"C": code, "M": "lỗi giả"})
    monkeypatch.setattr(pg8000.native, "Connection", lambda *args, **kwargs: FakeConnection(error))
    with pytest.raises(expected):
        store_module.Store(SETTINGS)._run("SELECT 1")
