# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Quyền dữ liệu của Hasura khai báo trong repo (core/hasura/, platform/schema/hasura/) là bản gốc; Hasura đang
# chạy là bản sao. Ba lệnh chính:
#   apply  đưa Hasura về đúng tệp: đăng ký bảng còn thiếu, thay quyền và quan hệ sai, bỏ phần không khai
#          (make seed)
#   check  báo lỗi khi Hasura lệch khỏi tệp, kể cả bảng đăng ký mà không khai (make smoke)
#   lint   không cần Hasura: mọi quyền phải lọc theo tenant trong token (make check-fast)
# Thêm `installed`: in tên các gói đã cài, để make install chạy migration của chúng trước seed.
# Không truyền tệp thì dùng mọi tệp *.yaml trong DECLARATIONS, để danh sách tệp chỉ nằm một chỗ, cộng tệp của
# gói (apps/<gói>/hasura/, ADR 0005): lint xét mọi gói; apply và check chỉ xét gói đã cài, tức gói có ít nhất
# một bảng đang đăng ký trong Hasura, vì bảng của gói do scripts/app.sh tạo và gỡ chứ không có sẵn.
# scripts/app.sh gọi với tệp của gói: apply khi cài, untrack (bỏ đăng ký kèm quan hệ và quyền) khi gỡ. Tệp của
# gói chỉ được khai bảng trong lược đồ của gói (database.schema trong app.yaml).
# Trước đây seed chỉ tạo quyền, nên quyền đã có mà sai thì giữ nguyên và không ai biết.
# Hàm (mục `function`, ADR 0080) cũng được quản lý: apply đăng ký và sửa cấu hình, check báo lệch, lint đòi
# hàm nhận phiên của token (session_argument) để tự lọc tenant. Tệp của gói chỉ khai hàm trong lược đồ của gói
# (hàm tìm toàn văn do platform.search_attach sinh, ADR 0093); untrack bỏ đăng ký hàm trước bảng.
# Computed field (mục `computed_fields` của bảng, ADR 0094) cũng được quản lý: cột che dữ liệu cá nhân là
# một hàm SQL nhận dòng của bảng; tệp của gói chỉ trỏ tới hàm trong lược đồ của gói.

import glob
import json
import os
import sys
import urllib.error
import urllib.request

import yaml

KINDS = ("select", "insert", "update", "delete")
DECLARATIONS = ("core/hasura", "platform/schema/hasura")
# Lược đồ mà chỉ tệp trong DECLARATIONS khai; gói không khai được hàm ở đây (load_functions chặn).
OWNED_SCHEMAS = ("core", "platform")
PACKAGE_DECLARATIONS = ("apps/*/hasura",)
TENANT = "X-Hasura-Tenant-Id"


# Phần metadata của một bảng mà script quản lý. Quan hệ được quản lý vì quyền cần đi qua quan hệ (ví dụ chỉ
# thấy phòng của cơ sở mình được phân công). Computed field được quản lý vì vai trò không được đọc cột dữ liệu
# cá nhân chỉ đọc bản đã che qua computed field (ADR 0094), và quyền đọc nhắc tên nó.
RELATIONSHIPS = {"object_relationships": "object", "array_relationships": "array"}
COMPUTED = "computed_fields"
MANAGED = {"table", COMPUTED} | {f"{kind}_permissions" for kind in KINDS} | RELATIONSHIPS.keys()
FUNCTION_KEYS = {"function", "configuration"}


def package_schema(path: str) -> str | None:
    """Lược đồ của gói chứa tệp khai báo (database.schema trong app.yaml); None nếu tệp không thuộc gói."""
    parts = os.path.normpath(path).split(os.sep)
    if len(parts) < 3 or parts[0] != "apps":
        return None
    with open(os.path.join("apps", parts[1], "app.yaml"), encoding="utf-8") as file:
        return yaml.safe_load(file)["database"]["schema"]


