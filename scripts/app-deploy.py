# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Nạp phần chạy lúc dùng của một gói vào lõi, cho mọi tenant đang có trong core.tenants: deploy BPMN lên
# Flowable, khai báo bước vào platform.workflow_steps, mục menu kèm nội dung tệp cấu hình vào
# platform.menu_items, luật ngưỡng vào core.threshold_rules, văn bản cho trợ lý vào bảng knowledge của
# platform (scripts/app_knowledge.py), bảng phân cấp mặc định vào core.step_authorities, tên, mô tả, gói cần
# (`requires`) và lớp ngữ nghĩa của trợ lý (ADR 0084) vào platform.apps cho trang "Ứng dụng" (ADR 0065),
# nguồn kho lạnh (`archive`) vào core.cold_sources (scripts/app_archive.py, ADR 0087). Sau mỗi lần nạp văn
# bản, tính véc-tơ còn thiếu cho tìm theo nghĩa (scripts/app_embeddings.py, ADR 0080); thiếu mô hình thì
# chỉ in cảnh báo.
# Tám lệnh:
#   install <thư mục gói>   đọc app.yaml (workflows, menu, blocks, rules, knowledge, authorities,
#                           semantics) và <gói>/workflows/*.yaml; app.sh gọi khi cài
#   remove <thư mục gói>    xóa deployment (kèm hồ sơ đang chạy), khai báo bước, menu, luật, văn bản, bảng
#                           phân cấp của gói; gọi khi gỡ
#   workflows --bpmn ... --steps ...   chỉ deploy và nạp khai báo bước; make seed gọi cho quy trình mẫu
#   rules --owner core <tệp> ...       chỉ nạp luật ngưỡng; make seed gọi cho luật mẫu
#   authorities --owner core <tệp> ... chỉ nạp bảng phân cấp; make seed gọi cho quy trình mẫu core-authority
#   knowledge --owner core <tệp> ...   chỉ nạp văn bản; make seed gọi cho văn bản mẫu
#   menu --owner core <tệp menu>       chỉ nạp mọi mục menu liệt kê trong tệp (dạng mục `menu` của app.yaml),
#        [--off-menu]                  kiểm như mục menu của gói; make seed gọi với scripts/core-menu.yaml;
#                                      --off-menu nạp mục mà không đưa lên thanh bên, trang chủ
#   embed                              chỉ tính véc-tơ còn thiếu của mọi đoạn; make assistant-embed gọi, thiếu
#                                      mô hình thì báo lỗi
# Chạy lại không tạo bản trùng: tên deployment mang băm của tệp, nên tệp không đổi thì không deploy lại; bản
# quản trị org lưu bằng trình thiết kế quy trình dựa trên đúng tệp đó cũng được giữ (ADR 0102).
# BPMN của gói có thể chứa {{tên}}: được thay bằng giá trị trong `settings` của app.yaml, ghi đè lúc cài
# bằng biến môi trường APP_SETTINGS (make app-install SETTINGS=tên=giá trị), trước khi băm và deploy
# (ADR 0019).
# Tenant tạo sau khi cài gói chưa có gì cho tới khi chạy lại `make app-install`. Biến môi trường lấy từ .env
# (scripts/app.sh, scripts/seed.sh nạp sẵn); trước lệnh install, scripts/app.sh đã chạy mọi bước kiểm của gói
# (scripts/contracts.sh package), còn `make check-fast` kiểm thêm khóa quy trình không trùng giữa lõi và các
# gói. Gỡ gói xóa theo tệp đang có trong thư mục gói: đổi tên hay bỏ một quy trình khỏi gói thì gỡ gói
# trước, nếu không deployment cũ còn lại trong Flowable.

import argparse
import base64
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET

import app_archive
import app_embeddings
import app_knowledge
import yaml
from app_entries import entries
from workflow_settings import SettingsError, merge, parse_overrides, render

BPMN = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_yaml(path: str) -> dict:
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


def psql(sql: str, **params: str) -> str:
    """Chạy SQL trong CSDL của lõi; giá trị truyền bằng biến psql (:'tên') nên không phải tự thoát chuỗi."""
    command = ["docker", "compose", "exec", "-T", "postgres", "psql", "-qAtX", "-v", "ON_ERROR_STOP=1"]
    command += ["--username", "hasura", "--dbname", "mortise"]
    for name, value in params.items():
        command += ["-v", f"{name}={value}"]
    # Lệnh cố định; tham số là nội dung tệp trong repo, đi qua biến psql chứ không ghép vào SQL.
    result = subprocess.run(command, input=sql, capture_output=True, text=True, check=False)  # noqa: S603
    if result.returncode != 0:
        raise SystemExit(f"PostgreSQL báo lỗi: {result.stderr.strip()}\nKiểm lõi đang chạy: make ps")
    return result.stdout


