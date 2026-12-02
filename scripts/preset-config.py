# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Áp và xuất cấu hình giao diện của org trong mẫu cài (overrides, custom_fields, apps; ADR 0075). Hàm thuần
# nằm ở scripts/preset_config.py; tệp này nói chuyện với CSDL của bản cài đang chạy qua psql trong container
# postgres, như scripts/app-deploy.py.
#   apply <mẫu>        scripts/install.sh gọi sau dữ liệu demo: ghi từng dòng bằng INSERT, trigger kiểm
#                      của CSDL (config_overrides_guard, custom_fields_guard, app_states_guard) xét như khi
#                      quản trị org chỉnh trên giao diện; dòng đã có thì giữ nguyên
#   export <tenant> <thư mục> [--rows <tệp JSON>]
#                      make preset-export: đọc ba bảng của tenant gốc (hay tệp JSON cùng dạng, cho
#                      check-fast), ghi vào <thư mục>/preset.yaml; thương hiệu org chỉnh trên trang
#                      "Thương hiệu" (ADR 0108) ghi vào thư mục thương hiệu của mẫu
#   check <preset.yaml>  chỉ tham chiếu của ba khóa (scripts/preset.py check gọi cùng hàm cho mẫu thật);
#                      check-fast đưa ví dụ sai vào đây
#   rows <preset.yaml> <tenant>
#                      in dòng mà export đọc từ CSDL sau khi áp tệp; check-fast dùng để kiểm tệp viết tay đúng
#                      dạng bộ xuất ghi ra

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

import yaml
from preset_config import ROOT, SECTIONS, dependency_order, dump, problems, sections, splice, steps

INSERT = {
    "custom_fields": """
INSERT INTO platform.custom_fields (root_tenant_id, app, source, code, label, kind, choices, required)
VALUES (:'tenant', :'app', :'source', :'code', :'label', :'kind', nullif(:'choices', 'null')::jsonb,
        :'required'::boolean)
ON CONFLICT (root_tenant_id, source, code) DO NOTHING RETURNING 1;""",
    "config_overrides": """
INSERT INTO platform.config_overrides (root_tenant_id, app, item, kind, target, value)
VALUES (:'tenant', :'app', :'item', :'kind', :'target', :'value'::jsonb)
ON CONFLICT ON CONSTRAINT config_overrides_pkey DO NOTHING RETURNING 1;""",
    "app_states": """
INSERT INTO platform.app_states (root_tenant_id, app, enabled)
VALUES (:'tenant', :'app', :'enabled'::boolean)
ON CONFLICT ON CONSTRAINT app_states_pkey DO NOTHING RETURNING 1;""",
}

# Thứ tự trường tùy chỉnh là thứ tự giao diện hiện (created_at rồi code, platform/web/src/customFields.ts).
EXPORT = """
SELECT jsonb_build_object(
  'tenant', (SELECT jsonb_build_object('name', t.name, 'parent', t.parent_id)
             FROM core.tenants t WHERE t.id = :'tenant'),
  'overrides', coalesce((
      SELECT jsonb_agg(jsonb_build_object('app', o.app, 'item', o.item, 'kind', o.kind,
                                          'target', o.target, 'value', o.value))
      FROM platform.config_overrides o WHERE o.root_tenant_id = :'tenant'), '[]'),
  'custom_fields', coalesce((
      SELECT jsonb_agg(jsonb_build_object('app', f.app, 'source', f.source, 'code', f.code, 'label', f.label,
                                          'kind', f.kind, 'choices', f.choices, 'required', f.required)
                       ORDER BY f.source, f.created_at, f.code)
      FROM platform.custom_fields f WHERE f.root_tenant_id = :'tenant'), '[]'),
  'apps', coalesce((SELECT jsonb_object_agg(s.app, s.enabled) FROM platform.app_states s
                    WHERE s.root_tenant_id = :'tenant'), '{}'),
  'installed', coalesce((SELECT jsonb_agg(a.app ORDER BY a.app) FROM platform.apps a), '[]'),
  'branding', (SELECT b.branding FROM core.org_branding b WHERE b.tenant_id = :'tenant'));"""