def load(files: list[str]) -> dict[tuple[str, str], dict]:
    tables: dict[tuple[str, str], dict] = {}
    for path in files:
        # Tệp của gói chỉ được khai bảng trong lược đồ của chính gói: khai nhầm một bảng của lõi thì apply sẽ
        # cấp quyền trên bảng đó, và untrack khi gỡ gói sẽ bỏ đăng ký nó khỏi Hasura.
        schema = package_schema(path)
        with open(path, encoding="utf-8") as file:
            for entry in yaml.safe_load(file) or []:
                if "function" in entry:
                    continue
                extra = entry.keys() - MANAGED
                if extra:
                    raise SystemExit(
                        f"{path}: {', '.join(sorted(extra))} chưa được hỗ trợ; chỉ khai bảng và quyền"
                    )
                key = (entry["table"]["schema"], entry["table"]["name"])
                if schema is not None and key[0] != schema:
                    raise SystemExit(
                        f"{path}: bảng {key[0]}.{key[1]} nằm ngoài lược đồ của gói ({schema}, theo app.yaml)"
                    )
                if key in tables:
                    raise SystemExit(f"{path}: bảng {key[0]}.{key[1]} đã khai ở tệp khác")
                # Như hàm: computed field trỏ tới hàm của lõi thì gói phụ thuộc vào tên nội bộ của lõi.
                for field in entry.get(COMPUTED) or []:
                    target = ((field.get("definition") or {}).get("function") or {}).get("schema")
                    if schema is not None and target != schema:
                        raise SystemExit(
                            f"{path}: computed field {field.get('name')} của {key[0]}.{key[1]} trỏ tới hàm"
                            f" ngoài lược đồ của gói ({schema})"
                        )
                tables[key] = entry
    return tables


def load_functions(files: list[str]) -> dict[tuple[str, str], dict]:
    """Hàm khai trong tệp, theo (lược đồ, tên). Tệp của gói chỉ khai hàm trong lược đồ của gói."""
    functions: dict[tuple[str, str], dict] = {}
    for path in files:
        schema = package_schema(path)
        with open(path, encoding="utf-8") as file:
            for entry in yaml.safe_load(file) or []:
                if "function" not in entry:
                    continue
                # Như bảng: hàm của lõi khai trong tệp gói thì gỡ gói sẽ bỏ đăng ký hàm của lõi.
                if schema is not None and entry["function"]["schema"] != schema:
                    raise SystemExit(
                        f"{path}: hàm {entry['function']['schema']}.{entry['function']['name']} nằm ngoài"
                        f" lược đồ của gói ({schema}, theo app.yaml)"
                    )
                extra = entry.keys() - FUNCTION_KEYS
                if extra:
                    raise SystemExit(
                        f"{path}: hàm chỉ nhận function và configuration, có thêm {sorted(extra)}"
                    )
                key = (entry["function"]["schema"], entry["function"]["name"])
                if key in functions:
                    raise SystemExit(f"{path}: hàm {key[0]}.{key[1]} đã khai ở tệp khác")
                functions[key] = entry
    return functions


def call(body: dict) -> dict:
    url = os.environ.get("HASURA_URL") or f"http://127.0.0.1:{os.environ.get('HASURA_PORT', '8082')}"
    if not url.startswith(("http://", "https://")):
        raise SystemExit(f"HASURA_URL phải là địa chỉ http(s), nhận: {url}")
    # Địa chỉ đã kiểm là http(s) ở trên.
    request = urllib.request.Request(  # noqa: S310
        f"{url}/v1/metadata",
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "X-Hasura-Admin-Secret": os.environ["HASURA_ADMIN_SECRET"],
        },
    )
    # Một lô có đăng ký hàm và trường tính toán làm Hasura dựng lại toàn bộ schema cache; trên bản cài
    # đang chạy e2e hay vừa gỡ gói, việc đó đã vượt 30 giây (2026-12-01). Hết giờ chờ không có nghĩa lô
    # bị bỏ: chạy lại là đủ, vì mọi lệnh đều so với trạng thái hiện tại trước khi gửi.
    timeout = float(os.environ.get("HASURA_METADATA_TIMEOUT", "120"))
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise SystemExit(f"Hasura từ chối {body['type']}: {error.read().decode()}") from error
    except urllib.error.URLError as error:
        raise SystemExit(f"Không gọi được Hasura tại {url} ({error.reason}); kiểm tra `make ps`.") from error


def default_source() -> dict:
    sources = [s for s in call({"type": "export_metadata", "args": {}})["sources"] if s["name"] == "default"]
    if not sources:
        raise SystemExit(
            "Hasura chưa có nguồn dữ liệu 'default'; kiểm tra HASURA_GRAPHQL_DATABASE_URL trong compose.yaml."
        )
    return sources[0]


