# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm nút tạo mới (`actions` của danh sách danh mục, trang và trang theo dõi hồ sơ, ADR 0078) với
# gói chứa nó, luật JSON Schema không diễn đạt được: mỗi nút trỏ tới id của một mục component form
# trong menu của chính gói. Biểu mẫu ra khỏi menu (on_menu: false) chỉ còn tới được qua nút này hay
# địa chỉ; thiếu bước này, nút gõ sai id lặng lẽ biến khỏi trang (giao diện ẩn nút khi không tìm thấy
# mục) và biểu mẫu không ai mở được. Gọi từ scripts/contracts.sh: --app <app.yaml> [--configs <thư mục
# đọc tệp cấu hình>] [--config <mục>=<tệp> thay tệp cấu hình của một mục].

import argparse
import os
import sys

import yaml
from app_entries import entries


def actions_of(component: str, config: dict) -> list:
    """Nút tạo mới mà cấu hình của một thành phần khai; thành phần khác không có nút."""
    if component == "catalog":
        return (config.get("list") or {}).get("actions", [])
    if component in ("page", "cases"):
        return config.get("actions", [])
    return []


def action_problems(actions: list, menu: dict[str, str]) -> list[str]:
    errors = []
    for index, action in enumerate(actions, start=1):
        form = action.get("form")
        component = menu.get(form)
        if component is None:
            errors.append(f"nút {index}: không có mục '{form}' trong menu của gói")
        elif component != "form":
            errors.append(f"nút {index}: mục '{form}' là {component}, không phải biểu mẫu")
    return errors


def read_yaml(path: str) -> dict:
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True)
    parser.add_argument("--configs")
    parser.add_argument(
        "--config", action="append", default=[], help="<mục>=<tệp>, thay tệp cấu hình của mục"
    )
    args = parser.parse_args()
    directory = os.path.dirname(args.app)
    try:
        app = read_yaml(args.app)
        # Chỉ mục menu, không gồm khối: khối là phần đặt trong trang (ADR 0061), không phải trang đứng riêng
        # mà nút dẫn người dùng tới.
        menu = {entry["id"]: entry["component"] for entry in app.get("menu", [])}
        base = args.configs or directory
        paths = {entry["id"]: os.path.join(base, entry["config"]) for entry in entries(app)}
        paths |= dict(override.split("=", 1) for override in args.config)
        errors = []
        for entry in entries(app):
            path = paths[entry["id"]]
            # Ví dụ của hợp đồng khai tệp không có thật cho mục không được --config thay.
            if entry["component"] not in ("catalog", "page", "cases") or not os.path.exists(path):
                continue
            problems = action_problems(actions_of(entry["component"], read_yaml(path) or {}), menu)
            errors += [f"{path}: {problem}" for problem in problems]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, yaml.YAMLError) as error:
        errors = [f"không đọc được tệp: {error}"]
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
