# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Model Branding của workflow-api (app/brand_schemas.py) chép luật của contracts/branding.schema.json vì image
# không có contracts/. Bài này giữ hai bản trùng nhau: mọi tệp thương hiệu đúng của repo (ví dụ của hợp đồng,
# bản mặc định trong image, thương hiệu của các mẫu cài) phải qua, mọi ví dụ sai của hợp đồng phải bị từ chối,
# và danh sách giá trị của từng trường liệt kê phải trùng enum của schema.

import json
import typing
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.brand_schemas import Branding, Illustration, Palette, RoleLabels

REPO = Path(__file__).resolve().parents[3]
SCHEMA = json.loads((REPO / "contracts/branding.schema.json").read_text(encoding="utf-8"))
VALID = [
    REPO / "contracts/examples/branding.example.json",
    REPO / "platform/web/brand/branding.json",
    *sorted(REPO.glob("presets/*/brand/branding.json")),
]
INVALID = sorted(REPO.glob("contracts/examples/invalid/branding.*.json"))


@pytest.mark.parametrize("path", VALID, ids=lambda p: str(p.relative_to(REPO)))
def test_tep_dung_cua_repo_qua_model(path):
    content = json.loads(path.read_text(encoding="utf-8"))
    assert Branding.model_validate(content).as_json() == content


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.name)
def test_vi_du_sai_cua_hop_dong_bi_tu_choi(path):
    with pytest.raises(ValidationError):
        Branding.model_validate(json.loads(path.read_text(encoding="utf-8")))


def test_danh_sach_gia_tri_trung_schema():
    properties = SCHEMA["properties"]
    assert list(typing.get_args(Palette)) == SCHEMA["$defs"]["palette"]["enum"]
    assert (
        list(typing.get_args(Illustration))
        == SCHEMA["$defs"]["welcome"]["properties"]["illustration"]["enum"]
    )
    fields = Branding.model_fields
    for key in ("radius", "font", "background"):
        allowed = typing.get_args(typing.get_args(fields[key].annotation)[0])
        assert list(allowed) == properties[key]["enum"], key
    assert set(fields) == set(properties)
    assert set(RoleLabels.model_fields) == set(SCHEMA["$defs"]["role_labels"]["properties"])
    assert set(SCHEMA["required"]) == {name for name, field in fields.items() if field.is_required()}