def tenants() -> list[str]:
    return psql("SELECT id FROM core.tenants ORDER BY id;").split()


def flowable(method: str, path: str, body: bytes | None = None, content_type: str = "") -> dict:
    base = f"http://127.0.0.1:{os.environ.get('FLOWABLE_PORT', '8083')}/flowable-rest/service"
    password = os.environ.get("FLOWABLE_ADMIN_PASSWORD")
    if not password:
        raise SystemExit("Thiếu FLOWABLE_ADMIN_PASSWORD; chạy make env rồi gọi qua make.")
    credentials = base64.b64encode(f"rest-admin:{password}".encode()).decode()
    request = urllib.request.Request(base + path, data=body, method=method)  # noqa: S310
    request.add_header("Authorization", f"Basic {credentials}")
    if content_type:
        request.add_header("Content-Type", content_type)
    try:
        # Địa chỉ cố định 127.0.0.1 ở trên, không lấy từ dữ liệu bên ngoài.
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
            raw = response.read()
    except (urllib.error.URLError, TimeoutError) as error:
        raise SystemExit(f"Flowable {method} {path}: {error}\nKiểm lõi đang chạy: make ps") from error
    return json.loads(raw) if raw else {}


def process_keys(path: str) -> list[str]:
    # Tệp BPMN nằm trong repo, do người đóng góp viết, không phải dữ liệu từ bên ngoài.
    root = ET.parse(path).getroot()  # noqa: S314
    return [process.get("id") for process in root.iter(f"{BPMN}process")]


def is_latest(name: str, keys: list[str], tenant: str) -> bool:
    # workflow-api mở hồ sơ theo khóa quy trình, tức phiên bản mới nhất. Chỉ hỏi "đã có deployment tên này
    # chưa" là chưa đủ: đổi settings A sang B rồi về A thì deployment của A đã có từ trước, bộ cài bỏ qua và
    # in A trong khi hồ sơ mới vẫn chạy B. Vì vậy chỉ bỏ qua khi phiên bản mới nhất của mọi khóa trong tệp
    # thuộc một deployment mang đúng tên này.
    for key in keys:
        query = urllib.parse.urlencode({"key": key, "tenantId": tenant, "latest": "true"})
        latest = flowable("GET", f"/repository/process-definitions?{query}")["data"]
        if not latest:
            return False
        current = flowable("GET", f"/repository/deployments/{latest[0]['deploymentId']}")["name"]
        # Bản quản trị org lưu trên trang "Thiết kế quy trình" mang tên bản của gói nó dựa vào, thêm hậu tố
        # -org- (ADR 0102): tệp của gói không đổi thì giữ bản của org. Tệp của gói đổi thì tên khác, bộ cài
        # deploy bản của gói và bản của org không còn là bản mới nhất.
        if current != name and not re.fullmatch(re.escape(name) + r"-org-[0-9a-f]{12}", current):
            return False
    return True


def deploy(files: list[str], every: list[str], settings: dict[str, str]) -> None:
    # Flowable đặt tên deployment theo tên tệp tải lên (bỏ qua trường deploymentName), nên băm của tệp
    # được gắn vào tên tệp: tệp không đổi thì không tạo phiên bản mới. Băm tính trên tệp đã thay giá trị: đổi
    # settings mà băm theo tệp gốc thì quy trình không được deploy lại và vẫn chạy với giá trị cũ.
    for path in files:
        with open(path, encoding="utf-8") as file:
            try:
                content = render(file.read(), settings, path).encode()
            except SettingsError as error:
                raise SystemExit(str(error)) from error
        stem = os.path.basename(path).removesuffix(".bpmn20.xml")
        name = f"{stem}-{hashlib.sha256(content).hexdigest()[:12]}"
        keys = process_keys(path)
        for tenant in every:
            if is_latest(name, keys, tenant):
                continue
            boundary = uuid.uuid4().hex
            body = (
                (
                    f'--{boundary}\r\nContent-Disposition: form-data; name="tenantId"\r\n\r\n{tenant}\r\n'
                    f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
                    f'filename="{name}.bpmn20.xml"\r\n'
                    "Content-Type: application/xml\r\n\r\n"
                ).encode()
                + content
                + f"\r\n--{boundary}--\r\n".encode()
            )
            flowable("POST", "/repository/deployments", body, f"multipart/form-data; boundary={boundary}")
            print(f"flowable: deploy {name} cho {tenant}")


