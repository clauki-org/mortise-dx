# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bộ sinh mô hình dữ liệu khai báo (ADR 0088). Đọc apps/<gói>/model.yaml (contracts/model.schema.json), ghi
# tệp của một gói thường: migration tạo bảng và view số đo (scripts/model_sql.py), quyền Hasura
# (scripts/model_hasura.py), danh mục, biểu mẫu, app.yaml (scripts/model_render.py). Không chạm CSDL hay
# Hasura: người vận hành cài gói bằng make app-install như mọi gói. SQL và quyền lấy từ mẫu đã review
# (scripts/model-templates.yaml).
#   write <thư mục gói> [--timestamp YYYYMMDDHHMMSS]   ghi tệp (make model-gen)
#   check     sinh lại mọi gói có model.yaml, so từng byte (make model-check)
# Kết quả chỉ phụ thuộc mô hình, mẫu và dấu thời gian của migration; dấu thời gian lấy lại từ tên tệp đã có.

import argparse
import datetime
import glob
import os
import sys

import model_hasura
import model_render
import model_sql
import model_validate
import yaml

VERSION = 1
HERE = os.path.dirname(os.path.abspath(__file__))
MIGRATION_SUFFIX = "_model_v1.sql"
MARK = "Sinh bởi scripts/model_gen.py"


def load_templates(path: str = os.path.join(HERE, "model-templates.yaml")) -> dict:
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


# Header SPDX của tệp sinh ra. REUSE đọc các chuỗi này như header của chính tệp này, nên bỏ qua đoạn dưới.
# REUSE-IgnoreStart
def header(model: dict, templates: dict, comment: str) -> str:
    return "\n".join(
        [
            f"{comment} SPDX-FileCopyrightText: 2026 Mortise DX contributors",
            f"{comment} SPDX-License-Identifier: Apache-2.0",
            comment,
            f"{comment} {MARK} (bộ sinh {VERSION}, mẫu {templates['version']}) từ model.yaml, mô hình "
            f"{model['model_version']}.",
            f"{comment} Không sửa tay: sửa model.yaml rồi chạy make model-gen APP={model['id']} (ADR 0088).",
            "",
        ]
    )


# REUSE-IgnoreEnd


def dump(data: object) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=110, default_flow_style=False)


def generate(model: dict, templates: dict, timestamp: str) -> dict[str, str]:
    """Mọi tệp sinh ra, theo đường dẫn tương đối trong thư mục gói."""
    files = {
        f"schema/migrations/{timestamp}{MIGRATION_SUFFIX}": header(model, templates, "--")
        + "\n"
        + model_sql.migration(model, templates),
        "hasura/tables.yaml": header(model, templates, "#")
        + "\n"
        + dump(model_hasura.hasura_tables(model, templates)),
    }
    for path, data in model_render.configs(model).items():
        files[path] = header(model, templates, "#") + "\n" + dump(data)
    return files


def read_model(package: str) -> dict:
    path = os.path.join(package, "model.yaml")
    try:
        with open(path, encoding="utf-8") as file:
            return yaml.safe_load(file)
    except (OSError, yaml.YAMLError) as error:
        sys.exit(f"{path}: không đọc được mô hình ({error}). Kiểm đường dẫn gói và cú pháp YAML.")


def existing_timestamp(package: str) -> str | None:
    found = sorted(glob.glob(os.path.join(package, "schema/migrations", "*" + MIGRATION_SUFFIX)))
    return os.path.basename(found[0])[: -len(MIGRATION_SUFFIX)] if found else None


def build(package: str, timestamp: str | None) -> dict[str, str]:
    model = read_model(package)
    if model.get("id") != os.path.basename(os.path.normpath(package)):
        sys.exit(f"{package}/model.yaml: id phải trùng tên thư mục gói")
    if found := model_validate.problems(model):
        sys.exit("\n".join(f"{package}/model.yaml: {p}" for p in found))
    stamp = existing_timestamp(package) or timestamp
    if stamp is None:
        stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%d%H%M%S")
    return generate(model, load_templates(), stamp)


def write(package: str, timestamp: str | None) -> int:
    files = build(package, timestamp)
    for path in files:
        target = os.path.join(package, path)
        # Không ghi đè tệp viết tay: gói chỉ nhận tệp sinh ở những chỗ chưa có gì hay đã do bộ sinh viết.
        if os.path.exists(target) and MARK not in open(target, encoding="utf-8").read(600):
            sys.exit(f"{target}: tệp viết tay, bộ sinh không ghi đè. Dời tệp đi hay đổi id trong model.yaml.")
    for path, text in files.items():
        target = os.path.join(package, path)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf-8") as file:
            file.write(text)
    print(f"ok -- {package}: {len(files)} tệp sinh từ model.yaml")
    return 0


def stale(package: str, files: dict[str, str]) -> list[str]:
    """Tệp mang dấu của bộ sinh mà lần sinh này không tạo: thực thể đã bỏ khỏi mô hình."""
    found = []
    for path in sorted(glob.glob(os.path.join(package, "**", "*.*"), recursive=True)):
        relative = os.path.relpath(path, package)
        if relative not in files and MARK in open(path, encoding="utf-8").read(600):
            found.append(f"{path}: tệp sinh không còn trong mô hình; xóa đi")
    return found


def check() -> int:
    problems = []
    packages = sorted(os.path.dirname(p) for p in glob.glob("apps/*/model.yaml"))
    for package in packages:
        files = build(package, None)
        if existing_timestamp(package) is None:
            problems.append(f"{package}: chưa có migration sinh từ mô hình; chạy make model-gen")
            continue
        for path, text in files.items():
            target = os.path.join(package, path)
            current = open(target, encoding="utf-8").read() if os.path.exists(target) else None
            if current != text:
                problems.append(f"{target}: khác kết quả của bộ sinh; chạy make model-gen APP={package[5:]}")
        problems += stale(package, files)
    print("\n".join(problems) or f"ok -- {len(packages)} gói sinh từ mô hình khớp từng byte", file=sys.stderr)
    return 1 if problems else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["write", "check"])
    parser.add_argument("package", nargs="?")
    parser.add_argument("--timestamp", help="dấu thời gian của migration lần đầu, YYYYMMDDHHMMSS")
    args = parser.parse_args()
    if args.mode == "check":
        return check()
    if not args.package or not os.path.isfile(os.path.join(args.package, "model.yaml")):
        print("Cách dùng: model_gen.py write <apps/gói có model.yaml> [--timestamp ...]", file=sys.stderr)
        return 2
    if args.timestamp and not (args.timestamp.isdigit() and len(args.timestamp) == 14):
        print("--timestamp phải có dạng YYYYMMDDHHMMSS", file=sys.stderr)
        return 2
    return write(args.package, args.timestamp)


if __name__ == "__main__":
    sys.exit(main())
