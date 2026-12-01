# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Một lần chạy kho lạnh và vòng lặp theo lịch (ADR 0087). Một lần chạy làm ba việc theo thứ tự: nhật ký cũ hơn
# COLD_AUDIT_DAYS (ADR 0014), từng nguồn dữ liệu nghiệp vụ đã đóng trong core.cold_sources, số đo thiết bị cũ
# hơn COLD_READINGS_DAYS của từng tenant; sau đó dựng lại bảng tổng hợp của kho dữ liệu (ADR 0095). Một nguồn
# lỗi không chặn các nguồn khác; mỗi lần chạy để lại một dòng core.cold_runs với giờ bắt đầu, giờ kết thúc, số
# dòng và kết quả kiểm của từng nguồn.
#
# Dịch vụ cold-scheduler (compose.yaml) chạy `schedule`: ngủ tới giờ COLD_SCHEDULE_AT (UTC) rồi chạy một lần,
# mỗi lần một kết nối CSDL mới. Kết nối phải đóng sau mỗi lần: archive() giữ khóa advisory tới hết phiên,
# phiên sống mãi thì `make archive` chạy tay bị chặn mãi.

import json
import logging
import re
import time
from datetime import UTC, datetime, timedelta

import duckdb
import pg8000

from . import closed, lake, readings, stores
from .archive import Busy, archive
from .archive import Mismatch as ChainMismatch
from .config import Settings
from .manifest import Mismatch

log = logging.getLogger("cold-archive")

# Lỗi của một nguồn được ghi vào báo cáo rồi chạy tiếp nguồn sau; lỗi khác (lập trình) thì dừng cả lần chạy.
SOURCE_ERRORS = (
    Mismatch,
    ChainMismatch,
    Busy,
    readings.ScorpioError,
    lake.LakeError,
    duckdb.Error,
    pg8000.exceptions.DatabaseError,
    ValueError,
)


def next_slot(now: datetime, at: str) -> datetime:
    """Lần tới đồng hồ UTC chỉ giờ `HH:MM`, sau thời điểm now."""
    found = re.fullmatch(r"([01][0-9]|2[0-3]):([0-5][0-9])", at)
    if not found:
        raise SystemExit(
            f"COLD_SCHEDULE_AT phải có dạng HH:MM (giờ UTC) hay off, nhận: {at}; sửa trong .env."
        )
    slot = now.replace(hour=int(found[1]), minute=int(found[2]), second=0, microsecond=0)
    return slot if slot > now else slot + timedelta(days=1)


def guarded(report: list[dict], label: str, step) -> None:
    try:
        report.append(step())
    except SOURCE_ERRORS as error:
        report.append(
            {"source": label, "rows": 0, "deleted": 0, "verified": False, "error": str(error)[:500]}
        )


def audit_step(pg, duck, settings: Settings, before: datetime):
    def step() -> dict:
        count, _ = archive(pg, duck, settings.bucket, before)
        # Nhật ký chỉ được ghi nhận sau khi băm tính lại từ tệp khớp, rồi xóa trong cùng giao dịch (ADR 0014).
        return {"source": "audit_log", "rows": count, "deleted": count, "verified": True if count else None}

    return step


def passes(pg, duck, settings: Settings, now: datetime, days: dict[str, int | None]) -> list[dict]:
    report: list[dict] = []
    audit_days = settings.audit_days if days["audit"] is None else days["audit"]
    guarded(report, "audit_log", audit_step(pg, duck, settings, now - timedelta(days=audit_days)))
    for source in closed.sources(pg):
        after = source.after_days if days["closed"] is None else days["closed"]
        before = now - timedelta(days=after)
        guarded(
            report,
            source.label,
            lambda s=source, b=before: closed.export(pg, duck, settings.bucket, s, b, now),
        )
    readings_days = settings.readings_days if days["readings"] is None else days["readings"]
    upper = min(now - timedelta(days=readings_days), now - readings.HISTORY_LAG).replace(microsecond=0)
    for (tenant,) in pg.run("SELECT id FROM core.tenants ORDER BY id"):
        guarded(
            report,
            f"readings/{tenant}",
            lambda t=tenant: readings.export(pg, duck, settings, t, upper, now),
        )
    report += aggregates(pg, duck, settings, now)
    return report


def aggregates(pg, duck, settings: Settings, now: datetime) -> list[dict]:
    """Bảng tổng hợp (ADR 0095), dựng sau khi xuất để có cả dữ liệu vừa chuyển sang kho lạnh."""
    report: list[dict] = []
    for name in lake.AGGREGATES:
        guarded(report, f"lake.{name}", lambda n=name: lake.build(pg, duck, settings, n, now))
    return report


def run_once(
    settings: Settings, trigger: str, days: dict[str, int | None], only_lake: bool = False
) -> tuple[bool, list[dict]]:
    """Một lần chạy; only_lake chỉ dựng lại bảng tổng hợp, không xuất hay xóa gì (make lake-build)."""
    pg = stores.postgres(settings)
    try:
        # Hai lần chạy cùng lúc sẽ cùng đọc một mốc số đo và ghi hai tệp trùng nhau.
        if not pg.run("SELECT pg_try_advisory_lock(hashtext('core.cold_runs'))")[0][0]:
            raise Busy("đang có một lần chạy kho lạnh khác; chờ nó xong rồi chạy lại")
        stores.ensure_bucket(settings)
        duck = stores.duck(settings)
        run_id = pg.run("INSERT INTO core.cold_runs (trigger) VALUES (:t) RETURNING id", t=trigger)[0][0]
        now = datetime.now(UTC)
        report = aggregates(pg, duck, settings, now) if only_lake else passes(pg, duck, settings, now, days)
        ok = all(entry["verified"] is not False for entry in report)
        pg.run(
            "UPDATE core.cold_runs SET finished_at = now(), ok = :o, report = CAST(:r AS jsonb) "
            "WHERE id = :i",
            o=ok,
            r=json.dumps(report, ensure_ascii=False),
            i=run_id,
        )
        return ok, report
    finally:
        pg.close()


def schedule(settings: Settings) -> int:
    if settings.schedule_at == "off":
        log.warning("COLD_SCHEDULE_AT=off: không chạy kho lạnh theo lịch; dùng make cold-run khi cần.")
        return 0
    days = {"audit": None, "closed": None, "readings": None}
    while True:
        slot = next_slot(datetime.now(UTC), settings.schedule_at)
        log.info("lần chạy tới: %s", slot.isoformat())
        time.sleep(max(0.0, (slot - datetime.now(UTC)).total_seconds()))
        # Lỗi kết nối (SystemExit từ stores) hay khóa bận không được làm dừng dịch vụ: thử lại đêm sau.
        try:
            ok, report = run_once(settings, "schedule", days)
            log.info(
                "kho lạnh %s: %s", "khớp" if ok else "có nguồn lỗi", json.dumps(report, ensure_ascii=False)
            )
        except (SystemExit, Busy, pg8000.exceptions.InterfaceError, pg8000.exceptions.DatabaseError) as error:
            log.error("lần chạy kho lạnh không chạy được: %s", error)
