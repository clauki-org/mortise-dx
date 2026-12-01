# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Hàng chờ và kết quả nhận dạng trong platform.file_texts (ADR 0092), bằng vai trò CSDL `ocr`: vai trò này chỉ
# đọc vài cột của core.files và đọc, thêm, sửa dòng của platform.file_texts. Hàng chờ là tệp đã quét sạch
# (core.files chỉ có dòng sau khi quét qua), kiểu khai là ảnh hay PDF, chưa có dòng kết quả; tenant và tên lấy
# từ chính dòng của tệp, không từ đâu khác. Nội dung tệp đọc từ SeaweedFS bằng khóa <tenant>/<id> như
# files-api.

import json
import logging

import boto3
import pg8000.native
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from pg8000.exceptions import DatabaseError, InterfaceError

from .config import Settings
from .engine import CONTENT_TYPES
from .worker import Job, Rejected, Unavailable

log = logging.getLogger("ocr.store")

# Tệp đang xử lý quá lâu: tiến trình trước đã dừng giữa chừng (khởi động lại, mất CSDL). Hết số lần thử thì
# báo lỗi để giao diện không hiện "đang nhận dạng" mãi.
_GIVE_UP = """
UPDATE platform.file_texts SET status = 'failed', updated_at = now(),
    reason = 'Đã thử ' || attempts || ' lần mà chưa xong; báo người vận hành xem log của dịch vụ ocr.'
WHERE status = 'working' AND updated_at < now() - make_interval(secs => :stale) AND attempts >= :attempts
"""
_RETRY = """
UPDATE platform.file_texts SET attempts = attempts + 1, updated_at = now()
WHERE file_id = (
    SELECT file_id FROM platform.file_texts
    WHERE status = 'working' AND updated_at < now() - make_interval(secs => :stale) AND attempts < :attempts
    ORDER BY updated_at LIMIT 1 FOR UPDATE SKIP LOCKED
)
RETURNING file_id::text, tenant_id
"""
# Kho tệp hay CSDL vừa lỗi thì chờ chừng này giây rồi mới nhận lại tệp; nhận lại ngay thì một lần mất kết nối
# ngắn dùng hết số lần thử.
RETRY_SECONDS = 60
# Tên tham số không được trùng đối số riêng của pg8000.native.Connection.run (`stream`, `types`): trùng thì
# pg8000 nhận giá trị cho mình, `:tên` còn nguyên trong câu và CSDL báo lỗi cú pháp. tests/test_store.py kiểm
# mọi câu. Tệp cũ nhất trước. ON CONFLICT: hai tiến trình cùng chọn một tệp thì chỉ một bên nhận.
_CLAIM = """
INSERT INTO platform.file_texts (file_id, tenant_id, name, status)
SELECT f.id, f.tenant_id, f.name, 'working' FROM core.files f
WHERE f.status = 'clean'
  AND f.content_type IN (SELECT jsonb_array_elements_text(CAST(:content_types AS jsonb)))
  AND NOT EXISTS (SELECT 1 FROM platform.file_texts t WHERE t.file_id = f.id)
ORDER BY f.created_at LIMIT 1
ON CONFLICT (file_id) DO NOTHING
RETURNING file_id::text, tenant_id
"""
_RELEASE = """
UPDATE platform.file_texts
SET updated_at = now() - make_interval(secs => :stale) + make_interval(secs => :retry)
WHERE file_id = CAST(:id AS uuid) AND status = 'working'
"""
_DONE = """
UPDATE platform.file_texts
SET status = 'done', pages = CAST(:pages AS jsonb), engine = :engine, reason = :note, updated_at = now()
WHERE file_id = CAST(:id AS uuid) AND status = 'working'
"""
_FINISH = """
UPDATE platform.file_texts SET status = :status, reason = :reason, updated_at = now()
WHERE file_id = CAST(:id AS uuid) AND status = 'working'
"""
# Mã SQLSTATE lớp 42: lỗi cú pháp, thiếu quyền, bảng hay cột không có. Lỗi của mã hay của bản cài, không tự
# hết.
_REJECTED_CLASS = "42"


