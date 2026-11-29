# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần cấu hình giao diện của mẫu cài (overrides, custom_fields, apps trong preset.yaml, ADR 0075), chỉ
# gồm hàm thuần không đụng CSDL, để make check-fast kiểm được không cần lõi đang chạy:
#   problems()   tham chiếu mà schema không kiểm được: gói, mục, bảng có thật trong repo (preset.py check)
#   steps()      lệnh ghi theo thứ tự CSDL nhận được; scripts/preset-config.py apply chạy từng lệnh
#   sections()   dòng đọc từ CSDL thành ba khóa của preset.yaml; scripts/preset-config.py export ghi
#   splice()     thay ba khóa đó trong văn bản preset.yaml, giữ nguyên từng byte của phần còn lại
#                (header SPDX, chú thích, khóa khác)

import re
from pathlib import Path

import yaml
from app_entries import entries

ROOT = Path(__file__).resolve().parent.parent
SECTIONS = ("overrides", "custom_fields", "apps")
# Dòng chú thích bộ xuất tự viết trước ba khóa; splice() bỏ dòng này khi ghi lại, nếu không mỗi lần xuất
# thêm một dòng.
MARKER = "# Cấu hình giao diện của org; `make preset-export` ghi lại các khóa dưới đây (ADR 0075)."
ATTACH = re.compile(r"custom_fields_attach\(\s*'([a-z_][a-z0-9_]*)\.([a-z_][a-z0-9_]*)'\s*,\s*'([a-z0-9-]+)'")


class Dumper(yaml.SafeDumper):
    """Thụt danh sách dưới khóa cha như phần còn lại của preset.yaml; không thụt thì yamllint báo."""

    def increase_indent(self, flow: bool = False, indentless: bool = False) -> None:  # noqa: ARG002
        return super().increase_indent(flow, False)


def dump(data: dict) -> str:
    return yaml.dump(
        data, Dumper=Dumper, allow_unicode=True, sort_keys=False, width=110, default_flow_style=False
    )


def manifest(app: str) -> dict:
    path = ROOT / "scripts" / "core-menu.yaml" if app == "core" else ROOT / "apps" / app / "app.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else {}


def attached_sources(app: str) -> set[str]:
    """Bảng gói đã bật trường tùy chỉnh, viết như cột source (tên GraphQL <lược đồ>_<bảng>)."""
    found = set()
    for migration in sorted((ROOT / "apps" / app).glob("**/migrations/*.sql")):
        for schema, table, owner in ATTACH.findall(migration.read_text(encoding="utf-8")):
            if owner == app:
                found.add(f"{schema}_{table}")
    return found


def problems(preset: dict) -> list[str]:
    packages = preset["packages"]
    found = []
    for tenant, rows in sorted(preset.get("overrides", {}).items()):
        seen = set()
        for i, row in enumerate(rows):
            where = f"overrides.{tenant}[{i}]"
            key = (row["app"], row["item"], row["kind"], row.get("target", ""))
            if key in seen:
                found.append(f"{where}: trùng phần chỉnh {'/'.join(key[:3])} '{key[3]}' ở trên")
            seen.add(key)
            if row["app"] != "core" and row["app"] not in packages:
                found.append(f"{where}: gói {row['app']} không nằm trong packages")
            elif row["item"] not in {e["id"] for e in entries(manifest(row["app"]))}:
                found.append(f"{where}: gói {row['app']} không có mục hay khối {row['item']}")
    for tenant, rows in sorted(preset.get("custom_fields", {}).items()):
        codes = [(r["source"], r["code"]) for r in rows]
        for i, row in enumerate(rows):
            where = f"custom_fields.{tenant}[{i}]"
            if codes.index((row["source"], row["code"])) != i:
                found.append(f"{where}: trùng mã {row['code']} của {row['source']} ở trên")
            if row["app"] not in packages:
                found.append(f"{where}: gói {row['app']} không nằm trong packages")
            elif row["source"] not in attached_sources(row["app"]):
                found.append(f"{where}: gói {row['app']} không bật trường tùy chỉnh cho bảng {row['source']}")
    for tenant, states in sorted(preset.get("apps", {}).items()):
        found += [
            f"apps.{tenant}.{app}: gói không nằm trong packages"
            for app in sorted(states)
            if app not in packages
        ]
        enabled = [p for p in packages if states.get(p, True)]
        for app in enabled:
            off = [r for r in manifest(app).get("requires", []) if not states.get(r, True)]
            found += [f"apps.{tenant}.{app}: gói đang bật cần gói {r}, mà {r} khai tắt" for r in off]
    return found


