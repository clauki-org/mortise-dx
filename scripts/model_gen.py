# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Bộ sinh mô hình dữ liệu khai báo (ADR 0088). Đọc apps/<gói>/model.yaml (contracts/model.schema.json), ghi
# tệp của một gói thường: migration tạo bảng và view số đo (scripts/model_sql.py), quyền Hasura
# (scripts/model_hasura.py), danh mục, biểu mẫu, app.yaml (scripts/model_render.py). Đổi mô hình sau khi đã
# sinh thì ghi migration nối tiếp và bản chụp mới (scripts/model_snapshot.py, scripts/model_evolve.py). Không
# chạm CSDL hay Hasura: người vận hành cài gói bằng make app-install như mọi gói. SQL và quyền lấy từ mẫu
# đã review (scripts/model-templates.yaml).
#   write <thư mục gói> [--timestamp YYYYMMDDHHMMSS] [--plan [--confirm]]   ghi tệp (make model-gen)
#   check     sinh lại mọi gói có model.yaml từ bản chụp, so từng byte (make model-check)
# Kết quả chỉ phụ thuộc mô hình, bản chụp, mẫu và dấu thời gian của migration; dấu thời gian lấy lại từ tên
# tệp.

import argparse
import glob
import json
import os
import sys

import model_evolve
import model_hasura
import model_render
import model_snapshot
import model_validate
import yaml

VERSION = 1
HERE = os.path.dirname(os.path.abspath(__file__))
MARK = "Sinh bởi scripts/model_gen.py"
KINDS = {model_evolve.ADD: "sinh", model_evolve.PLAN: "đã xác nhận", model_evolve.NOTE: "không SQL"}


def load_templates(path: str = os.path.join(HERE, "model-templates.yaml")) -> dict:
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


# Header SPDX của tệp sinh ra. REUSE đọc các chuỗi này như header của chính tệp này, nên bỏ qua đoạn dưới.
# REUSE-IgnoreStart
def header(model: dict, templates: dict, comment: str, generator: int = VERSION) -> str:
    return "\n".join(
        [
            f"{comment} SPDX-FileCopyrightText: 2026 Mortise DX contributors",
            f"{comment} SPDX-License-Identifier: Apache-2.0",
            comment,
            f"{comment} {MARK} (bộ sinh {generator}, mẫu {templates['version']}) từ model.yaml, mô hình "
            f"{model['model_version']}.",
            f"{comment} Không sửa tay: sửa model.yaml rồi chạy make model-gen APP={model['id']} (ADR 0088).",
            "",
        ]
    )


# REUSE-IgnoreEnd


def dump(data: object) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=110, default_flow_style=False)


def model_files(model: dict, templates: dict) -> dict[str, str]:
    """Quyền, danh mục, biểu mẫu, app.yaml: luôn theo mô hình hiện tại."""
    files = {
        "hasura/tables.yaml": header(model, templates, "#")
        + "\n"
        + dump(model_hasura.hasura_tables(model, templates)),
    }
    for path, data in model_render.configs(model).items():
        files[path] = header(model, templates, "#") + "\n" + dump(data)
    return files


def icon_problems(package: str, model: dict) -> list[str]:
    """Ô chọn ứng dụng và trang chào hiện biểu tượng của gói cạnh tên: gói sinh không lấy biểu tượng mà gói
    khác trong cùng thư mục apps/ đã khai. make app-install kiểm thêm với các gói đã cài trên bản cài."""
    if "icon" not in model:
        return []
    used = {}
    for path in sorted(glob.glob(os.path.join(os.path.dirname(os.path.normpath(package)), "*", "app.yaml"))):
        other = os.path.basename(os.path.dirname(path))
        if other == model["id"]:
            continue
        with open(path, encoding="utf-8") as file:
            icon = (yaml.safe_load(file) or {}).get("icon")
        if icon:
            used.setdefault(icon, other)
    if model["icon"] not in used:
        return []
    with open(os.path.join(HERE, "..", "contracts", "model.schema.json"), encoding="utf-8") as file:
        known = json.load(file)["properties"]["icon"]["enum"]
    free = [icon for icon in known if icon not in used]
    hint = f"chọn một biểu tượng chưa gói nào dùng: {', '.join(free)}" if free else "bỏ icon"
    return [f"icon '{model['icon']}' đã là biểu tượng của gói {used[model['icon']]}; {hint}"]


def read_model(package: str) -> dict:
    path = os.path.join(package, "model.yaml")
    try:
        with open(path, encoding="utf-8") as file:
            return yaml.safe_load(file)
    except (OSError, yaml.YAMLError) as error:
        sys.exit(f"{path}: không đọc được mô hình ({error}). Kiểm đường dẫn gói và cú pháp YAML.")