def undeploy(files: list[str], every: list[str]) -> None:
    # Xóa mọi phiên bản của quy trình, kèm hồ sơ đang chạy và lịch sử (cascade): giữ lại thì Flowable vẫn chạy
    # hồ sơ của một gói không còn bảng, biểu mẫu hay menu nào.
    for key in [key for path in files for key in process_keys(path)]:
        for tenant in every:
            # Một quy trình hiếm khi có tới 1000 phiên bản trong một tenant; vượt thì chạy gỡ lại lần nữa.
            query = urllib.parse.urlencode({"key": key, "tenantId": tenant, "size": 1000})
            definitions = flowable("GET", f"/repository/process-definitions?{query}")["data"]
            for deployment in sorted({definition["deploymentId"] for definition in definitions}):
                flowable("DELETE", f"/repository/deployments/{deployment}?cascade=true")
                print(f"flowable: xóa deployment {deployment} ({key}) của {tenant}")


STEPS_SQL = """
BEGIN;
CREATE TEMP TABLE declaration ON COMMIT DROP AS SELECT :'declaration'::jsonb AS d;
DELETE FROM platform.workflow_steps w USING declaration
WHERE w.process = d->>'process' AND NOT (d->'steps' ? w.step) AND NOT w.designed;
INSERT INTO platform.workflow_steps (tenant_id, process, step, config)
SELECT t.id, d->>'process', s.key, s.value
FROM core.tenants t, declaration, jsonb_each(d->'steps') s
ON CONFLICT (tenant_id, process, step) DO UPDATE SET config = EXCLUDED.config, updated_at = now()
    WHERE platform.workflow_steps.config IS DISTINCT FROM EXCLUDED.config;
COMMIT;
"""


def load_steps(files: list[str]) -> None:
    # Bước không còn trong tệp bị xóa, để chạy lại sau khi sửa tệp cho kết quả như trên dữ liệu trắng; trừ
    # bước do trình thiết kế quy trình thêm (cột designed, ADR 0102), bản của org hay hồ sơ đang chạy cần nó.
    for path in files:
        declaration = load_yaml(path)
        psql(STEPS_SQL, declaration=json.dumps(declaration))
        print(f"postgres: khai báo bước {declaration['process']} từ {path}")


MENU_SQL = """
BEGIN;
CREATE TEMP TABLE item ON COMMIT DROP AS SELECT * FROM jsonb_to_recordset(:'items'::jsonb)
    AS x(item text, position integer, label text, component text, config jsonb, roles text[], icon text,
         on_menu boolean);
DELETE FROM platform.menu_items m WHERE m.app = :'app' AND m.item NOT IN (SELECT item FROM item);
INSERT INTO platform.menu_items
    (tenant_id, app, app_name, item, position, label, component, config, roles, icon, on_menu)
SELECT t.id, :'app', :'app_name', i.item, i.position, i.label, i.component, i.config, i.roles, i.icon,
       i.on_menu
FROM core.tenants t, item i
ON CONFLICT (tenant_id, app, item) DO UPDATE
    SET app_name = EXCLUDED.app_name, position = EXCLUDED.position, label = EXCLUDED.label,
    component = EXCLUDED.component, config = EXCLUDED.config, roles = EXCLUDED.roles, icon = EXCLUDED.icon,
    on_menu = EXCLUDED.on_menu, updated_at = now()
    WHERE (platform.menu_items.app_name, platform.menu_items.position, platform.menu_items.label,
           platform.menu_items.component, platform.menu_items.config, platform.menu_items.roles,
           platform.menu_items.icon, platform.menu_items.on_menu)
        IS DISTINCT FROM
        (EXCLUDED.app_name, EXCLUDED.position, EXCLUDED.label, EXCLUDED.component, EXCLUDED.config,
         EXCLUDED.roles, EXCLUDED.icon, EXCLUDED.on_menu);
COMMIT;
"""