def running(source: dict) -> dict[tuple[str, str], dict]:
    return {(t["table"]["schema"], t["table"]["name"]): t for t in source.get("tables", [])}


def running_functions(source: dict) -> dict[tuple[str, str], dict]:
    return {(f["function"]["schema"], f["function"]["name"]): f for f in source.get("functions", [])}


def function_configuration(entry: dict | None) -> dict:
    # Hasura xuất kèm khóa rỗng (custom_root_fields: {}) mà tệp không khai; bỏ đi để không báo lệch giả.
    found = without_nulls((entry or {}).get("configuration") or {})
    return {key: value for key, value in found.items() if value not in ({}, [])}


def function_plan(declared: dict, current: dict, owned: tuple[str, ...] = ()) -> tuple[list[dict], list[str]]:
    """Lệnh đăng ký hàm và mô tả chỗ lệch. Cấu hình khác thì bỏ đăng ký rồi đăng ký lại: Hasura không sửa
    cấu hình tại chỗ. Hàm đăng ký mà không khai chỉ được báo, như bảng, trừ hàm trong lược đồ `owned`: lược đồ
    của lõi chỉ do tệp của lõi khai, nên hàm lõi bỏ khai báo thì bỏ đăng ký. Thiếu bước này, bản cài nâng cấp
    vẫn giữ hàm cũ trên API (platform.file_texts_search trả mọi tệp của tenant, ADR 0093)."""
    actions, drift = [], []
    for key, entry in declared.items():
        function = {"schema": key[0], "name": key[1]}
        want = function_configuration(entry)
        have = function_configuration(current.get(key))
        if key in current and want == have:
            continue
        drift.append(
            f"{key[0]}.{key[1]}: hàm {'khác cấu hình khai báo' if key in current else 'chưa đăng ký'}"
        )
        if key in current:
            actions.append(
                {"type": "pg_untrack_function", "args": {"source": "default", "function": function}}
            )
        args = {"source": "default", "function": function, "configuration": want}
        actions.append({"type": "pg_track_function", "args": args})
    for key in sorted(current.keys() - declared.keys()):
        drift.append(f"{key[0]}.{key[1]}: Hasura đăng ký hàm này nhưng không có trong khai báo")
        if key[0] in owned:
            function = {"schema": key[0], "name": key[1]}
            actions.append(
                {"type": "pg_untrack_function", "args": {"source": "default", "function": function}}
            )
    return actions, drift


def permissions(entry: dict | None, kind: str) -> dict[str, dict]:
    # Thứ tự cột không mang nghĩa, và Hasura xuất khóa không đặt dưới dạng null (ví dụ check của quyền
    # update); chuẩn hóa cả hai để so khớp không báo lệch giả.
    found = {}
    for item in (entry or {}).get(f"{kind}_permissions", []):
        permission = {key: value for key, value in item["permission"].items() if value is not None}
        if isinstance(permission.get("columns"), list):
            permission["columns"] = sorted(permission["columns"])
        # Hasura có thể xuất computed_fields rỗng ở quyền không khai nó; rỗng và không khai là một.
        if COMPUTED in permission:
            fields = sorted(permission.pop(COMPUTED) or [])
            if fields:
                permission[COMPUTED] = fields
        found[item["role"]] = permission
    return found


