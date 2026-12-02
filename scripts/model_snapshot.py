# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Chuỗi migration của gói sinh từ mô hình (ADR 0088). Mỗi lần đổi model.yaml để lại một bản chụp
# schema/model/v<N>.yaml: mô hình lúc đó, phiên bản bộ sinh và mẫu, tên và băm sha256 của migration sinh từ
# nó. Migration đầu tạo bảng (scripts/model_sql.py); mỗi migration sau sinh từ hiệu của hai bản chụp liền nhau
# (scripts/model_evolve.py). Đổi chỉ nhãn hay quyền thì bản chụp không có migration. scripts/model_gen.py
# sinh lại cả chuỗi từ bản chụp để so từng byte; migration đã có không bao giờ bị ghi lại.

import datetime
import glob
import hashlib
import os

import model_evolve
import model_sql
import yaml

SNAPSHOTS = "schema/model"
MIGRATIONS = "schema/migrations"


def dump(data: object) -> str:
    return yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=110, default_flow_style=False)


def snapshot_path(version: int) -> str:
    return f"{SNAPSHOTS}/v{version}.yaml"


def migration_name(stamp: str, version: int) -> str:
    return f"{stamp}_model_v{version}.sql"


def load(package: str) -> list[dict]:
    """Bản chụp của gói theo phiên bản mô hình tăng dần."""
    found = []
    for path in glob.glob(os.path.join(package, SNAPSHOTS, "v*.yaml")):
        try:
            with open(path, encoding="utf-8") as file:
                found.append(yaml.safe_load(file))
        except (OSError, yaml.YAMLError) as error:
            raise SystemExit(f"{path}: không đọc được bản chụp ({error}). Lấy lại tệp từ git.") from error
    return sorted(found, key=lambda s: s["model"]["model_version"])


def legacy_stamp(package: str) -> str | None:
    """Dấu thời gian của migration đã sinh trước khi có bản chụp (bộ sinh bản đầu)."""
    found = sorted(glob.glob(os.path.join(package, MIGRATIONS, "*_model_v*.sql")))
    return os.path.basename(found[0])[:14] if found else None


def migration_text(prev: dict | None, snap: dict, templates: dict, header) -> str:
    model = snap["model"]
    head = header(model, {"version": snap["templates"]}, "--", snap["generator"])
    if prev is None:
        return head + "\n" + model_sql.migration(model, templates)
    found = model_evolve.changes(prev["model"], model, templates)
    before, after = prev["model"]["model_version"], model["model_version"]
    lines = [f"-- Nối tiếp mô hình {before}: hiệu của {snapshot_path(before)} và {snapshot_path(after)}."]
    lines += [
        f"-- Cần kế hoạch, đã xác nhận lúc sinh: {c['text']}" for c in found if c["kind"] == model_evolve.PLAN
    ]
    return head + "\n".join(lines) + "\n\n" + model_evolve.follow_on(found)


def render(snap: dict, header) -> str:
    model = snap["model"]
    note = (
        "# Bản chụp mô hình lúc sinh migration; bộ sinh so bản sau với bản này để sinh migration nối tiếp.\n"
    )
    return header(model, {"version": snap["templates"]}, "#", snap["generator"]) + note + "\n" + dump(snap)


def chain_files(history: list[dict], templates: dict, header) -> dict[str, str]:
    """Migration và bản chụp của cả chuỗi, sinh lại từ bản chụp; băm tính từ migration sinh lại."""
    files = {}
    for index, snap in enumerate(history):
        if snap["migration"]:
            text = migration_text(history[index - 1] if index else None, snap, templates, header)
            files[f"{MIGRATIONS}/{snap['migration']}"] = text
            snap["sha256"] = hashlib.sha256(text.encode()).hexdigest()
        files[snapshot_path(snap["model"]["model_version"])] = render(snap, header)
    return files


def first(model: dict, templates: dict, generator: int, stamp: str) -> dict:
    migration = migration_name(stamp, model["model_version"])
    return {
        "generator": generator,
        "templates": templates["version"],
        "migration": migration,
        "sha256": "",
        "model": model,
    }


def now() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y%m%d%H%M%S")


def next_step(history: list[dict], model: dict, templates: dict, generator: int, stamp: str | None):
    """(bản chụp mới, các thay đổi, lỗi) khi model.yaml khác bản chụp mới nhất."""
    last = history[-1]
    found = model_evolve.changes(last["model"], model, templates)
    problems = [c["text"] for c in found if c["kind"] == model_evolve.REFUSE]
    want = last["model"]["model_version"] + 1
    if model["model_version"] != want:
        problems.append(f"model.yaml khác bản chụp v{want - 1}: đặt model_version: {want}.")
    has_sql = any(c["up"] for c in found)
    stamps = [s["migration"][:14] for s in history if s["migration"]]
    stamp = stamp or now()
    # Bản chụp không có migration thì không có dấu thời gian nào phải so.
    if has_sql and stamp <= max(stamps):
        problems.append(
            f"Dấu thời gian {stamp} phải sau migration cuối ({max(stamps)}), không thì dbmate --strict "
            "từ chối. Đặt TIMESTAMP= lớn hơn."
        )
    snap = first(model, templates, generator, stamp)
    if not has_sql:
        snap = {k: v for k, v in snap.items() if k != "sha256"} | {"migration": None}
    return snap, found, problems
