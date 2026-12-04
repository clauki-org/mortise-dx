# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm model.yaml của bản nháp gói (ADR 0115) theo đúng thứ tự `make model-gen`: đọc YAML (khóa trùng là lỗi,
# như check-jsonschema, draft_yaml.py), kiểm theo contracts/model.schema.json, rồi luật chéo của bộ sinh
# (draft_model_rules.py) chỉ khi schema đã qua, vì luật đó đọc mô hình theo dạng đúng. Thêm một luật riêng của
# bản nháp: model_version là 1, vì bản nháp là gói mới chưa có bản chụp nào. Bản nháp qua bước này thì chép
# vào apps/<id>/model.yaml, chạy make model-gen rồi make app-install. drafts.py gọi `check` và `document`.

import re
from dataclasses import dataclass, field

import yaml

from . import draft_model_rules, draft_yaml
from .draft_contracts import Contracts

PATH = "model.yaml"
FIRST_VERSION = "$.model_version: bản nháp là gói mới nên model_version phải là 1"


@dataclass
class Checked:
    problems: list[str] = field(default_factory=list)
    # Mã gói đọc từ bản nháp đã qua mọi bước kiểm; None khi còn lỗi.
    package: str | None = None


def check(content: str, contracts: Contracts) -> Checked:
    try:
        model = draft_yaml.load(content)
    except yaml.YAMLError as error:
        return Checked([f"Không đọc được YAML: {error}"])
    errors = sorted(contracts.validator.iter_errors(model), key=lambda e: (e.json_path, e.message))
    if errors:
        return Checked([f"{error.json_path}: {error.message}" for error in errors])
    found = draft_model_rules.problems(model)
    if model["model_version"] != 1:
        found.append(FIRST_VERSION)
    return Checked(found, None if found else model["id"])


# Dòng chú thích đầu tệp do mô hình viết bị bỏ, để tệp chỉ có một header SPDX: REUSE của make check-fast đọc
# header đầu tiên, header lặp hay sai chữ làm gói bị từ chối khi đặt vào repo.
_LEADING_COMMENTS = re.compile(r"\A(?:[ \t]*(?:#[^\n]*)?\n)*")


# Header của tệp tải về. REUSE đọc các chuỗi này như header của chính tệp này, nên bỏ qua đoạn dưới.
# REUSE-IgnoreStart
def document(content: str, package: str | None) -> str:
    """Nội dung tệp trả cho người dùng: header SPDX như tệp bộ sinh viết, cách cài, rồi YAML của mô hình. Mỗi
    lệnh một dòng để dòng không vượt 120 ký tự của yamllint (make check-fast) khi mã gói dài."""
    steps = (
        [
            f"# trước khi cài. Chép tệp vào apps/{package}/model.yaml rồi chạy:",
            f"#   make model-gen APP={package}",
            f"#   make app-install APP={package}",
        ]
        if package
        else ["# trước khi cài. Bản nháp còn lỗi: sửa theo các lỗi trợ lý báo rồi mới chạy make model-gen."]
    )
    header = [
        "# SPDX-FileCopyrightText: 2026 Mortise DX contributors",
        "# SPDX-License-Identifier: Apache-2.0",
        "#",
        "# Mô hình dữ liệu do trợ lý soạn từ nhu cầu của quản trị đơn vị (ADR 0115); người viết gói soát lại",
        *steps,
        "",
    ]
    return "\n".join(header) + _LEADING_COMMENTS.sub("", content, count=1)


# REUSE-IgnoreEnd
