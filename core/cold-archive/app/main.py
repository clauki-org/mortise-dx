# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Công cụ kho lạnh của người vận hành (dịch vụ cold-archive, profile tools trong compose.yaml; ADR 0014):
#   archive --before <ngày hay thời điểm ISO>   xuất nhật ký cũ hơn mốc sang kho lạnh (make archive)
#   query "<SQL>"                               truy vấn bảng ảo audit_all, closed_all, readings_all bằng
#                                               DuckDB (make cold-query)
#   verify [--anchor <id>:<băm>]                kiểm băm mọi đoạn nhật ký và mọi tệp xuất (make cold-verify)
#   run [--audit-days N] [--closed-days N] [--readings-days N]
#                                               một lần chạy đủ ba nguồn, ghi core.cold_runs (make cold-run)
#   lake                                        chỉ dựng lại bảng tổng hợp (make lake-build, ADR 0095)
#   schedule                                    chạy mỗi đêm lúc COLD_SCHEDULE_AT (dịch vụ cold-scheduler)
# Công cụ này không có route qua cổng: nó chạy bằng tài khoản postgres và tệp kho lạnh chứa giá trị của mọi
# tenant. Đường đọc qua cổng là lake-api (app/api.py), một dịch vụ riêng với vai trò CSDL chỉ đọc.

import argparse
import json
import logging
import re
import sys
from datetime import UTC, datetime

import duckdb
import pg8000
from botocore.exceptions import BotoCoreError, ClientError

from . import config, query, query_more, run, stores
from .archive import Busy, Mismatch, archive
from .verify import verify


def cutoff(text: str) -> datetime:
    """`2026-11-01` là 0 giờ UTC ngày đó; thời điểm ISO phải có múi giờ."""
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as error:
        raise SystemExit(f"--before phải là ngày hay thời điểm ISO 8601, nhận: {text}") from error
    if moment.tzinfo is None:
        if len(text) > 10:
            raise SystemExit("--before có giờ thì phải có múi giờ, ví dụ 2026-11-01T00:00:00Z")
        moment = moment.replace(tzinfo=UTC)
    return moment


def anchor_of(text: str) -> tuple[int, bytes]:
    """`<id>:<sha256 hex>` như audit_head trong MANIFEST của bản sao lưu."""
    found = re.fullmatch(r"([0-9]+):([0-9a-f]{64})", text)
    if not found:
        raise SystemExit(f"--anchor phải có dạng <id>:<sha256 hex>, nhận: {text}")
    return int(found[1]), bytes.fromhex(found[2])


def scheduled(args: argparse.Namespace, settings: config.Settings) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    if args.command == "schedule":
        return run.schedule(settings)
    days = {name: getattr(args, name, None) for name in ("audit", "closed", "readings")}
    if any(value is not None and value < 0 for value in days.values()):
        raise SystemExit("Số ngày phải không âm.")
    try:
        ok, report = run.run_once(settings, "manual", days, only_lake=args.command == "lake")
    except Busy as error:
        raise SystemExit(f"Không chạy: {error}.") from error
    except (pg8000.exceptions.DatabaseError, pg8000.exceptions.InterfaceError) as error:
        raise SystemExit(f"PostgreSQL báo lỗi ({error}); kiểm tra `make ps`.") from error
    for entry in report:
        print(json.dumps(entry, ensure_ascii=False))
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(prog="cold-archive", description="Kho lạnh của nhật ký thay đổi")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("archive").add_argument("--before", required=True)
    commands.add_parser("query").add_argument("sql")
    commands.add_parser("verify").add_argument("--anchor")
    once = commands.add_parser("run")
    for name in ("audit", "closed", "readings"):
        once.add_argument(f"--{name}-days", type=int, dest=name)
    commands.add_parser("lake")
    commands.add_parser("schedule")
    args = parser.parse_args()

    settings = config.load()
    if args.command in ("run", "lake", "schedule"):
        return scheduled(args, settings)
    pg = stores.postgres(settings)
    duck = stores.duck(settings)
    if args.command == "archive":
        stores.ensure_bucket(settings)
        try:
            print(archive(pg, duck, settings.bucket, cutoff(args.before))[1])
        except (Mismatch, Busy) as error:
            raise SystemExit(f"Không ghi nhận đoạn: {error}.") from error
        except duckdb.Error as error:
            raise SystemExit(f"Không ghi hay đọc được tệp kho lạnh ({error}); kiểm tra seaweedfs.") from error
        except (pg8000.exceptions.DatabaseError, pg8000.exceptions.InterfaceError) as error:
            raise SystemExit(f"PostgreSQL báo lỗi ({error}); không có đoạn nào được ghi nhận.") from error
        except (BotoCoreError, ClientError) as error:
            raise SystemExit(f"SeaweedFS báo lỗi ({error}); kiểm tra `make ps`.") from error
        return 0
    if args.command == "verify":
        try:
            problems, summary = verify(
                pg, duck, settings.bucket, anchor_of(args.anchor) if args.anchor else None
            )
        except (pg8000.exceptions.DatabaseError, pg8000.exceptions.InterfaceError) as error:
            raise SystemExit(
                f"PostgreSQL báo lỗi khi kiểm kho lạnh ({error}); kiểm tra `make ps`."
            ) from error
        if problems:
            print("Kho lạnh không còn nguyên vẹn:", *problems, sep="\n", file=sys.stderr)
            return 1
        print(summary)
        return 0
    query.define(pg, duck, settings.bucket)
    query_more.define(pg, duck, settings, args.sql)
    print(query.run(duck, args.sql))
    return 0


if __name__ == "__main__":
    sys.exit(main())