def without_nulls(value: object) -> object:
    # Hasura xuất kèm khóa không đặt dưới dạng null (ví dụ insertion_order của quan hệ khai tay); bỏ đi để so
    # khớp với tệp khai báo không báo lệch giả.
    if isinstance(value, dict):
        return {k: without_nulls(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [without_nulls(v) for v in value]
    return value


def relationships(entry: dict | None, part: str) -> dict[str, dict]:
    return {item["name"]: without_nulls(item["using"]) for item in (entry or {}).get(part, [])}


def computed_fields(entry: dict | None) -> dict[str, dict]:
    return {item["name"]: without_nulls(item) for item in (entry or {}).get(COMPUTED) or []}


def computed_actions(key: tuple[str, str], entry: dict, current: dict) -> tuple[list, list, list]:
    """Lệnh bỏ và thêm computed field của một bảng để khớp khai báo, kèm mô tả chỗ lệch. Hasura không sửa
    computed field tại chỗ: khác thì bỏ rồi thêm lại."""
    table = {"schema": key[0], "name": key[1]}
    drops, adds, drift = [], [], []
    want, have = computed_fields(entry), computed_fields(current.get(key))
    for name in sorted(want.keys() | have.keys()):
        if want.get(name) == have.get(name):
            continue
        drift.append(f"{key[0]}.{key[1]}: computed field {name} khác khai báo")
        args = {"source": "default", "table": table, "name": name}
        if name in have:
            drops.append({"type": "pg_drop_computed_field", "args": args | {"cascade": True}})
        if name in want:
            field = want[name]
            add = args | {"definition": field["definition"]}
            if field.get("comment"):
                add["comment"] = field["comment"]
            adds.append({"type": "pg_add_computed_field", "args": add})
    return drops, adds, drift


def relationship_actions(key: tuple[str, str], entry: dict, current: dict) -> tuple[list, list, list]:
    """Lệnh bỏ và tạo quan hệ của một bảng để khớp khai báo, kèm mô tả chỗ lệch."""
    table = {"schema": key[0], "name": key[1]}
    drops, creates, drift = [], [], []
    for part, kind in RELATIONSHIPS.items():
        want, have = relationships(entry, part), relationships(current.get(key), part)
        for name in sorted(want.keys() | have.keys()):
            if want.get(name) == have.get(name):
                continue
            drift.append(f"{key[0]}.{key[1]}: quan hệ {name} khác khai báo")
            args = {"source": "default", "table": table}
            if name in have:
                # cascade chỉ kéo theo quyền cùng bảng; quyền ở bảng khác đi qua quan hệ này thì Hasura từ
                # chối cả lô. plan vì vậy bỏ mọi quyền trước khi bỏ quan hệ rồi tạo lại sau.
                drop = args | {"relationship": name, "cascade": True}
                drops.append({"type": "pg_drop_relationship", "args": drop})
            if name in want:
                create = args | {"name": name, "using": want[name]}
                creates.append({"type": f"pg_create_{kind}_relationship", "args": create})
    return drops, creates, drift


def plan(declared: dict, current: dict) -> tuple[list[dict], list[str]]:
    """Các lệnh metadata đưa Hasura về đúng khai báo, và mô tả từng chỗ lệch.

    Thứ tự trong lô: đăng ký bảng, bỏ quyền, bỏ computed field, bỏ quan hệ, tạo quan hệ, thêm computed
    field, tạo quyền. Quan hệ trỏ tới bảng khác nên cần mọi bảng đã đăng ký; quyền có thể đi qua quan hệ và
    nhắc tên computed field nên tạo sau chúng và bỏ trước chúng.
    """
    tracks, rel_drops, rel_creates, drift = [], [], [], []
    field_drops, field_adds = [], []
    for key, entry in declared.items():
        if key not in current:
            table = {"schema": key[0], "name": key[1]}
            tracks.append({"type": "pg_track_table", "args": {"source": "default", "table": table}})
            drift.append(f"{key[0]}.{key[1]}: chưa đăng ký")
        drops, creates, changed = relationship_actions(key, entry, current)
        rel_drops, rel_creates, drift = rel_drops + drops, rel_creates + creates, drift + changed
        drops, adds, changed = computed_actions(key, entry, current)
        field_drops, field_adds, drift = field_drops + drops, field_adds + adds, drift + changed
    # Quyền ở bất kỳ bảng nào cũng có thể đi qua quan hệ sắp bỏ, và Hasura từ chối bỏ quan hệ khi còn quyền
    # như vậy; dựng lại toàn bộ quyền thì không phải dò quyền nào phụ thuộc quan hệ nào. Bỏ computed field với
    # cascade cũng xóa quyền nhắc tên nó, nên cũng dựng lại.
    rebuild = bool(rel_drops or field_drops)
    perm_drops, perm_creates = [], []
    for key, entry in declared.items():
        table = {"schema": key[0], "name": key[1]}
        name = f"{key[0]}.{key[1]}"
        for kind in KINDS:
            want, have = permissions(entry, kind), permissions(current.get(key), kind)
            for role in sorted(want.keys() | have.keys()):
                same = want.get(role) == have.get(role)
                if not same:
                    drift.append(f"{name}: quyền {kind} của vai trò {role} khác khai báo")
                if same and not rebuild:
                    continue
                args = {"source": "default", "table": table, "role": role}
                if role in have:
                    perm_drops.append({"type": f"pg_drop_{kind}_permission", "args": args})
                if role in want:
                    perm_creates.append(
                        {"type": f"pg_create_{kind}_permission", "args": args | {"permission": want[role]}}
                    )
    actions = tracks + perm_drops + field_drops + rel_drops + rel_creates + field_adds + perm_creates
    # Không tự gỡ đăng ký: bảng của gói (khai báo riêng, do bộ cài gói áp) cũng nằm ở đây.
    for key in sorted(current.keys() - declared.keys()):
        drift.append(
            f"{key[0]}.{key[1]}: Hasura đăng ký nhưng không có trong khai báo; khai vào tệp hoặc gỡ đăng ký"
        )
    return actions, drift


def scoped(rule: object) -> bool:
    """Điều kiện có chắc chắn giới hạn trong tenant của token không, xét theo cấu trúc chứ không tìm chuỗi.

    Đúng khi có một nhánh AND (khóa cùng cấp, `_and`, hoặc đi qua quan hệ) so `_eq` với tenant của token.
    `_or`, `_not` và các toán tử khác không được tính: `_or` với một điều kiện luôn đúng sẽ mở mọi tenant dù
    có nhắc tới biến tenant.
    """
    if not isinstance(rule, dict):
        return False
    for key, value in rule.items():
        if key == "_and" and isinstance(value, list) and any(scoped(item) for item in value):
            return True
        if key.startswith("_") or not isinstance(value, dict):
            continue
        if value.get("_eq") == TENANT or scoped({k: v for k, v in value.items() if not k.startswith("_")}):
            return True
    return False


# Điều kiện phải giới hạn trong tenant: filter chọn dòng được đọc, sửa, xóa; check kiểm dòng sau khi thêm hay
# sửa, để không ai đổi cột tenant của dòng sang tenant khác.
RULES = {"select": ("filter",), "insert": ("check",), "update": ("filter", "check"), "delete": ("filter",)}


def lint_functions(functions: dict) -> list[str]:
    # Không nhận phiên thì hàm không biết tenant của người hỏi: nó chỉ lọc được sau khi đã chọn dòng,
    # qua quyền của bảng kết quả, và LIMIT trong hàm có thể toàn là dòng của tenant khác.
    return [
        f"{schema}.{name}: hàm phải khai configuration.session_argument để lọc theo tenant trong token"
        for (schema, name), entry in functions.items()
        if not (entry.get("configuration") or {}).get("session_argument")
    ]


def file_text_problems(schema: str, name: str, entry: dict) -> list[str]:
    """Quan hệ tới chữ nhận dạng phải ghép theo cả tenant lẫn mã tệp (ADR 0092): platform.file_texts không
    có trường gốc cho người dùng, quan hệ là lối duy nhất, và ghép thiếu mã tệp thì một dòng mở chữ của mọi
    tệp."""
    problems = []
    for part in RELATIONSHIPS:
        for item in entry.get(part) or []:
            manual = (item.get("using") or {}).get("manual_configuration") or {}
            if manual.get("remote_table") != {"schema": "platform", "name": "file_texts"}:
                continue
            mapping = manual.get("column_mapping") or {}
            if mapping.get("tenant_id") != "tenant_id" or sorted(mapping.values()) != [
                "file_id",
                "tenant_id",
            ]:
                problems.append(
                    f"{schema}.{name}: quan hệ {item.get('name')} tới platform.file_texts phải ghép "
                    "{tenant_id: tenant_id, <cột tệp>: file_id}"
                )
    return problems


def lint(declared: dict) -> list[str]:
    problems = []
    for (schema, name), entry in declared.items():
        problems += file_text_problems(schema, name, entry)
        for kind, fields in RULES.items():
            for role, permission in permissions(entry, kind).items():
                for field in fields:
                    if not scoped(permission.get(field)):
                        problems.append(
                            f"{schema}.{name}: {field} của quyền {kind}, vai trò {role}, không giới hạn bằng "
                            f"{{<cột>: {{_eq: {TENANT}}}}}"
                        )
    return problems


def declaration_files(folders: tuple[str, ...]) -> list[str]:
    return sorted(f for folder in folders for f in glob.glob(f"{folder}/*.yaml"))


def installed_folders(current: dict) -> list[str]:
    """Thư mục khai báo của các gói đã cài: gói có ít nhất một bảng đang đăng ký trong Hasura. Gói thêm bảng
    ở bản mới vẫn được tính nhờ bảng cũ, dù migration tạo bảng mới chưa chạy."""
    folders = sorted(f for pattern in PACKAGE_DECLARATIONS for f in glob.glob(pattern))
    return [folder for folder in folders if load(declaration_files((folder,))).keys() & current.keys()]


def installed_packages(current: dict) -> list[str]:
    """Tệp khai báo của các gói đã cài."""
    return [f for folder in installed_folders(current) for f in declaration_files((folder,))]


def untrack(declared: dict, current: dict, functions: dict, tracked: dict) -> int:
    # Hàm trả kiểu dòng của bảng nên bỏ đăng ký trước bảng. cascade: quan hệ và quyền trên bảng đi theo, không
    # cần liệt kê lại. Bảng, hàm chưa đăng ký thì bỏ qua, để gỡ lại một gói đã gỡ không lỗi.
    actions = [
        {"type": "pg_untrack_function", "args": {"source": "default", "function": {"schema": s, "name": n}}}
        for (s, n) in functions
        if (s, n) in tracked
    ]
    actions += [
        {
            "type": "pg_untrack_table",
            "args": {"source": "default", "table": {"schema": s, "name": n}, "cascade": True},
        }
        for (s, n) in declared
        if (s, n) in current
    ]
    if actions:
        call({"type": "bulk", "args": actions})
    print(f"hasura: đã bỏ đăng ký {len(actions)} bảng và hàm")
    return 0


def main() -> int:
    if len(sys.argv) < 2 or sys.argv[1] not in {"apply", "check", "lint", "untrack", "installed"}:
        usage = "Cách dùng: hasura-metadata.py apply|check|lint|untrack|installed [tệp khai báo...]"
        print(usage, file=sys.stderr)
        return 2
    mode, files = sys.argv[1], sys.argv[2:]
    if mode == "lint":
        paths = files or declaration_files(DECLARATIONS + PACKAGE_DECLARATIONS)
        declared = load(paths)
        problems = lint(declared) + lint_functions(load_functions(paths))
        print(
            "\n".join(problems) or f"ok -- {len(declared)} bảng, mọi quyền lọc theo tenant", file=sys.stderr
        )
        return 1 if problems else 0
    source = default_source()
    if mode == "apply" and files:
        # Cài lại gói sau migration nối tiếp (ADR 0088): cột mới do dbmate thêm ngoài Hasura, Hasura chưa thấy
        # cho tới khi nạp lại lược đồ, và quyền nhắc tên cột đó bị từ chối. Chỉ khi cài gói, để make seed
        # không chậm thêm.
        call({"type": "reload_metadata", "args": {"reload_sources": True}})
    current = running(source)
    if mode == "installed":
        # Chỉ in tên gói ra stdout để install.sh đọc thẳng.
        print("\n".join(folder.split("/")[1] for folder in installed_folders(current)))
        return 0
    if mode == "untrack":
        if not files:
            print("untrack cần tệp khai báo của gói, để không bỏ đăng ký bảng của lõi.", file=sys.stderr)
            return 2
        return untrack(load(files), current, load_functions(files), running_functions(source))
    paths = files or declaration_files(DECLARATIONS) + installed_packages(current)
    declared = load(paths)
    actions, drift = plan(declared, current)
    # Hàm đăng ký sau bảng: Hasura chỉ nhận hàm khi bảng kết quả đã đăng ký. Gọi với tệp của gói thì chỉ xét
    # hàm của các tệp đó, để cài một gói không báo lệch hàm của lõi.
    functions, tracked = load_functions(paths), running_functions(source)
    if files:
        tracked = {key: value for key, value in tracked.items() if key in functions}
    owned = () if files else OWNED_SCHEMAS
    function_actions, function_drift = function_plan(functions, tracked, owned)
    actions, drift = actions + function_actions, drift + function_drift
    if mode == "check":
        print("\n".join(drift), file=sys.stderr)
        return 1 if drift else 0
    if actions:
        # Một lệnh trong lô lỗi thì cả lô báo lỗi, không lặng lẽ bỏ qua như bulk_keep_going trước đây.
        call({"type": "bulk", "args": actions})
    print(f"hasura: {len(declared)} bảng khớp khai báo ({len(actions)} thay đổi)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
