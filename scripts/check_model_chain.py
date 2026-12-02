# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần chuỗi migration của bộ kiểm độc lập (scripts/check-model-package.py, ADR 0088). Không dùng chung mã
# với bộ sinh (scripts/model_snapshot.py, scripts/model_evolve.py): tự so hai bản chụp liền nhau rồi đòi
# migration nối tiếp chỉ gồm đúng các câu mà hiệu đó cần, theo một danh sách dạng câu đóng.
#   - bản chụp schema/model/v<N>.yaml liền nhau, bản cuối trùng model.yaml;
#   - migration của bản chụp có băm sha256 đúng như ghi (migration đã áp không bị sửa), mọi migration của
#     gói có bản chụp, dấu thời gian tăng theo phiên bản;
#   - hiệu không có thay đổi luôn bị từ chối (bỏ hay đổi mã thực thể, trường, quan hệ, số đo; đổi kiểu trừ
#     text và long_text; thêm part_of cho thực thể đã có);
#   - mỗi câu trong phần up của migration nối tiếp ứng với một mục của hiệu và ngược lại.

import glob
import hashlib
import os
import re

import yaml
from check_model_sql import up_section

TEXTS = {"text", "long_text"}
ALWAYS_SET = {"boolean", "code"}


def read(path: str):
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


def statements(up: str) -> list[str]:
    return [" ".join(s.split()).lower() for s in up.split(";") if s.strip()]


def parse(statement: str, schema: str) -> tuple | None:
    """Dạng câu được phép trong migration nối tiếp; None khi ngoài danh sách."""
    s = re.escape(schema)
    patterns = [
        ("table", rf"create table {s}\.(\w+) \("),
        ("attach", rf"select (?:core\.audit_attach|platform\.row_version_attach)\('{s}\.(\w+)'\)$"),
        ("attach", rf"select platform\.custom_fields_attach\('{s}\.(\w+)', '[\w-]+'\)$"),
        ("index", rf"create index \w+ on {s}\.(\w+) \(tenant_id, (\w+)\)$"),
        ("column", rf"alter table {s}\.(\w+) add column (\w+) (.*)$"),
        (
            "key",
            rf"alter table {s}\.(\w+) add foreign key \(tenant_id, (\w+)\) references {s}\.(\w+) "
            r"\(tenant_id, id\) on delete restrict$",
        ),
        ("unique", rf"alter table {s}\.(\w+) add unique \(tenant_id, (\w+)\)$"),
        ("not_null", rf"alter table {s}\.(\w+) alter column (\w+) (set|drop) not null$"),
        ("default", rf"alter table {s}\.(\w+) alter column (\w+) set default (.+)$"),
        ("check", rf"alter table {s}\.(\w+) drop constraint (\w+), add constraint (\w+) check \((.*)\)$"),
        ("view", rf"create view {s}\.(\w+) as "),
        ("view_replace", rf"create or replace view {s}\.(\w+) as "),
    ]
    for kind, pattern in patterns:
        if match := re.match(pattern, statement):
            return (kind, *match.groups())
    return None


def by_id(items) -> dict:
    return {item["id"]: item for item in items or []}