def load_menu(directory: str, app: dict, shown: bool = True) -> None:
    items = [
        {
            "item": entry["id"],
            "position": position,
            "label": entry["label"],
            "component": entry["component"],
            "config": load_yaml(os.path.join(directory, entry["config"])),
            "roles": entry.get("roles") or None,
            "icon": entry.get("icon"),
            # Khối (mục `blocks`, ADR 0061) nằm cùng bảng để trang tìm được nó, nhưng không lên thanh
            # bên; mục menu khai on_menu: false (biểu mẫu mở bằng nút trên trang, ADR 0078) cũng vậy.
            # shown=False: bản cài tắt nhóm mẫu của lõi; mục vẫn có để smoke và trợ lý tìm được theo
            # (app, item).
            "on_menu": shown and position < len(app.get("menu", [])) and entry.get("on_menu", True),
        }
        for position, entry in enumerate(entries(app))
    ]
    # Tên hiển thị của gói là tên nhóm của các mục trên menu (ADR 0044); trình duyệt không đọc được app.yaml.
    psql(MENU_SQL, app=app["id"], app_name=app["name"], items=json.dumps(items))
    print(f"postgres: {len(items)} mục menu và khối của {app['id']}")


# Chỉ sửa dòng đã có, không xóa rồi ghi lại: platform.app_states trỏ về đây với ON DELETE CASCADE,
# xóa thì cài lại gói làm mất lựa chọn tắt của mọi org.
APP_SQL = """
INSERT INTO platform.apps (app, name, description, requires, icon, protected_data, db_schema, semantics)
VALUES (:'app', :'app_name', nullif(:'description', ''),
        coalesce(string_to_array(nullif(:'requires', ''), ','), '{}'), nullif(:'icon', ''),
        :'protected'::boolean, :'db_schema', nullif(:'semantics', '')::jsonb)
ON CONFLICT (app) DO UPDATE
    SET name = EXCLUDED.name, description = EXCLUDED.description, requires = EXCLUDED.requires,
    icon = EXCLUDED.icon, protected_data = EXCLUDED.protected_data, db_schema = EXCLUDED.db_schema,
    semantics = EXCLUDED.semantics, updated_at = now();
"""


def installed_apps() -> set[str]:
    return set(psql("SELECT app FROM platform.apps;").split())


def check_requires(app: dict) -> None:
    """Gói cần (`requires`) phải cài trước: trigger của platform.app_states coi gói chưa cài như gói đang tắt,
    nên gói cài thiếu gói nó cần sẽ không bật lại được sau khi tắt."""
    missing = sorted(set(app.get("requires") or []) - installed_apps())
    if missing:
        raise SystemExit(
            f"Gói {app['id']} cần gói {', '.join(missing)} chưa cài; "
            f"cài trước: make app-install APP={missing[0]}"
        )


def check_icon(app: dict) -> None:
    """Ô chọn ứng dụng hiện biểu tượng của gói cạnh tên: gói mới không lấy biểu tượng của một gói khác đã
    cài, không thì hai mục trông như nhau. Chỉ kiểm khi gói chưa cài hay đổi biểu tượng: cài lại gói đã giữ
    biểu tượng đó (cập nhật bản cài) không bị chặn vì một gói khác cài sau trùng hình. Gói không khai icon
    dùng hình chung."""
    if not app.get("icon"):
        return
    sql = """SELECT app FROM platform.apps WHERE icon = :'icon' AND app <> :'app'
        AND NOT EXISTS (SELECT 1 FROM platform.apps WHERE app = :'app' AND icon = :'icon') ORDER BY app;"""
    owners = psql(sql, icon=app["icon"], app=app["id"]).split()
    if owners:
        raise SystemExit(
            f"Gói {app['id']} khai icon {app['icon']}, trùng biểu tượng của gói đã cài {', '.join(owners)}; "
            "đổi icon trong app.yaml (gói sinh từ mô hình: trong model.yaml rồi chạy make model-gen)."
        )


def load_app(app: dict, directory: str) -> None:
    requires = app.get("requires") or []
    # Dấu phẩy không có trong mã gói (schema: chữ thường, số, gạch ngang), nên ghép bằng dấu phẩy không nhầm.
    description = app.get("description") or ""
    psql(
        APP_SQL,
        app=app["id"],
        app_name=app["name"],
        description=description,
        requires=",".join(requires),
        icon=app.get("icon") or "",
        protected="true" if app.get("protected_data") else "false",
        # Lược đồ của gói giới hạn nguồn dữ liệu của con số (platform.relation_lineage, ADR 0081).
        db_schema=app["database"]["schema"],
        # Lớp ngữ nghĩa cho trợ lý hỏi dữ liệu (ADR 0084), đã đối chiếu với quyền Hasura ở bước kiểm gói.
        semantics=json.dumps(load_yaml(os.path.join(directory, app["semantics"])), ensure_ascii=False)
        if app.get("semantics")
        else "",
    )
    needs = f", cần {', '.join(requires)}" if requires else ""
    print(f"postgres: gói {app['id']} vào platform.apps{needs}")


