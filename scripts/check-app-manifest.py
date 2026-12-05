# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Luật nhiều tệp của app.yaml mà contracts/app.schema.json không diễn đạt được: id trùng tên thư mục, id menu
# và relation của archive không trùng, mọi tệp app.yaml trỏ tới có thật, và văn bản cho trợ lý
# (scripts/app_knowledge.py) đúng mã. Chạy ngay sau schema của app.yaml trong `scripts/contracts.sh package
# <gói>`, trước các bước khác: tệp thiếu làm check-jsonschema và các bộ kiểm khác dừng bằng traceback thay vì
# một dòng lỗi. Không gọi CSDL hay mạng, nên bộ cài (scripts/app.sh) chạy được trước khi đụng CSDL. --configs
# đổi thư mục đọc tệp cấu hình của mục menu, như ở scripts/contracts.sh.

import argparse
import os
import sys

import app_knowledge
import yaml

# Mục của app.yaml chứa danh sách đường dẫn tương đối tới thư mục gói.
PATH_LISTS = ("workflows", "rules", "knowledge", "authorities")
# Chủ văn bản của trợ lý không thuộc gói nào: `core` cho văn bản mẫu, `files` cho chữ nhận dạng của tệp tải
# lên (ADR 0092), `unit` cho văn bản quản trị đơn vị tải lên (ADR 0119). Gói mang một trong các mã đó thì câu
# hỏi về văn bản của gói đi nhầm sang nguồn kia, và gỡ gói xóa luôn văn bản của đơn vị.
RESERVED_IDS = ("core", "files", "unit")


def read_yaml(path: str) -> dict:
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def missing_files(directory: str, configs: str, app: dict) -> list[str]:
    found = []
    for name in PATH_LISTS:
        for index, path in enumerate(app.get(name, [])):
            if not os.path.isfile(os.path.join(directory, path)):
                found.append(f"{name}[{index}]: tệp {path} không có trong {directory}")
    if "semantics" in app and not os.path.isfile(os.path.join(directory, app["semantics"])):
        found.append(f"semantics: tệp {app['semantics']} không có trong {directory}")
    for index, entry in enumerate(app.get("menu", [])):
        if not os.path.isfile(os.path.join(configs, entry["config"])):
            found.append(f"menu[{index}].config: tệp {entry['config']} không có trong {configs}")
    return found


def problems(path: str, configs: str | None) -> list[str]:
    directory = os.path.dirname(path)
    configs = configs or directory
    app = read_yaml(path)
    found = []
    # Bảng theo dõi migration đặt theo tên thư mục (scripts/app.sh), nên lệch nhau là hai bản cài của cùng
    # một gói có hai lịch sử migration.
    name = os.path.basename(os.path.normpath(directory))
    if app.get("id") != name:
        found.append(f"id '{app.get('id')}' phải trùng tên thư mục '{name}'")
    if app.get("id") in RESERVED_IDS:
        found.append(f"id '{app.get('id')}' dành riêng cho lõi ({', '.join(RESERVED_IDS)}); đặt mã khác")
    # Trùng id làm câu INSERT của bộ cài báo lỗi khó hiểu sau khi quy trình đã deploy.
    ids = [entry["id"] for entry in app.get("menu", [])]
    if len(ids) != len(set(ids)):
        found.append(f"id trong menu bị trùng ({', '.join(sorted(ids))})")
    # core.cold_sources có khóa (gói, relation): khai một relation hai lần thì bộ cài báo lỗi khóa trùng (ADR
    # 0087).
    relations = [entry["relation"] for entry in app.get("archive", [])]
    if len(relations) != len(set(relations)):
        found.append(f"archive: relation bị trùng ({', '.join(sorted(relations))})")
    # Bản nháp chưa soát (ADR 0082): bộ cài bỏ qua nó, nên liệt kê là tưởng đã nạp mà không có.
    for path in filter(app_knowledge.is_draft, app.get("knowledge", [])):
        found.append(f"knowledge: {path} là bản nháp chưa soát; soát rồi đổi tên bỏ .draft")
    missing = missing_files(directory, configs, app)
    if missing:
        # Luật văn bản dưới đây đọc các tệp đó; thiếu một tệp thì chỉ báo thiếu.
        return found + missing
    documents = [read_yaml(os.path.join(directory, p)) for p in app.get("knowledge", [])]
    found += [f"knowledge: {problem}" for problem in app_knowledge.problems(documents)]
    found += app_knowledge.menu_problems(configs, app, {document["id"] for document in documents})
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True)
    parser.add_argument("--configs")
    args = parser.parse_args()
    try:
        errors = [f"{args.app}: {problem}" for problem in problems(args.app, args.configs)]
    except (OSError, KeyError, TypeError, yaml.YAMLError) as error:
        errors = [f"{args.app}: không đọc được tệp: {error}"]
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
