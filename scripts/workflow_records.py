# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm `record` của khai báo bước (contracts/workflow.schema.json, ADR 0111): mục menu mà bước trỏ tới
# phải có trong app.yaml của cùng gói và là danh mục. Màn hình việc tìm mục theo id trong menu và vẽ chi
# tiết dòng bằng thành phần danh mục; trỏ sai thì liên kết và bản ghi lặng lẽ không hiện. Khai báo của lõi
# và của ví dụ không thuộc gói nào nên không có menu để đối chiếu. Gọi từ check-workflow-steps.py.

import os

import yaml


def _menu(path: str) -> dict[str, str] | None:
    """id mục menu -> thành phần của gói chứa tệp `path`; None nếu tệp không nằm trong apps/<gói>/."""
    parts = os.path.normpath(path).split(os.sep)
    if len(parts) < 3 or parts[0] != "apps":
        return None
    with open(os.path.join("apps", parts[1], "app.yaml"), encoding="utf-8") as file:
        manifest = yaml.safe_load(file) or {}
    return {str(item.get("id")): str(item.get("component")) for item in manifest.get("menu") or []}


def problems(declarations: list[str]) -> list[str]:
    errors = []
    for path in declarations:
        with open(path, encoding="utf-8") as file:
            declared = yaml.safe_load(file) or {}
        menu = _menu(path)
        if menu is None:
            continue
        for name, step in (declared.get("steps") or {}).items():
            record = (step or {}).get("record")
            if not record:
                continue
            target = record.get("menu")
            component = menu.get(target)
            if component is None:
                errors.append(f"{path}: bước '{name}' trỏ record tới mục '{target}' mà menu của gói không có")
            elif component != "catalog":
                errors.append(
                    f"{path}: bước '{name}' trỏ record tới mục '{target}' là {component}, không phải catalog"
                )
    return errors