def check_not_required(app: dict) -> None:
    """Không gỡ gói mà gói đã cài khác cần: gói kia còn đó mà mất phần nó dựa vào."""
    sql = "SELECT app FROM platform.apps WHERE :'app' = ANY (requires) AND app <> :'app' ORDER BY app;"
    users = psql(sql, app=app["id"]).split()
    if users:
        raise SystemExit(f"Gói {', '.join(users)} cần gói {app['id']}; gỡ các gói đó trước.")


RULES_SQL = """
BEGIN;
CREATE TEMP TABLE rule ON COMMIT DROP AS SELECT * FROM jsonb_to_recordset(:'rules'::jsonb)
    AS x(rule text, definition jsonb);
DELETE FROM core.threshold_rules r WHERE r.app = :'app' AND r.rule NOT IN (SELECT rule FROM rule);
INSERT INTO core.threshold_rules (tenant_id, app, rule, definition)
SELECT t.id, :'app', r.rule, r.definition
FROM core.tenants t, rule r
ON CONFLICT (tenant_id, app, rule) DO UPDATE SET definition = EXCLUDED.definition, updated_at = now()
    WHERE core.threshold_rules.definition IS DISTINCT FROM EXCLUDED.definition;
COMMIT;
"""


def load_rules(owner: str, files: list[str]) -> None:
    # Luật không còn trong danh sách bị xóa, như menu, để chạy lại sau khi sửa cho kết quả như trên dữ liệu
    # trắng.
    definitions = [load_yaml(path) for path in files]
    ids = [definition["id"] for definition in definitions]
    if len(ids) != len(set(ids)):
        raise SystemExit(f"Luật ngưỡng của {owner} trùng id ({', '.join(sorted(ids))}).")
    rules = [{"rule": definition["id"], "definition": definition} for definition in definitions]
    psql(RULES_SQL, app=owner, rules=json.dumps(rules))
    print(f"postgres: {len(rules)} luật ngưỡng của {owner}")


# Dòng đã có giữ role và above: dòng do tenant cha sửa phải giữ nguyên khi cài lại gói (ADR 0028). Vì
# vậy đổi vai trò hay ngưỡng mặc định trong tệp không tới role, above của dòng đã nạp, và dòng gói bỏ khỏi
# tệp vẫn còn tới khi gỡ gói; bước không còn trong BPMN thì không quy trình nào đọc dòng đó. Tên bước, mặc
# định và vai trò được chọn thì luôn theo tệp (ADR 0086): "Về mặc định" trên trang phải trả về đúng giá trị
# gói đang khai. Chỉ ghi khi khác, để nhật ký không có dòng cho mỗi lần cài.
AUTHORITIES_SQL = """
BEGIN;
CREATE TEMP TABLE authority ON COMMIT DROP AS SELECT * FROM jsonb_to_recordset(:'rows'::jsonb)
    AS x(process text, step text, title text, rule text, variable text, above numeric, role text, scope text,
         choices text[]);
INSERT INTO core.step_authorities AS s (tenant_id, app, process, step, rule, variable, above, role, scope,
    title, default_role, default_above, choices)
SELECT t.id, :'app', a.process, a.step, a.rule, a.variable, a.above, a.role, coalesce(a.scope, 'tenant'),
    a.title, a.role, a.above, a.choices
FROM core.tenants t, authority a
ON CONFLICT (tenant_id, process, step, rule) DO UPDATE
    SET title = EXCLUDED.title, default_role = EXCLUDED.default_role, default_above = EXCLUDED.default_above,
        choices = EXCLUDED.choices
    WHERE (s.title, s.default_role, s.default_above, s.choices)
        IS DISTINCT FROM (EXCLUDED.title, EXCLUDED.default_role, EXCLUDED.default_above, EXCLUDED.choices);
COMMIT;
"""

# Dòng tenant cha đã đổi sang vai trò mà tệp mới không còn cho chọn: CSDL từ chối cả lần cài (ràng buộc
# step_authorities_choices), nên báo trước từng dòng thay cho lỗi ràng buộc giữa chừng.
CHOICE_DROPPED_SQL = """
SELECT s.tenant_id || ' ' || s.process || ' ' || s.step || ' ' || s.rule || ' ' || s.role
FROM core.step_authorities s
JOIN jsonb_to_recordset(:'rows'::jsonb) AS a(process text, step text, rule text, choices text[])
    ON (s.process, s.step, s.rule) = (a.process, a.step, a.rule)
WHERE a.choices IS NOT NULL AND NOT s.role = ANY (a.choices)
ORDER BY 1;
"""