class Store:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._s3 = boto3.client(
            "s3",
            endpoint_url=settings.s3_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            # SeaweedFS không quan tâm vùng nhưng chữ ký S3 cần một giá trị; path-style vì không có DNS cho
            # bucket.
            region_name="us-east-1",
            config=Config(
                s3={"addressing_style": "path"},
                connect_timeout=5,
                read_timeout=30,
                retries={"max_attempts": 2},
            ),
        )

    def _run(self, sql: str, **params) -> list[list]:
        try:
            connection = pg8000.native.Connection(
                self.settings.db_user,
                host=self.settings.db_host,
                database=self.settings.db_name,
                password=self.settings.db_password,
                timeout=10,
            )
        except (InterfaceError, DatabaseError) as error:
            raise Unavailable(f"không kết nối được CSDL: {error}") from error
        try:
            return connection.run(sql, **params)
        except DatabaseError as error:
            details = error.args[0] if error.args and isinstance(error.args[0], dict) else {}
            if str(details.get("C", "")).startswith(_REJECTED_CLASS):
                raise Rejected(f"CSDL từ chối câu lệnh ({details.get('C')}): {details.get('M')}") from error
            raise Unavailable(f"CSDL từ chối câu lệnh: {error}") from error
        except InterfaceError as error:
            raise Unavailable(f"mất kết nối CSDL: {error}") from error
        finally:
            connection.close()

    def _stale(self) -> float:
        # Quá hạn là gấp đôi thời gian chờ dài nhất của một tệp (mỗi trang một lần chạy động cơ), cộng một
        # phút cho việc đọc tệp, ghi kết quả.
        return 2 * self.settings.timeout * max(self.settings.max_pages, 1) + 60

    def claim(self) -> Job | None:
        """Tệp tiếp theo cần nhận dạng: tệp làm dở quá hạn trước, rồi tệp mới; None khi hàng chờ trống."""
        limits = {"stale": self._stale(), "attempts": self.settings.max_attempts}
        self._run(_GIVE_UP, **limits)
        rows = self._run(_RETRY, **limits) or self._run(_CLAIM, content_types=json.dumps(CONTENT_TYPES))
        return Job(rows[0][0], rows[0][1]) if rows else None

    def release(self, job: Job) -> None:
        """Trả tệp về hàng chờ sau lỗi hạ tầng đã bắt được.

        Tệp được nhận lại sau RETRY_SECONDS giây, không phải chờ hết hạn của tệp làm dở; mỗi lần nhận lại
        tính một lần thử."""
        self._run(
            _RELEASE,
            stale=self._stale(),
            retry=RETRY_SECONDS,
            id=job.file_id,
        )

    def read(self, job: Job) -> bytes:
        try:
            body = self._s3.get_object(Bucket=self.settings.bucket, Key=f"{job.tenant}/{job.file_id}")["Body"]
            return body.read()
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code", "")
            if code in {"NoSuchKey", "404"}:
                self.finish(job, "failed", "Nội dung tệp không còn trong kho lưu trữ; báo người vận hành.")
            raise Unavailable(f"không đọc được tệp {job.tenant}/{job.file_id}: {error}") from error
        except BotoCoreError as error:
            raise Unavailable(f"không đọc được tệp {job.tenant}/{job.file_id}: {error}") from error

    def done(self, job: Job, pages: list[str], engine_name: str, note: str | None) -> None:
        self._run(
            _DONE,
            pages=json.dumps(pages, ensure_ascii=False),
            engine=engine_name,
            note=note,
            id=job.file_id,
        )

    def finish(self, job: Job, status: str, reason: str) -> None:
        self._run(
            _FINISH,
            status=status,
            reason=reason,
            id=job.file_id,
        )
