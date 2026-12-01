# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Quy tắc của lake-api (ADR 0095), hàm thuần để kiểm thử đủ; api.py hỏi ở đây trước khi đọc tệp nào.
#
# Tenant luôn lấy từ token. Người gọi đọc bảng tổng hợp của đơn vị mình; `rollup_reader` đọc thêm bảng tổng
# hợp của các đơn vị con trực tiếp (core.tenants.parent_id, ADR 0016), không bao giờ đọc dòng gốc của chúng.
# Dòng gốc đã lưu trữ chỉ quản trị đơn vị (`tenant_admin`) đọc, và chỉ dòng của đơn vị mình.

import re
from dataclasses import dataclass
from datetime import date, timedelta

TENANT = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
# Nguồn dòng gốc: số đo của đơn vị, hay một nguồn dữ liệu đã đóng `closed:<gói>/<bảng>` (core.cold_sources).
SOURCE = re.compile(r"readings|closed:([a-z0-9-]+)/([a-z_][a-z0-9_]*)")
MAX_ROWS = 5000
MAX_PAGE_SIZE = 100
DEFAULT_DAYS = 365


@dataclass(frozen=True)
class Aggregate:
    name: str
    label: str
    period: str
    columns: tuple[tuple[str, str], ...]
    # Bảng chỉ quản trị đơn vị và đơn vị cấp trên đọc: số dòng nhật ký theo bảng không phải việc của mọi cán
    # bộ.
    admin_only: bool = False


# Cùng danh sách với app/lake.py và ràng buộc của core.lake_files; thêm cột là mở thêm dữ liệu cho đơn vị cấp
# trên.
AGGREGATES = {
    a.name: a
    for a in (
        Aggregate(
            "readings_daily",
            "Số đo thiết bị theo ngày",
            "day",
            (
                ("entity_id", "Thiết bị"),
                ("attribute", "Số đo"),
                ("n", "Số lần đo"),
                ("min", "Nhỏ nhất"),
                ("avg", "Trung bình"),
                ("max", "Lớn nhất"),
            ),
        ),
        Aggregate(
            "closed_monthly",
            "Bản ghi đã đóng theo tháng",
            "month",
            (("app", "Gói"), ("relation", "Nguồn"), ("n", "Số bản ghi")),
        ),
        Aggregate(
            "audit_daily",
            "Thay đổi dữ liệu theo ngày",
            "day",
            (("table_name", "Bảng"), ("op", "Thao tác"), ("n", "Số thay đổi")),
            admin_only=True,
        ),
    )
}


@dataclass(frozen=True)
class Caller:
    sub: str
    tenant: str
    roles: frozenset[str]

    @property
    def admin(self) -> bool:
        return "tenant_admin" in self.roles

    @property
    def rollup(self) -> bool:
        return "rollup_reader" in self.roles


class Denied(Exception):
    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status = status
        self.reason = reason


def aggregate_of(name: str) -> Aggregate:
    found = AGGREGATES.get(name)
    if found is None:
        raise Denied(404, f"Không có bảng tổng hợp {name}. Có: {', '.join(AGGREGATES)}.")
    return found


def readable(caller: Caller, aggregate: Aggregate, scope: str = "own") -> bool:
    """Bảng chỉ cho quản trị: đơn vị mình cần tenant_admin; đơn vị con đã cần rollup_reader ở units()."""
    if not aggregate.admin_only:
        return True
    return caller.rollup if scope == "children" else caller.admin


def units(caller: Caller, scope: str, children: list[str]) -> list[str]:
    """Tenant người gọi đọc được tổng hợp theo phạm vi; children là con trực tiếp trong core.tenants."""
    if scope == "own":
        return [caller.tenant]
    if scope != "children":
        raise Denied(400, "scope phải là own (đơn vị mình) hay children (các đơn vị con).")
    if not caller.rollup:
        raise Denied(403, "Chỉ tài khoản có vai trò rollup_reader đọc được số tổng hợp của đơn vị con.")
    return [tenant for tenant in children if TENANT.fullmatch(tenant)]


def period(start: date | None, end: date | None, today: date, grain: str) -> tuple[date, date]:
    """Khoảng ngày đã chuẩn hóa; bảng theo tháng lấy cả tháng chứa ngày đầu."""
    # Ngày trong bảng tổng hợp theo giờ địa phương (sớm hơn UTC tới 14 giờ): mặc định lấy tới ngày mai theo
    # UTC để số của hôm nay giờ địa phương không bị lọc mất vào buổi tối giờ UTC.
    end = end or today + timedelta(days=1)
    start = start or end - timedelta(days=DEFAULT_DAYS)
    if start > end:
        raise Denied(400, "from phải trước hay bằng to.")
    return (start.replace(day=1) if grain == "month" else start), end


def check_admin(caller: Caller) -> None:
    if not caller.admin:
        raise Denied(403, "Chỉ quản trị đơn vị đọc được dòng gốc đã lưu trữ.")


def source_of(text: str) -> tuple[str, str, str]:
    """('readings', '', '') hay ('closed', gói, bảng); sai dạng thì Denied(400)."""
    found = SOURCE.fullmatch(text)
    if not found:
        raise Denied(400, "source phải là readings hay closed:<gói>/<bảng>.")
    return ("closed", found[1], found[2]) if found[1] else ("readings", "", "")