# Dòng gốc đã nạp mang mã khác mã trong tệp: ON CONFLICT theo mã không bắt được, nên câu INSERT gặp chỉ mục
# một dòng gốc mỗi bước và báo lỗi khó hiểu giữa lúc cài.
ROOT_RENAMED_SQL = """
SELECT DISTINCT s.tenant_id || ' ' || s.process || ' ' || s.step || ' ' || s.rule || ' ' || a.rule
FROM core.step_authorities s
JOIN jsonb_to_recordset(:'rows'::jsonb) AS a(process text, step text, rule text, above numeric)
    ON (s.process, s.step) = (a.process, a.step)
WHERE s.above IS NULL AND a.above IS NULL AND s.rule <> a.rule
ORDER BY 1;
"""


def load_authorities(owner: str, files: list[str]) -> None:
    rows = [
        {"process": table["process"], "step": table["step"], "title": table.get("title")} | row
        for table in (load_yaml(path) for path in files)
        for row in table["rows"]
    ]
    renamed = psql(ROOT_RENAMED_SQL, rows=json.dumps(rows)).split("\n")
    problems = [
        f"tenant {tenant}, bước {step} của {process}: dòng gốc đã nạp có mã '{old}', tệp khai '{new}'"
        for tenant, process, step, old, new in (line.split(" ") for line in renamed if line)
    ]
    dropped = psql(CHOICE_DROPPED_SQL, rows=json.dumps(rows)).split("\n")
    problems += [
        f"tenant {tenant}, dòng {rule} bước {step} của {process}: đang dùng vai trò '{role}', tệp không "
        "còn cho chọn; thêm lại vào choices, hoặc quản trị tenant cha đổi dòng sang vai trò khác trước"
        for tenant, process, step, rule, role in (line.split(" ") for line in dropped if line)
    ]
    if problems:
        raise SystemExit(
            f"Bảng phân cấp của {owner} chưa nạp được:\n  "
            + "\n  ".join(problems)
            + "\nDòng gốc đổi mã: giữ mã cũ trong tệp, hoặc người vận hành xóa mọi dòng của bước đó trong "
            "core.step_authorities (mất dòng tenant cha đã sửa) rồi cài lại."
        )
    psql(AUTHORITIES_SQL, app=owner, rows=json.dumps(rows))
    print(f"postgres: {len(rows)} dòng phân cấp mặc định của {owner} (vai trò, ngưỡng đã có giữ nguyên)")


def read_knowledge(owner: str, files: list[str]) -> list[dict]:
    # Bản nháp chưa soát (ADR 0082) bị bỏ qua dù được liệt kê; make check-fast báo lỗi khi app.yaml có nó.
    for path in filter(app_knowledge.is_draft, files):
        print(f"{path}: bản nháp chưa soát, không nạp; soát rồi đổi tên bỏ .draft")
    documents = [load_yaml(path) for path in files if not app_knowledge.is_draft(path)]
    problems = app_knowledge.problems(documents)
    if problems:
        raise SystemExit(f"Văn bản của {owner} chưa nạp được:\n  " + "\n  ".join(problems))
    return documents


def load_knowledge(owner: str, documents: list[dict]) -> None:
    # Văn bản và đoạn không còn trong danh sách bị xóa, như luật ngưỡng.
    rows, passages = app_knowledge.rows(documents)
    psql(app_knowledge.SQL, app=owner, documents=json.dumps(rows), passages=json.dumps(passages))
    print(f"postgres: {len(rows)} văn bản, {len(passages)} đoạn của {owner}")
    app_embeddings.embed(psql, strict=False)