def dependency_order(apps: list[str]) -> list[str]:
    """Gói cần trước, gói dùng sau; trigger app_states_guard từ chối bật gói khi gói nó cần chưa bật."""
    ordered: list[str] = []

    def visit(app: str, path: tuple[str, ...]) -> None:
        if app in ordered or app in path:
            return
        for needed in manifest(app).get("requires", []):
            if needed in apps:
                visit(needed, (*path, app))
        ordered.append(app)

    for app in sorted(apps):
        visit(app, ())
    return ordered


def steps(preset: dict) -> list[tuple[str, str, dict]]:
    """(bảng, vị trí trong tệp, cột) theo thứ tự ghi.

    Trường tùy chỉnh giữ thứ tự khai, vì giao diện xếp theo lúc tạo. Phần chỉnh `block` trước: kiểu, thứ tự
    của khối thêm bằng phần chỉnh chỉ nhận khi khối đã có. Gói bật theo thứ tự gói cần trước, gói tắt theo
    thứ tự ngược lại, để trigger không từ chối giữa chừng.
    """
    plan = []
    for tenant, rows in sorted(preset.get("custom_fields", {}).items()):
        for i, row in enumerate(rows):
            columns = {"tenant": tenant, "required": False, "choices": None, **row}
            plan.append(("custom_fields", f"custom_fields.{tenant}[{i}]", columns))
    for tenant, rows in sorted(preset.get("overrides", {}).items()):
        indexed = sorted(enumerate(rows), key=lambda pair: pair[1]["kind"] != "block")
        for i, row in indexed:
            columns = {"tenant": tenant, "target": "", **row}
            plan.append(("config_overrides", f"overrides.{tenant}[{i}]", columns))
    for tenant, states in sorted(preset.get("apps", {}).items()):
        order = dependency_order(list(states))
        for app in [a for a in order if states[a]] + [a for a in reversed(order) if not states[a]]:
            plan.append(
                ("app_states", f"apps.{tenant}.{app}", {"tenant": tenant, "app": app, "enabled": states[app]})
            )
    return plan


def canonical(value):
    """Khóa của đối tượng xếp theo tên, để cùng một dòng trong CSDL luôn ra cùng một văn bản."""
    if isinstance(value, dict):
        return {k: canonical(value[k]) for k in sorted(value)}
    return value


def sections(rows: dict, tenant: str, current: dict) -> dict:
    """Ba khóa sau khi thay phần của `tenant` bằng dòng đọc từ CSDL; tenant gốc khác trong tệp giữ nguyên."""
    overrides = [
        {"app": r["app"], "item": r["item"], "kind": r["kind"]}
        | ({"target": r["target"]} if r["target"] else {})
        | {"value": canonical(r["value"])}
        for r in sorted(rows["overrides"], key=lambda r: (r["app"], r["item"], r["kind"], r["target"]))
    ]
    # Thứ tự do câu truy vấn đặt (bảng, lúc tạo, mã), không xếp lại ở đây: đó là thứ tự trường hiện trên
    # giao diện.
    fields = [
        {k: r[k] for k in ("app", "source", "code", "label", "kind")}
        | ({"choices": r["choices"]} if r["choices"] is not None else {})
        | ({"required": True} if r["required"] else {})
        for r in rows["custom_fields"]
    ]
    fresh = {
        "overrides": overrides,
        "custom_fields": fields,
        "apps": {a: rows["apps"][a] for a in sorted(rows["apps"])},
    }
    result = {}
    for section in SECTIONS:
        merged = {t: v for t, v in current.get(section, {}).items() if t != tenant}
        if fresh[section]:
            merged[tenant] = fresh[section]
        if merged:
            result[section] = {t: merged[t] for t in sorted(merged)}
    return result


def splice(text: str, new: dict) -> str:
    """Bỏ khối của ba khóa (tới dòng kế tiếp bắt đầu ở cột 0) và dòng MARKER, rồi ghi lại ở cuối tệp."""
    kept, skipping = [], False
    for line in text.splitlines():
        if line == MARKER:
            continue
        if line and not line[0].isspace():
            skipping = line.split(":", 1)[0] in SECTIONS
        if not skipping:
            kept.append(line)
    while kept and not kept[-1].strip():
        kept.pop()
    body = "\n".join(kept) + "\n"
    if not new:
        return body
    return f"{body}\n{MARKER}\n{dump(new)}"
