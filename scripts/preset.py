# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đọc mẫu cài presets/<mẫu>/preset.yaml (contracts/preset.schema.json, ADR 0058) cho các lệnh shell, để
# chỉ một chỗ hiểu định dạng tệp. Schema do scripts/contracts.sh kiểm; ở đây kiểm phần schema không tự kiểm
# được: tên trùng thư mục, gói và tệp được trỏ tới có thật, dữ liệu demo chỉ cho gói có trong danh sách cài,
# tham chiếu của cấu hình giao diện (scripts/preset_config.py, ADR 0075).
#   check <mẫu>...   báo lỗi tham chiếu; make check-fast gọi cho mọi mẫu, scripts/install.sh trước khi cài
#   tenants <mẫu>    mỗi dòng: mã tenant, tab, tên; scripts/seed.sh tạo trong core.tenants
#   accounts <mẫu>   mỗi dòng: tài khoản, tenant, vai trò (`-` là không có), `-`; như danh sách users của
#                    seed.sh
#   plan <mẫu>       các dòng `branding <thư mục>`, `sample_menu shown|hidden`, `package <gói>`,
#                    `demo <gói> [<tệp>]`, và `setup <tenant gốc>` khi mẫu chờ thiết lập (ADR 0109) cho
#                    install.sh

import json
import sys
from pathlib import Path

import yaml
from preset_config import problems as config_problems

ROOT = Path(__file__).resolve().parent.parent


def load(name: str) -> dict:
    path = ROOT / "presets" / name / "preset.yaml"
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        known = ", ".join(sorted(p.parent.name for p in (ROOT / "presets").glob("*/preset.yaml")))
        raise SystemExit(f"Không đọc được {path}: {error}. Mẫu có sẵn: {known}.") from error


def data_dir(base: Path, step: dict) -> Path:
    """Thư mục của tệp dữ liệu demo: của mẫu, hay của gói khi gói mang dữ liệu cho mẫu cài (from: package)."""
    return ROOT / "apps" / step["package"] if step.get("from") == "package" else base


def brand_problems(folder: Path, label: str) -> list[str]:
    """Thư mục thương hiệu có branding.json, và logo nó khai có thật: schema chỉ kiểm dạng /brand/<tệp>,
    thiếu tệp thì thanh trên hiện ảnh vỡ và tab không có biểu tượng."""
    try:
        branding = json.loads((folder / "branding.json").read_text(encoding="utf-8"))
    except OSError:
        return [f"thư mục thương hiệu {label} không có branding.json"]
    except ValueError as error:
        return [f"{label}/branding.json không phải JSON: {error}"]
    logo = branding.get("logo") if isinstance(branding, dict) else None
    if isinstance(logo, str) and not (folder / logo.removeprefix("/brand/")).is_file():
        return [f"logo {logo} của {label}/branding.json không có trong thư mục thương hiệu"]
    return []


def problems(name: str, preset: dict) -> list[str]:
    base = ROOT / "presets" / name
    found = []
    if preset.get("name") != name:
        found.append(f"name '{preset.get('name')}' phải trùng tên thư mục '{name}'")
    found += brand_problems(base / preset["branding"], preset["branding"])
    packages = preset["packages"]
    found += [
        f"gói {p} không có apps/{p}/app.yaml"
        for p in packages
        if not (ROOT / "apps" / p / "app.yaml").is_file()
    ]
    for step in preset.get("demo", []):
        if step["package"] not in packages:
            found.append(f"demo cho gói {step['package']} không nằm trong packages")
        folder = data_dir(base, step)
        if "data" in step and not (folder / step["data"]).is_file():
            found.append(f"tệp dữ liệu demo {step['data']} không có trong {folder.relative_to(ROOT)}")
    usernames = [a["username"] for t in preset.get("tenants", []) for a in t.get("accounts", [])]
    found += [f"tài khoản {u} khai hai lần" for u in sorted({u for u in usernames if usernames.count(u) > 1})]
    if preset.get("setup"):
        tenants = preset.get("tenants", [])
        if len(tenants) != 1 or tenants[0].get("accounts"):
            found.append("setup: true cần đúng một tenant gốc, không tài khoản (trang /setup tạo quản trị)")
    return found + config_problems(preset)


def main() -> int:
    if len(sys.argv) < 3 or sys.argv[1] not in {"check", "tenants", "accounts", "names", "plan"}:
        raise SystemExit("Cách dùng: preset.py check|tenants|accounts|names|plan <mẫu>...")
    command, names = sys.argv[1], sys.argv[2:]
    if command == "check":
        failed = [f"presets/{n}/preset.yaml: {p}" for n in names for p in problems(n, load(n))]
        if failed:
            print("\n".join(failed), file=sys.stderr)
        return 1 if failed else 0
    preset = load(names[0])
    if command == "tenants":
        for tenant in preset.get("tenants", []):
            print(f"{tenant['id']}\t{tenant['name']}")
    elif command == "accounts":
        for tenant in preset.get("tenants", []):
            for account in tenant.get("accounts", []):
                print(account["username"], tenant["id"], account.get("role", "-"), "-")
    elif command == "names":
        for tenant in preset.get("tenants", []):
            for account in tenant.get("accounts", []):
                if account.get("name"):
                    print(f"{account['username']}\t{account['name']}")
    else:
        print("branding", f"./presets/{names[0]}/{preset['branding']}")
        print("sample_menu", "shown" if preset.get("sample_menu", True) else "hidden")
        for package in preset["packages"]:
            print("package", package)
        for step in preset.get("demo", []):
            folder = f"apps/{step['package']}" if step.get("from") == "package" else f"presets/{names[0]}"
            data = f" ./{folder}/{step['data']}" if "data" in step else ""
            print(f"demo {step['package']}{data}")
        if preset.get("setup"):
            print("setup", preset["tenants"][0]["id"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