def check_menu_entry(owner: str, entry: dict) -> None:
    """Kiểm một mục menu nạp ngoài app.yaml (lệnh `menu`) theo các luật mà `make check-fast` và lệnh install
    kiểm cho mục menu của gói: mục này không nằm trong app.yaml nào, nên không bước kiểm nào khác thấy nó."""
    with open(os.path.join(REPO, "contracts", "app.schema.json"), encoding="utf-8") as file:
        schema = json.load(file)
    properties = schema["properties"]["menu"]["items"]["properties"]
    components = properties["component"]["enum"]
    component = entry["component"]
    problems = []
    if not re.search(schema["$defs"]["slug"]["pattern"], entry["id"]):
        problems.append(f"id {entry['id']!r} phải là chữ thường, số, gạch ngang")
    if not re.search(schema["$defs"]["text"]["pattern"], entry["label"]):
        problems.append("label trống")
    if component not in components:
        problems.append(f"component {component!r} không có trong contracts/app.schema.json")
    if "icon" in entry and entry["icon"] not in properties["icon"]["enum"]:
        problems.append(f"icon {entry['icon']!r} không có trong contracts/app.schema.json")
    elif not os.path.isfile(os.path.join(REPO, "contracts", f"{component}.schema.json")):
        # Không có schema thì không kiểm được cấu hình, và giao diện thành nơi đầu tiên báo cấu hình sai.
        problems.append(f"component {component} chưa có contracts/{component}.schema.json")
    if problems:
        raise SystemExit(f"Mục menu {entry['id']} của {owner} chưa nạp được: " + "; ".join(problems))
    script = os.path.join(REPO, "scripts", "contracts.sh")
    # Lệnh cố định trong repo; tên thành phần đã đối chiếu với danh sách trong schema ở trên.
    checked = subprocess.run(  # noqa: S603
        [script, "config", component, os.path.abspath(entry["config"])],
        capture_output=True,
        text=True,
        check=False,
    )
    if checked.returncode != 0:
        output = (checked.stdout + checked.stderr).strip()
        raise SystemExit(f"Mục menu {entry['id']} của {owner}: {entry['config']} sai cấu hình.\n{output}")
    if component == "assistant":
        check_assistant_data(owner, [os.path.abspath(entry["config"])])
    # Văn bản của chủ sở hữu nạp bằng lệnh `knowledge` trước đó, nên đối chiếu với CSDL chứ không với tệp.
    sql = "SELECT DISTINCT document_id FROM platform.knowledge_documents WHERE app = :'app';"
    problems = app_knowledge.menu_problems(".", {"menu": [entry]}, set(psql(sql, app=owner).split()))
    if problems:
        raise SystemExit(f"Mục menu của {owner}: {'; '.join(problems)}; chạy lệnh knowledge trước.")


def check_assistant_data(owner: str, configs: list[str]) -> None:
    """Mục hỏi dữ liệu (ADR 0027): bảng của chủ sở hữu, cột trong quyền đọc của `user`, câu mẫu qua guard.

    Chạy qua scripts/contracts.sh vì kiểm cần graphql-core đúng bản dịch vụ dùng, mà bộ cài chỉ có pyyaml."""
    script = os.path.join(REPO, "scripts", "contracts.sh")
    for path in configs:
        with open(path, encoding="utf-8") as file:
            if "data" not in (yaml.safe_load(file) or {}):
                continue
        # Lệnh cố định trong repo; owner là `core` hay thư mục gói mà chính bộ cài đang đọc.
        checked = subprocess.run(  # noqa: S603
            [script, "assistant-data", owner, path], capture_output=True, text=True, check=False
        )
        if checked.returncode != 0:
            output = (checked.stdout + checked.stderr).strip()
            raise SystemExit(f"Cấu hình trợ lý dữ liệu {path} chưa nạp được:\n{output}")


def package(directory: str) -> tuple[dict, list[str], list[str]]:
    app = load_yaml(os.path.join(directory, "app.yaml"))
    # Kiểm trước khi ghi gì: schema không buộc id menu duy nhất, và trùng id làm câu INSERT báo lỗi khó hiểu
    # sau khi quy trình đã deploy. Khối nằm cùng bảng với mục menu nên id của hai mục cũng không được trùng.
    ids = [entry["id"] for entry in entries(app)]
    if len(ids) != len(set(ids)):
        listed = ", ".join(sorted(ids))
        raise SystemExit(f"{directory}/app.yaml: id trong menu và blocks bị trùng ({listed}).")
    bpmn = [os.path.join(directory, path) for path in app.get("workflows", [])]
    steps = sorted(glob.glob(os.path.join(directory, "workflows", "*.yaml")))
    return app, bpmn, steps


def package_settings(app: dict) -> dict[str, str]:
    try:
        settings = merge(app.get("settings") or {}, parse_overrides(os.environ.get("APP_SETTINGS", "")))
    except SettingsError as error:
        raise SystemExit(str(error)) from error
    # In ra để người cài thấy quy trình chạy với giá trị nào, nhất là khi ghi đè thời hạn cho demo.
    for name, value in sorted(settings.items()):
        print(f"settings: {name} = {value}")
    return settings


