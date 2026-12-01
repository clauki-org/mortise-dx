# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Dữ liệu dùng chung cho kiểm thử hỏi dữ liệu theo ý định (ADR 0084): lớp ngữ nghĩa thật của gói cơ sở vật
# chất xã và của hợp đồng ví dụ, vai trò của các tài khoản demo, tên đơn vị mẫu (hư cấu) và hàm dựng ý định.

from pathlib import Path

import yaml

from app import semantic_layer
from app.intent_rules import Units

ROOT = Path(__file__).parents[4]
FACILITIES = semantic_layer.package(
    "facilities-commune",
    yaml.safe_load((ROOT / "apps/facilities-commune/assistant/semantics.yaml").read_text(encoding="utf-8")),
)
EXAMPLE = semantic_layer.package(
    "example",
    yaml.safe_load((ROOT / "contracts/examples/semantics.example.yaml").read_text(encoding="utf-8")),
)
# Vai trò realm của user.a, manager.a, leader.tinh (scripts/seed.sh): mọi tài khoản có `user`.
ROLES = {"user": ("user",), "manager": ("manager", "user"), "leader": ("rollup_reader", "user")}
UNIT = "Xã Thanh Đông (Tỉnh Thanh Lam)"
CHILDREN = ("Xã Thanh Đông (Tỉnh Thanh Lam)", "Xã Thanh Tây (Tỉnh Thanh Lam)")
UNITS = Units(UNIT)
PROVINCE = Units("Tỉnh Thanh Lam", lambda: CHILDREN)
NO_TIME = {"field": None, "from": None, "to": None}


def intent(**fields) -> dict:
    base = {
        "kind": "data",
        "entity": None,
        "form": None,
        "measure": None,
        "filters": [],
        "time": NO_TIME,
        "rowset": "unknown",
        "units": [],
    }
    return {**base, **fields}