class Expect:
    """Các câu mà hiệu giữa hai bản chụp cần, cùng các thay đổi bị cấm."""

    def __init__(self, old: dict, new: dict):
        self.need: set[tuple] = set()
        self.problems: list[str] = []
        self.details: dict[tuple, dict] = {}
        olds, news = by_id(old["entities"]), by_id(new["entities"])
        if old["id"] != new["id"]:
            self.problems.append("đổi mã gói")
        self.problems += [f"bỏ hay đổi mã thực thể {e}" for e in olds if e not in news]
        for eid, entity in news.items():
            if eid not in olds:
                self.new_table(entity)
            else:
                self.entity(olds[eid], entity)
        oldm, newm = by_id(old.get("measures")), by_id(new.get("measures"))
        self.problems += [f"bỏ hay đổi mã số đo {m}" for m in oldm if m not in newm]
        for mid, measure in newm.items():
            choices = self.group_choices(new, measure)
            if mid not in oldm:
                self.need.add(("view", mid))
                self.details[("view", mid)] = {"choices": choices}
            elif {**oldm[mid], "label": ""} != {**measure, "label": ""}:
                self.problems.append(f"đổi cách tính số đo {mid}")
            elif choices != self.group_choices(old, measure):
                # View theo lựa chọn liệt kê lựa chọn; lựa chọn của trường nhóm đổi thì view phải thay theo.
                self.need.add(("view_replace", mid))
                self.details[("view_replace", mid)] = {"choices": choices}

    @staticmethod
    def group_choices(model: dict, measure: dict) -> list[str] | None:
        column = measure.get("group_by", {}).get("field")
        if column is None:
            return None
        entity = by_id(model["entities"]).get(measure["entity"], {})
        field = by_id(entity.get("fields")).get(column) or {}
        return sorted(c["id"] for c in field.get("choices", []))

    def new_table(self, entity: dict) -> None:
        table = entity["id"]
        self.need |= {("table", table), ("attach", table)}
        self.need |= {("index", table, r["id"] + "_id") for r in entity.get("relations", [])}

    def entity(self, old: dict, new: dict) -> None:
        table = new["id"]
        oldr, newr = by_id(old.get("relations")), by_id(new.get("relations"))
        self.problems += [f"bỏ hay đổi mã quan hệ {table}.{r}" for r in oldr if r not in newr]
        for rid, relation in newr.items():
            column = rid + "_id"
            if rid not in oldr:
                if relation["kind"] == "part_of":
                    self.problems.append(f"thêm part_of {table}.{rid} cho thực thể đã có")
                self.add_column(table, column, relation.get("required", False))
                self.need |= {("key", table, column, relation["entity"]), ("index", table, column)}
            elif (oldr[rid]["kind"], oldr[rid]["entity"]) != (relation["kind"], relation["entity"]):
                self.problems.append(f"đổi đích hay loại quan hệ {table}.{rid}")
            elif oldr[rid].get("required", False) != relation.get("required", False):
                self.need.add(("not_null", table, column, "set" if relation.get("required") else "drop"))
        oldf, newf = by_id(old["fields"]), by_id(new["fields"])
        self.problems += [f"bỏ hay đổi mã trường {table}.{f}" for f in oldf if f not in newf]
        for fid, field in newf.items():
            if fid not in oldf:
                self.add_column(table, fid, field.get("required", False) or field["type"] in ALWAYS_SET)
                if field["type"] == "code":
                    self.need.add(("unique", table, fid))
            else:
                self.field(table, oldf[fid], field)

    def add_column(self, table: str, column: str, not_null: bool) -> None:
        self.need.add(("column", table, column))
        self.details[("column", table, column)] = {"not_null": not_null}

    def field(self, table: str, old: dict, new: dict) -> None:
        column = new["id"]
        if old["type"] != new["type"] and {old["type"], new["type"]} != TEXTS:
            self.problems.append(f"đổi kiểu trường {table}.{column} từ {old['type']} sang {new['type']}")
            return
        before, after = old.get("required", False), new.get("required", False)
        if before != after and new["type"] not in ALWAYS_SET:
            self.need.add(("not_null", table, column, "set" if after else "drop"))
        olds = [c["id"] for c in old.get("choices", [])]
        news = [c["id"] for c in new.get("choices", [])]
        if (
            old["type"] != new["type"]
            or set(olds) != set(news)
            or (after and not before and new["type"] in TEXTS)
        ):
            self.need.add(("check", table, column))
            self.details[("check", table, column)] = {"choices": news}
        if old.get("default") != new.get("default"):
            self.need.add(("default", table, column))