class SqlError(Exception):
    pass


def psql(sql: str, **params: str) -> str:
    command = ["docker", "compose", "exec", "-T", "postgres", "psql", "-qAtX", "-v", "ON_ERROR_STOP=1"]
    command += ["--username", "hasura", "--dbname", "mortise"]
    for name, value in params.items():
        command += ["-v", f"{name}={value}"]
    # Lệnh cố định; giá trị đi qua biến psql (:'tên') chứ không ghép vào SQL.
    result = subprocess.run(command, input=sql, capture_output=True, text=True, check=False)  # noqa: S603
    if result.returncode != 0:
        # Chỉ giữ thông điệp của trigger, bỏ tiền tố "psql:<stdin>:2: ERROR:" để người đọc thấy ngay lý do.
        raise SqlError(
            result.stderr.strip().split("ERROR:", 1)[-1].strip() or "không chạy được psql; kiểm make ps"
        )
    return result.stdout.strip()


def load_preset(path: Path) -> dict:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as error:
        raise SystemExit(f"Không đọc được {path}: {error}") from error


def apply(name: str) -> int:
    path = ROOT / "presets" / name / "preset.yaml"
    plan = steps(load_preset(path))
    tenants = sorted({columns["tenant"] for _, _, columns in plan})
    try:
        for tenant in tenants:
            # Tenant chưa có thì trigger báo "mục chưa cài cho tenant", sai chỗ; báo đúng lý do trước khi ghi.
            if psql("SELECT parent_id IS NULL FROM core.tenants WHERE id = :'tenant';", tenant=tenant) != "t":
                raise SqlError(
                    f"tenant {tenant} chưa có hay không phải tenant gốc; khai trong tenants của mẫu"
                )
    except SqlError as error:
        raise SystemExit(f"{path}: {error}") from error
    added = kept = 0
    for table, where, columns in plan:
        # value và choices luôn là JSON (nhãn là chuỗi JSON); cột chữ đi nguyên văn.
        params = {
            k: v
            if isinstance(v, str) and k not in ("value", "choices")
            else json.dumps(v, ensure_ascii=False)
            for k, v in columns.items()
        }
        try:
            inserted = psql(INSERT[table], **params)
        except SqlError as error:
            shown = json.dumps({k: v for k, v in columns.items() if k != "tenant"}, ensure_ascii=False)
            hint = "Sửa dòng này rồi chạy lại; dòng đã ghi giữ nguyên."
            raise SystemExit(f"{path}: {where} {shown}: {error}\n{hint}") from error
        added, kept = (added + 1, kept) if inserted else (added, kept + 1)
    print(f"postgres: cấu hình giao diện của mẫu {name}: {added} dòng mới, {kept} dòng đã có giữ nguyên")
    return 0


def rows_from_db(tenant: str) -> dict:
    try:
        rows = json.loads(psql(EXPORT, tenant=tenant))
    except SqlError as error:
        raise SystemExit(f"Không đọc được cấu hình của tenant {tenant}: {error}") from error
    if rows["tenant"] is None:
        raise SystemExit(f"Không có tenant {tenant} trong core.tenants của bản cài này.")
    if rows["tenant"]["parent"] is not None:
        raise SystemExit(
            f"Tenant {tenant} có tenant cha {rows['tenant']['parent']}: chỉ xuất được tenant gốc của org."
        )
    return rows