def build(package: str, timestamp: str | None, checking: bool = False):
    """(tệp sinh ra, bước mới) với bước mới là (bản chụp, thay đổi, lỗi) khi model.yaml khác bản chụp cuối."""
    model = read_model(package)
    if model.get("id") != os.path.basename(os.path.normpath(package)):
        sys.exit(f"{package}/model.yaml: id phải trùng tên thư mục gói")
    if found := model_validate.problems(model) + icon_problems(package, model):
        sys.exit("\n".join(f"{package}/model.yaml: {p}" for p in found))
    templates, history, pending = load_templates(), model_snapshot.load(package), None
    if not history:
        # Gói sinh bằng bộ sinh bản đầu có migration mà chưa có bản chụp: bản chụp ghi từ mô hình hiện tại, và
        # write chỉ nhận khi migration sinh lại trùng từng byte tệp đã có, tức mô hình chưa đổi.
        stamp = model_snapshot.legacy_stamp(package) or timestamp or model_snapshot.now()
        history = [model_snapshot.first(model, templates, VERSION, stamp)]
    elif model != history[-1]["model"] and not checking:
        pending = model_snapshot.next_step(history, model, templates, VERSION, timestamp)
        history = history + [pending[0]]
    elif model != history[-1]["model"]:
        pending = (None, [], ["model.yaml khác bản chụp cuối"])
    files = model_snapshot.chain_files(history, templates, header) | model_files(model, templates)
    return files, pending


def frozen(package: str, files: dict[str, str], pending) -> list[str]:
    """Migration và bản chụp đã có mà lần sinh này ra khác: có thể đã áp ở bản cài nào đó, không ghi đè."""
    new = set()
    if pending and pending[0]:
        version = pending[0]["model"]["model_version"]
        new = {
            model_snapshot.snapshot_path(version),
            f"{model_snapshot.MIGRATIONS}/{pending[0]['migration']}",
        }
    found = []
    for path, text in files.items():
        target = os.path.join(package, path)
        chained = path.startswith((model_snapshot.MIGRATIONS, model_snapshot.SNAPSHOTS))
        if (
            chained
            and path not in new
            and os.path.exists(target)
            and open(target, encoding="utf-8").read() != text
        ):
            found.append(
                f"{target}: khác kết quả sinh lại từ bản chụp. Migration đã sinh có thể đã áp nên không "
                "ghi đè; trả model.yaml, mẫu hay tệp này về như cũ."
            )
    return found


def preview(package: str, files: dict[str, str], snap: dict, found: list[dict]) -> int:
    templates = load_templates()
    print(f"Xem trước migration nối tiếp mô hình {snap['model']['model_version']} (chưa ghi tệp nào):\n")
    text = files[f"{model_snapshot.MIGRATIONS}/{snap['migration']}"]
    print("-- migrate:up" + text.split("-- migrate:up")[1].split("-- migrate:down")[0])
    print("Dòng làm migration dừng, đếm trên bản cài trước khi xác nhận:")
    print("  docker compose exec -T postgres psql --username hasura --dbname mortise <<'SQL'")
    print(model_evolve.preview(found, templates, model_validate.schema_of(snap["model"])))
    print(
        "SQL\nSao lưu trước (make backup). Ghi tệp: make model-gen APP="
        + os.path.basename(package)
        + " PLAN=1 CONFIRM=yes"
    )
    return 0


def gate(package: str, files: dict[str, str], pending, plan: bool, confirm: bool) -> int | None:
    """Mã thoát khi chưa được ghi; None khi ghi được."""
    snap, found, problems = pending
    if problems:
        print("\n".join(f"{package}/model.yaml: {p}" for p in problems), file=sys.stderr)
        return 1
    planned = [c["text"] for c in found if c["kind"] == model_evolve.PLAN]
    if planned and not plan:
        print(
            "Thay đổi cần kế hoạch, chưa ghi tệp nào:",
            *[f"  - {t}" for t in planned],
            sep="\n",
            file=sys.stderr,
        )
        print(f"Xem trước: make model-gen APP={os.path.basename(package)} PLAN=1", file=sys.stderr)
        return 1
    if plan and not confirm:
        return preview(package, files, snap, found) if snap["migration"] else 0
    return None


def write(package: str, timestamp: str | None, plan: bool = False, confirm: bool = False) -> int:
    files, pending = build(package, timestamp)
    if pending and (code := gate(package, files, pending, plan, confirm)) is not None:
        return code
    if found := frozen(package, files, pending):
        sys.exit("\n".join(found))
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
    for change in pending[1] if pending else []:
        print(f"  {KINDS[change['kind']]}: {change['text']}")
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
        files, pending = build(package, None, checking=True)
        if not model_snapshot.load(package) or pending:
            problems.append(
                f"{package}: model.yaml chưa có bản chụp hay đã đổi; chạy make model-gen APP={package[5:]}"
            )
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
    parser.add_argument("--timestamp", help="dấu thời gian của migration mới, YYYYMMDDHHMMSS")
    parser.add_argument("--plan", action="store_true", help="xem trước thay đổi cần kế hoạch, không ghi")
    parser.add_argument("--confirm", action="store_true", help="cùng --plan: ghi migration cần kế hoạch")
    args = parser.parse_args()
    if args.mode == "check":
        return check()
    if not args.package or not os.path.isfile(os.path.join(args.package, "model.yaml")):
        print("Cách dùng: model_gen.py write <apps/gói có model.yaml> [--timestamp ...]", file=sys.stderr)
        return 2
    if args.timestamp and not (args.timestamp.isdigit() and len(args.timestamp) == 14):
        print("--timestamp phải có dạng YYYYMMDDHHMMSS", file=sys.stderr)
        return 2
    return write(args.package, args.timestamp, args.plan, args.confirm)


if __name__ == "__main__":
    sys.exit(main())
