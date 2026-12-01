# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Thân request và phản hồi của trang "Thiết kế quy trình" (ADR 0102). Bản thiết kế là
# design_model.ProcessDesign: trình duyệt gửi danh sách bước, không gửi XML. Đổi model thì chạy `make
# contracts`.

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .design_model import ProcessDesign


class ProcessSummary(BaseModel):
    key: str = Field(description="Khóa quy trình (id của <process>)")
    name: str
    version: int = Field(description="Phiên bản mới nhất ở tenant gốc của org")
    editable: bool = Field(description="Quy trình nằm trong tập con trình thiết kế sửa được")
    reason: str | None = Field(default=None, description="Vì sao chỉ xem được, khi editable là false")
    designed: bool = Field(description="Phiên bản đang dùng do trình thiết kế deploy, không phải bản của gói")


class ProcessDesigns(BaseModel):
    processes: list[ProcessSummary]


class DiagramNode(BaseModel):
    id: str
    kind: Literal["task", "wait", "end"]
    name: str


class DesignHistory(BaseModel):
    action: Literal["deploy", "restore"]
    actor: str
    from_version: int
    deployment: str
    tenants: list[str]
    failed: str | None = Field(
        default=None, description="Lỗi giữa chừng; tenants là các đơn vị đã nhận bản mới"
    )
    at: str


class ProcessDesignView(ProcessSummary):
    design: ProcessDesign | None = Field(default=None, description="Danh sách bước; trống khi chỉ xem được")
    nodes: list[DiagramNode] = Field(description="Bước người làm, bước chờ, kết thúc của bản đang dùng")
    roles: list[str] = Field(description="Vai trò chọn được cho bước người làm")
    history: list[DesignHistory]
    taken: list[str] = Field(description="Mã bước đã có khai báo, kể cả bước đã bỏ; bước mới không dùng lại")


class DesignSave(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(description="Phiên bản người thiết kế đã mở; khác bản mới nhất thì bị từ chối (409)")
    design: ProcessDesign


class DesignRestore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(description="Phiên bản người thiết kế đã mở")


class DesignDeployed(BaseModel):
    key: str
    version: int = Field(description="Phiên bản mới ở tenant gốc")
    tenants: list[str] = Field(description="Đơn vị đã nhận phiên bản mới")
    changed: bool = Field(description="false khi bản gửi lên giống hệt bản đang dùng, không deploy gì")