def new_preset(out: Path, rows: dict) -> str:
    """preset.yaml tối thiểu cho thư mục chưa có mẫu: gói đã cài, thương hiệu đang dùng chép sang brand/."""
    branding = Path(os.environ.get("MORTISE_BRANDING_DIR") or "platform/web/brand")
    source = branding if branding.is_absolute() else ROOT / branding
    if not (source / "branding.json").is_file():
        raise SystemExit(f"Không thấy {source}/branding.json để chép thương hiệu vào {out}/brand.")
    shutil.copytree(source, out / "brand", dirs_exist_ok=True)
    # Header của tệp được tạo, không phải của tệp này.
    # REUSE-IgnoreStart
    head = [
        "# SPDX-FileCopyrightText: 2026 Mortise DX contributors",
        "# SPDX-License-Identifier: Apache-2.0",
        "#",
        "# Mẫu cài do `make preset-export` tạo từ một bản cài đang chạy (ADR 0075). Tenant gốc không do",
        "# `make seed` tạo thì khai thêm trong tenants kèm tài khoản; dữ liệu demo khai trong demo.",
        "",
        "",
    ]
    # REUSE-IgnoreEnd
    body = {
        "name": out.name,
        "title": rows["tenant"]["name"],
        "branding": "brand",
        "packages": dependency_order(rows["installed"]),
    }
    return "\n".join(head) + dump(body)


# Logo tải lên trên trang "Thương hiệu" (ADR 0108); trong mẫu cài nó thành tệp logo.<đuôi> của thư mục thương
# hiệu.
UPLOADED_LOGO = re.compile(r"^/brand/org-logo-[0-9a-f-]{36}\.(png|webp)$")


def fetch_logo(path: str) -> bytes:
    """Logo tải lên đọc qua đường công khai của bản cài đang chạy: nội dung nằm trong kho tệp, không trong
    CSDL."""
    url = (os.environ.get("MORTISE_PUBLIC_URL") or "http://localhost:9080").rstrip("/") + path
    try:
        with urllib.request.urlopen(url, timeout=10) as response:  # noqa: S310 (URL của chính bản cài)
            return response.read()
    except OSError as error:
        raise SystemExit(
            f"Không tải được logo {url}: {error}. Kiểm MORTISE_PUBLIC_URL và make ps."
        ) from error


def export_branding(out: Path, current: dict, branding: dict) -> None:
    """Ghi thương hiệu org đã chỉnh vào thư mục thương hiệu của mẫu: branding.json, và logo tải lên thành
    logo.<đuôi>. Logo là tệp của thư mục thương hiệu bản cài thì chép sang nếu mẫu chưa có. Org chưa chỉnh thì
    hàm không được gọi, mẫu giữ nguyên từng byte."""
    brand = out / current.get("branding", "brand")
    brand.mkdir(parents=True, exist_ok=True)
    logo = branding.get("logo")
    found = UPLOADED_LOGO.match(logo or "")
    if found:
        name = f"logo.{found.group(1)}"
        (brand / name).write_bytes(fetch_logo(logo))
        branding = {**branding, "logo": f"/brand/{name}"}
        # nginx lấy logo.svg, rồi logo.png, logo.webp làm biểu tượng tab của trang đăng nhập: tệp cũ còn lại
        # thì thắng.
        stale = sorted(p.name for p in brand.glob("logo.*") if p.name != name)
        if stale:
            print(
                f"Thư mục {brand} còn {', '.join(stale)}; xóa tay để biểu tượng tab dùng {name}.",
                file=sys.stderr,
            )
    elif isinstance(logo, str) and not (brand / logo.removeprefix("/brand/")).is_file():
        source = Path(os.environ.get("MORTISE_BRANDING_DIR") or "platform/web/brand")
        source = (source if source.is_absolute() else ROOT / source) / logo.removeprefix("/brand/")
        if not source.is_file():
            raise SystemExit(
                f"Logo {logo} của thương hiệu không có trong {source.parent}; tải logo lại trên trang."
            )
        shutil.copy2(source, brand / source.name)
    text = json.dumps(branding, ensure_ascii=False, indent=2) + "\n"
    (brand / "branding.json").write_text(text, encoding="utf-8")
    print(f"Đã ghi thương hiệu org đã chỉnh vào {brand}")