def main() -> int:
    parser = argparse.ArgumentParser(description="Nạp quy trình, khai báo bước và menu của gói vào lõi")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("install", "remove"):
        commands.add_parser(name).add_argument("directory")
    workflows = commands.add_parser("workflows")
    workflows.add_argument("--bpmn", nargs="+", required=True)
    workflows.add_argument("--steps", nargs="+", required=True)
    for name in ("rules", "knowledge", "authorities"):
        command = commands.add_parser(name)
        command.add_argument("--owner", required=True)
        command.add_argument("files", nargs="+")
    menu = commands.add_parser("menu")
    menu.add_argument("--owner", required=True)
    menu.add_argument("file")
    menu.add_argument("--off-menu", action="store_true")
    commands.add_parser("embed")
    args = parser.parse_args()
    if args.command == "embed":
        app_embeddings.embed(psql, strict=True)
        return 0

    every = tenants()
    if args.command == "workflows":
        deploy(args.bpmn, every, {})
        load_steps(args.steps)
        return 0
    if args.command == "rules":
        load_rules(args.owner, args.files)
        return 0
    if args.command == "knowledge":
        load_knowledge(args.owner, read_knowledge(args.owner, args.files))
        return 0
    if args.command == "authorities":
        load_authorities(args.owner, args.files)
        return 0
    if args.command == "menu":
        # Mục menu của lõi không có app.yaml; tệp có đúng dạng mục `menu` để dùng chung bộ nạp với gói. Bộ nạp
        # xóa mục không có trong danh sách, nên mọi mục của chủ sở hữu phải nạp trong một lần gọi.
        declared = load_yaml(args.file) or {}
        entries = declared.get("menu") or []
        ids = [entry["id"] for entry in entries]
        if not entries or len(ids) != len(set(ids)):
            raise SystemExit(f"{args.file}: cần ít nhất một mục menu và id không trùng ({', '.join(ids)}).")
        # Không có app.yaml nên tên nhóm trên menu đến từ `name` của chính tệp này, như `name` của gói.
        if not str(declared.get("name") or "").strip():
            raise SystemExit(f"{args.file}: cần `name`, là tên nhóm của các mục này trên menu.")
        for entry in entries:
            check_menu_entry(args.owner, entry)
        load_menu(".", {"id": args.owner, "name": declared["name"], "menu": entries}, shown=not args.off_menu)
        return 0
    app, bpmn, steps = package(args.directory)
    if args.command == "install":
        # Văn bản và cấu hình trợ lý kiểm trước khi ghi gì, như id menu trong package().
        files = [os.path.join(args.directory, path) for path in app.get("knowledge", [])]
        documents = read_knowledge(app["id"], files)
        problems = app_knowledge.menu_problems(
            args.directory, app, {document["id"] for document in documents}
        )
        if problems:
            raise SystemExit(f"{args.directory}/app.yaml: " + "; ".join(problems))
        check_assistant_data(
            os.path.abspath(args.directory),
            [
                os.path.abspath(entry["path"])
                for entry in app_knowledge.assistant_configs(args.directory, app)
            ],
        )
        check_requires(app)
        check_icon(app)
        app_archive.check(psql, app)
        # Bảng phân cấp nạp trước BPMN: quy trình mới đọc bảng ngay khi deploy xong, thiếu dòng thì hồ sơ lập
        # trong khoảng đó bị từ chối.
        load_authorities(
            app["id"], [os.path.join(args.directory, path) for path in app.get("authorities", [])]
        )
        deploy(bpmn, every, package_settings(app))
        load_steps(steps)
        load_menu(args.directory, app)
        load_app(app, args.directory)
        app_archive.load(psql, app)
        load_rules(app["id"], [os.path.join(args.directory, path) for path in app.get("rules", [])])
        load_knowledge(app["id"], documents)
        return 0
    check_not_required(app)
    undeploy(bpmn, every)
    processes = [load_yaml(path)["process"] for path in steps]
    psql(
        "DELETE FROM platform.workflow_steps WHERE process = ANY(string_to_array(:'processes', ','));"
        "DELETE FROM platform.menu_items WHERE app = :'app';"
        "DELETE FROM core.threshold_rules WHERE app = :'app';"
        "DELETE FROM platform.knowledge_passages WHERE app = :'app';"
        "DELETE FROM platform.knowledge_documents WHERE app = :'app';"
        "DELETE FROM core.step_authorities WHERE app = :'app'"
        " OR process = ANY(string_to_array(:'processes', ','));"
        "DELETE FROM core.cold_sources WHERE app = :'app';"
        "DELETE FROM platform.apps WHERE app = :'app';",
        processes=",".join(processes),
        app=app["id"],
    )
    print(
        "postgres: xóa khai báo bước, menu, luật ngưỡng, văn bản, bảng phân cấp, nguồn kho lạnh và "
        "trạng thái bật, tắt của " + app["id"]
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
