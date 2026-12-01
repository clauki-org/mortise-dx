# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Dạng trả lời của lake-api, nguồn của contracts/lake-api.openapi.json (make contracts).

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ErrorBody(BaseModel):
    error: str = Field(description="Lý do, viết cho người dùng")


class Column(BaseModel):
    name: str
    label: str


class AggregateInfo(BaseModel):
    name: str = Field(description="readings_daily, closed_monthly hay audit_daily")
    label: str
    period: str = Field(description="Cột thời gian của bảng: day hay month")
    columns: list[Column] = Field(description="Cột số liệu, ngoài tenant_id và cột thời gian")


class Catalog(BaseModel):
    tenant: str = Field(description="Đơn vị của người gọi, từ token")
    children: list[str] = Field(
        description="Đơn vị con đọc được tổng hợp; rỗng nếu không có vai trò rollup_reader"
    )
    aggregates: list[AggregateInfo] = Field(description="Bảng tổng hợp người gọi đọc được")
    archive: bool = Field(description="Người gọi đọc được dòng gốc đã lưu trữ của đơn vị mình (tenant_admin)")


class LakeFile(BaseModel):
    tenant: str
    built_at: datetime
    sha256: str


class AggregateRows(BaseModel):
    name: str
    rows: list[dict[str, Any]] = Field(description="Mỗi dòng có tenant_id, cột thời gian và các cột của bảng")
    truncated: bool = Field(description="Đúng khi có hơn 5000 dòng; thu hẹp khoảng thời gian để xem đủ")
    files: list[LakeFile] = Field(description="Tệp tổng hợp đã đọc, mỗi đơn vị một tệp mới nhất")


class ArchiveSource(BaseModel):
    source: str = Field(description="readings hay closed:<gói>/<bảng>; truyền lại cho /v1/lake/archive/rows")
    files: int
    hidden: bool = Field(description="Bảng có dòng riêng (core.audit_concealed): không trả nội dung dòng")


class ArchiveFile(BaseModel):
    id: int
    object_key: str
    sha256: str = Field(description="SHA-256 của tệp ghi lúc lưu trữ (hex)")
    created_at: datetime


class ArchiveRow(BaseModel):
    key: str = Field(description="Khóa bản ghi, hay thiết bị và số đo")
    at: str = Field(description="Mốc đóng hay lúc đo (ISO 8601, UTC)")
    row: str | None = Field(description="Bản JSON của dòng như trong tệp; null khi nguồn bị giấu")
    row_hash: str
    row_ok: bool = Field(description="SHA-256 tính lại từ bản JSON khớp row_hash")
    file: str


class ArchiveRows(BaseModel):
    source: str
    page: int
    more: bool
    rows: list[ArchiveRow]
    files: list[ArchiveFile]


class FileCheck(BaseModel):
    id: int
    object_key: str
    sha256: str
    ok: bool
    problem: str | None
    checked_at: datetime