def export(tenant: str, out: Path, rows: dict | None) -> int:
    rows = rows or rows_from_db(tenant)
    target = out / "preset.yaml"
    try:
        out.mkdir(parents=True, exist_ok=True)
        text = target.read_text(encoding="utf-8") if target.is_file() else new_preset(out, rows)
    except OSError as error:
        raise SystemExit(f"Không ghi được vào {out}: {error}") from error
    current = yaml.safe_load(text) or {}
    # Dòng của gói không có trong packages làm mẫu hỏng ở check-fast; bỏ và báo, không âm thầm mở rộng
    # packages.
    known = {*current.get("packages", []), "core"}
    for section in ("overrides", "custom_fields"):
        skipped = sorted({r["app"] for r in rows[section] if r["app"] not in known})
        if skipped:
            print(f"Bỏ {section} của gói không có trong packages: {', '.join(skipped)}", file=sys.stderr)
        rows[section] = [r for r in rows[section] if r["app"] in known]
    skipped = sorted(a for a in rows["apps"] if a not in known)
    if skipped:
        print(f"Bỏ apps của gói không có trong packages: {', '.join(skipped)}", file=sys.stderr)
    rows["apps"] = {a: v for a, v in rows["apps"].items() if a in known}
    written = splice(text, sections(rows, tenant, current))
    # Khóa ngoài ba khóa phải còn nguyên: khối viết tay lạ (ngoặc đóng ở cột 0) mà splice() cắt nhầm thì
    # dừng, không ghi đè tệp.
    others = {k: v for k, v in current.items() if k not in SECTIONS}
    if {k: v for k, v in (yaml.safe_load(written) or {}).items() if k not in SECTIONS} != others:
        raise SystemExit(
            f"{target}: ghi lại ba khóa làm đổi khóa khác của tệp; sửa định dạng tệp rồi chạy lại."
        )
    target.write_text(written, encoding="utf-8")
    print(f"Đã ghi cấu hình giao diện của tenant {tenant} vào {target}")
    if rows.get("branding"):
        export_branding(out, current, rows["branding"])
    return 0


def rows_of(path: Path, tenant: str) -> dict:
    preset = load_preset(path)
    return {
        "overrides": [{"target": "", **r} for r in preset.get("overrides", {}).get(tenant, [])],
        # Câu xuất xếp theo bảng trước, rồi lúc tạo (thứ tự khai trong tệp, vì bộ cài tạo theo thứ tự đó).
        "custom_fields": sorted(
            (
                {"choices": None, "required": False, **r}
                for r in preset.get("custom_fields", {}).get(tenant, [])
            ),
            key=lambda r: r["source"],
        ),
        "apps": preset.get("apps", {}).get(tenant, {}),
        "installed": preset.get("packages", []),
        "tenant": {"name": tenant, "parent": None},
    }


def main() -> int:
    args = sys.argv[1:]
    if len(args) == 2 and args[0] == "apply":
        return apply(args[1])
    if len(args) in (3, 5) and args[0] == "export" and (len(args) == 3 or args[3] == "--rows"):
        rows = json.loads(Path(args[4]).read_text(encoding="utf-8")) if len(args) == 5 else None
        return export(args[1], Path(args[2]), rows)
    if len(args) == 2 and args[0] == "check":
        found = problems(load_preset(Path(args[1])))
        for problem in found:
            print(f"{args[1]}: {problem}", file=sys.stderr)
        return 1 if found else 0
    if len(args) == 3 and args[0] == "rows":
        print(json.dumps(rows_of(Path(args[1]), args[2]), ensure_ascii=False))
        return 0
    raise SystemExit(
        "Cách dùng: preset-config.py apply <mẫu> | export <tenant gốc> <thư mục> [--rows <tệp>] | "
        "rows <preset.yaml> <tenant> | check <preset.yaml>"
    )


if __name__ == "__main__":
    sys.exit(main())