def found_key(parsed: tuple, problems: list[str], where: str, expect: Expect, statement: str) -> tuple:
    kind = parsed[0]
    if kind == "column":
        _, table, column, rest = parsed
        want = expect.details.get(("column", table, column))
        if want is not None and want["not_null"] != ("not null" in rest):
            problems.append(
                f"{where}: cột {table}.{column} phải {'' if want['not_null'] else 'không '}NOT NULL"
            )
        return ("column", table, column)
    if kind == "check":
        _, table, dropped, added, expr = parsed
        # Ràng buộc thay phải là CHECK tự đặt tên của chính cột đó, bỏ rồi thêm lại cùng tên.
        named = dropped == added and dropped.startswith(table + "_") and dropped.endswith("_check")
        if not named:
            problems.append(f"{where}: chỉ được thay ràng buộc <bảng>_<cột>_check bằng chính tên đó")
        column = dropped[len(table) + 1 : -len("_check")] if named else dropped
        want = expect.details.get(("check", table, column), {}).get("choices")
        if want and sorted(re.findall(r"'(\w+)'", expr)) != sorted(want):
            problems.append(f"{where}: ràng buộc lựa chọn của {table}.{column} khác mô hình")
        return ("check", table, column)
    if kind == "default":
        return parsed[:3]
    if kind in ("view", "view_replace"):
        want = expect.details.get(parsed, {}).get("choices")
        # Nhóm theo lựa chọn: danh sách VALUES của view phải đúng các lựa chọn của mô hình.
        if want is not None and sorted(re.findall(r"\('(\w+)'\)", statement)) != want:
            problems.append(f"{where}: view {parsed[1]} không liệt kê đúng các lựa chọn của mô hình")
    return parsed


def follow_on_problems(path: str, schema: str, old: dict, new: dict) -> list[str]:
    expect = Expect(old, new)
    problems = [f"{path}: hiệu bản chụp có thay đổi bị cấm: {p}" for p in expect.problems]
    with open(path, encoding="utf-8") as file:
        up = up_section(file.read())
    seen = set()
    for statement in statements(up):
        parsed = parse(statement, schema)
        if parsed is None:
            problems.append(f"{path}: câu ngoài danh sách của migration nối tiếp: {statement[:80]}")
            continue
        key = found_key(parsed, problems, path, expect, statement)
        if key not in expect.need:
            problems.append(f"{path}: câu không ứng với hiệu của bản chụp: {statement[:80]}")
        seen.add(key)
    problems += [f"{path}: thiếu câu cho {' '.join(map(str, k))}" for k in sorted(expect.need - seen)]
    return problems


def chain_problems(package: str, schema: str, migrations: str) -> list[str]:
    snapshots = sorted(
        (read(p) | {"_path": p} for p in glob.glob(os.path.join(package, "schema/model/v*.yaml"))),
        key=lambda s: s["model"]["model_version"],
    )
    if not snapshots:
        return [f"{package}: gói sinh từ mô hình thiếu bản chụp schema/model/v<N>.yaml"]
    problems, used, last_stamp = [], set(), ""
    if snapshots[-1]["model"] != read(os.path.join(package, "model.yaml")):
        problems.append(f"{snapshots[-1]['_path']}: bản chụp cuối khác model.yaml")
    for index, snap in enumerate(snapshots):
        version = snap["model"]["model_version"]
        if not snap["_path"].endswith(f"/v{version}.yaml") or (
            index and version != snapshots[index - 1]["model"]["model_version"] + 1
        ):
            problems.append(f"{snap['_path']}: phiên bản phải liền nhau và trùng tên tệp")
        if not snap.get("migration"):
            continue
        path = os.path.join(package, migrations, snap["migration"])
        used.add(os.path.normpath(path))
        if not os.path.isfile(path) or not snap["migration"].endswith(f"_model_v{version}.sql"):
            problems.append(f"{snap['_path']}: không có migration {snap['migration']} của mô hình {version}")
            continue
        with open(path, "rb") as file:
            if hashlib.sha256(file.read()).hexdigest() != snap.get("sha256"):
                problems.append(f"{path}: băm khác bản chụp; migration đã sinh không được sửa")
        if snap["migration"][:14] <= last_stamp:
            problems.append(f"{path}: dấu thời gian phải sau migration trước")
        last_stamp = snap["migration"][:14]
        if index:
            problems += follow_on_problems(path, schema, snapshots[index - 1]["model"], snap["model"])
    for path in glob.glob(os.path.join(package, migrations, "*_model_v*.sql")):
        if os.path.normpath(path) not in used:
            problems.append(f"{path}: migration của mô hình không có bản chụp nào trỏ tới")
    return problems
