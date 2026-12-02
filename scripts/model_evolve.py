# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đổi mô hình khi đã có dữ liệu (ADR 0088): so hai bản chụp model.yaml, xếp từng thay đổi vào một loại và viết
# phần SQL của migration nối tiếp. Câu SQL lấy từ mục sql và evolve của scripts/model-templates.yaml.
#   add     cộng thêm hay nới lỏng: sinh luôn
#   plan    có thể dừng vì dữ liệu đã có (siết ràng buộc, thêm cột bắt buộc): chỉ sinh khi người vận
#           hành xác nhận
#   refuse  luôn từ chối: đổi mã, đổi kiểu, bỏ thực thể, trường, quan hệ hay số đo
#   note    không đổi lược đồ (nhãn, quyền, giao diện)
# Migration không bao giờ sửa dữ liệu: thay đổi cần kế hoạch dừng nguyên khối khi có dòng vi phạm.
# scripts/model_snapshot.py gọi follow_on() cho từng cặp bản chụp liền nhau.

import model_sql

ADD, PLAN, REFUSE, NOTE = "add", "plan", "refuse", "note"
TEXTS = ("text", "long_text")
# PostgreSQL cắt tên dài hơn 63 ký tự; ràng buộc CHECK của cột tự mang tên <bảng>_<cột>_check.
NAME_LIMIT = 63


def change(kind: str, text: str, up=(), down=(), where: str | None = None, table: str | None = None) -> dict:
    return {"kind": kind, "text": text, "up": list(up), "down": list(down), "where": where, "table": table}


def schema_of(model: dict) -> str:
    return "app_" + model["id"].replace("-", "_")


def by_id(items: list[dict]) -> dict[str, dict]:
    return {item["id"]: item for item in items}


def renamed(old: dict, new: dict, gone: str) -> str | None:
    """Mã mới mang đúng nhãn của mã đã mất: gần như chắc là đổi mã chứ không phải bỏ."""
    label = old[gone].get("label")
    return next((k for k, v in new.items() if k not in old and v.get("label") == label), None)


def removed(old: dict, new: dict, what: str, where: str, why: str) -> list[dict]:
    out = []
    for gone in [k for k in old if k not in new]:
        if other := renamed(old, new, gone):
            text = (
                f"Đổi mã {what} '{where}{gone}' thành '{other}': không cho. Mã là tên trong CSDL; giữ mã cũ, "
                "chỉ đổi nhãn."
            )
        else:
            text = f"Bỏ {what} '{where}{gone}': không cho. {why}"
        out.append(change(REFUSE, text))
    return out


class Diff:
    def __init__(self, old: dict, new: dict, templates: dict):
        self.old, self.new = old, new
        self.sql, self.ev = templates["sql"], templates["evolve"]
        self.schema = schema_of(new)

    def stmt(self, name: str, **values) -> str:
        return self.ev[name].format(schema=self.schema, **values)

    def check_expr(self, field: dict) -> str:
        nonempty = self.sql["nonempty"].format(column=field["id"]) if field.get("required") else ""
        return self.ev["checks"][field["type"]].format(
            column=field["id"],
            nonempty=nonempty if field["type"] in TEXTS else "",
            choices=", ".join(f"'{c['id']}'" for c in field.get("choices", [])),
        )

    def new_entity(self, entity: dict) -> dict:
        names = {"schema": self.schema, "table": entity["id"], "package": self.new["id"]}
        up = model_sql.table_sql(self.sql, self.schema, entity) + [
            x.format(**names) for x in self.sql["attach"]
        ]
        down = [self.sql["detach"].format(**names), self.stmt("down_table", table=entity["id"])]
        return change(ADD, f"Thêm thực thể '{entity['id']}'", up, down)

    def new_field(self, table: str, field: dict) -> dict:
        column = field["id"]
        up = [self.stmt("add_column", table=table, definition=model_sql.field_column(self.sql, field))]
        if field["type"] == "code":
            up.append(self.stmt("add_unique", table=table, column=column))
        down = [self.stmt("down_column", table=table, column=column)]
        filled = field["type"] == "boolean" or "default" in field
        if (field.get("required") or field["type"] == "code") and not filled:
            text = (
                f"Thêm trường bắt buộc '{table}.{column}' vào bảng đã có: migration dừng nếu bảng có dòng. "
                "An toàn hơn: thêm không bắt buộc, điền dữ liệu, rồi đổi sang bắt buộc."
            )
            return change(PLAN, text, up, down, "true", table)
        return change(ADD, f"Thêm trường '{table}.{column}'", up, down)

    def new_relation(self, table: str, relation: dict) -> dict:
        where = f"{table}.{relation['id']}"
        if relation["kind"] == "part_of":
            text = (
                f"Thêm quan hệ part_of '{where}' cho thực thể đã có: không cho, quyền của dòng cũ sẽ đổi "
                "theo dòng cha. Dùng belongs_to."
            )
            return change(REFUSE, text)
        column, required = relation["id"] + "_id", relation.get("required", False)
        names = {"schema": self.schema, "table": table, "column": column, "target": relation["entity"]}
        up = [
            self.stmt(
                "add_column",
                table=table,
                definition=self.sql["relation_column"].format(
                    column=column, nn=" NOT NULL" if required else ""
                ),
            ),
            self.stmt("add_key", table=table, key=self.sql["relation_key"].format(**names)),
            self.sql["index"].format(**names),
        ]
        down = [self.stmt("down_column", table=table, column=column)]
        if required:
            text = (
                f"Thêm quan hệ bắt buộc '{where}' vào bảng đã có: migration dừng nếu bảng có dòng. "
                "An toàn hơn: thêm không bắt buộc, điền dữ liệu, rồi đổi sang bắt buộc."
            )
            return change(PLAN, text, up, down, "true", table)
        return change(ADD, f"Thêm quan hệ '{where}'", up, down)

    def required_change(self, table: str, column: str, before: bool, after: bool, text_type: bool):
        """(câu SQL, điều kiện dòng vi phạm hay None, mô tả) khi đổi bắt buộc; None khi không đổi."""
        if before == after:
            return None
        if not after:
            return self.stmt("drop_not_null", table=table, column=column), None, "bỏ bắt buộc"
        where = f"{column} IS NULL" + (f" OR {column} = ''" if text_type else "")
        return self.stmt("set_not_null", table=table, column=column), where, "đổi sang bắt buộc"

    def field_changes(self, table: str, old: dict, new: dict) -> list[dict]:
        column, where_at = new["id"], f"{table}.{new['id']}"
        if old["type"] != new["type"] and {old["type"], new["type"]} != set(TEXTS):
            text = (
                f"Đổi kiểu trường '{where_at}' từ {old['type']} sang {new['type']}: không cho, dữ liệu cũ "
                "có thể không chuyển được. Thêm trường mới với mã khác, chép dữ liệu sang, giữ trường cũ."
            )
            return [change(REFUSE, text)]
        up, wheres, notes = [], [], []
        before, after = old.get("required", False), new.get("required", False)
        if found := self.required_change(table, column, before, after, new["type"] in TEXTS):
            up.append(found[0])
            wheres += [found[1]] if found[1] else []
            notes.append(found[2])
        olds, news = by_id(old.get("choices", [])), by_id(new.get("choices", []))
        refused = removed(olds, news, "lựa chọn", f"{where_at}.", "")
        if any(c["text"].startswith("Đổi mã") for c in refused):
            return [c for c in refused if c["text"].startswith("Đổi mã")]
        if gone := [k for k in olds if k not in news]:
            wheres.append(f"{column} IN ({', '.join(repr(k) for k in gone)})")
            notes.append(f"bỏ lựa chọn {', '.join(gone)}")
        if added := [k for k in news if k not in olds]:
            notes.append(f"thêm lựa chọn {', '.join(added)}")
        if old["type"] != new["type"]:
            notes.append(f"đổi {old['type']} sang {new['type']}")
            if new["type"] == "text":
                wheres.append(f"length({column}) > 200")
        if old["type"] != new["type"] or gone or added or (after and not before and new["type"] in TEXTS):
            name = f"{table}_{column}_check"
            if len(name) > NAME_LIMIT:
                return [
                    change(
                        REFUSE, f"'{where_at}': tên ràng buộc {name} quá 63 ký tự, bộ sinh không đổi được."
                    )
                ]
            up.append(self.stmt("replace_check", table=table, column=column, check=self.check_expr(new)))
        if old.get("default") != new.get("default"):
            value = f"'{new['default']}'" if "default" in new else "NULL"
            up.append(self.stmt("set_default", table=table, column=column, value=value))
            notes.append("đổi mặc định")
        if not up:
            return []
        text = f"Trường '{where_at}': {', '.join(notes)}"
        if wheres:
            text += ". Migration dừng nếu còn dòng vi phạm"
            return [change(PLAN, text, up, (), " OR ".join(f"({w})" for w in wheres), table)]
        return [change(ADD, text, up)]

    def relation_changes(self, table: str, old: dict, new: dict) -> list[dict]:
        if (old["kind"], old["entity"]) != (new["kind"], new["entity"]):
            text = (
                f"Đổi đích hay loại quan hệ '{table}.{new['id']}': không cho. Thêm quan hệ mới với mã khác."
            )
            return [change(REFUSE, text)]
        column = new["id"] + "_id"
        found = self.required_change(
            table, column, old.get("required", False), new.get("required", False), False
        )
        if found is None or new["kind"] == "part_of":
            return []
        text = f"Quan hệ '{table}.{new['id']}': {found[2]}"
        if found[1]:
            return [
                change(PLAN, text + ". Migration dừng nếu còn dòng trống", [found[0]], (), found[1], table)
            ]
        return [change(ADD, text, [found[0]])]

    def entity_changes(self, old: dict, new: dict) -> list[dict]:
        table = new["id"]
        olds, news = by_id(old.get("relations", [])), by_id(new.get("relations", []))
        why = "Cột còn dữ liệu; migration của gói không xóa cột. Giữ lại, muốn ngừng dùng thì đổi nhãn."
        out = removed(olds, news, "quan hệ", f"{table}.", why)
        for rid, relation in news.items():
            out += (
                [self.new_relation(table, relation)]
                if rid not in olds
                else self.relation_changes(table, olds[rid], relation)
            )
        oldf, newf = by_id(old["fields"]), by_id(new["fields"])
        out += removed(oldf, newf, "trường", f"{table}.", why)
        for fid, field in newf.items():
            out += (
                [self.new_field(table, field)]
                if fid not in oldf
                else self.field_changes(table, oldf[fid], field)
            )
        if old.get("access") != new.get("access"):
            out.append(change(NOTE, f"Đổi quyền của '{table}': chỉ đổi quyền Hasura, không đổi lược đồ"))
        return out

    def measure_changes(self) -> list[dict]:
        olds, news = by_id(self.old.get("measures", [])), by_id(self.new.get("measures", []))
        out = removed(
            olds, news, "số đo", "", "Migration của gói không xóa view; giữ số đo, đổi nhãn nếu cần."
        )
        for mid, measure in news.items():
            if mid not in olds:
                view = self.view(measure)
                out.append(change(ADD, f"Thêm số đo '{mid}'", [view], [self.stmt("down_view", view=mid)]))
            elif {**olds[mid], "label": ""} != {**measure, "label": ""}:
                text = f"Đổi cách tính số đo '{mid}': không cho. Thêm số đo mới với mã khác."
                out.append(change(REFUSE, text))
            elif self.choices_changed(measure):
                # View theo lựa chọn liệt kê lựa chọn trong câu (ADR 0033); thiếu bước này thì dòng mang lựa
                # chọn mới không được đếm. Cùng tên, cùng cột nên thay được view mà không xóa.
                head = self.stmt("replace_view", view=mid)
                up = [head + self.view(measure).split(" AS", 1)[1]]
                out.append(change(ADD, f"Số đo '{mid}': sinh lại view theo lựa chọn mới", up))
        return out

    def view(self, measure: dict) -> str:
        entity = by_id(self.new["entities"])[measure["entity"]]
        return model_sql.measure_sql(self.sql, self.schema, measure, entity)

    def choices_changed(self, measure: dict) -> bool:
        column = measure.get("group_by", {}).get("field")
        fields = [
            by_id(by_id(m["entities"]).get(measure["entity"], {}).get("fields", [])).get(column)
            for m in (self.old, self.new)
        ]
        # Thực thể hay trường đã bỏ thì thay đổi đó đã bị từ chối ở trên.
        if column is None or None in fields:
            return False
        ids = [sorted(c["id"] for c in f.get("choices", [])) for f in fields]
        return ids[0] != ids[1]

    def changes(self) -> list[dict]:
        if self.old["id"] != self.new["id"]:
            return [
                change(REFUSE, "Đổi mã gói: không cho; mã gói là tên lược đồ và bảng theo dõi migration.")
            ]
        olds, news = by_id(self.old["entities"]), by_id(self.new["entities"])
        why = "Bảng còn dữ liệu và nhật ký trỏ tới nó; migration của gói không xóa bảng. Giữ lại, đổi nhãn."
        out = removed(olds, news, "thực thể", "", why)
        out += [self.new_entity(e) for e in self.new["entities"] if e["id"] not in olds]
        for entity in self.new["entities"]:
            if entity["id"] in olds:
                out += self.entity_changes(olds[entity["id"]], entity)
        out += self.measure_changes()
        if not any(c["up"] or c["kind"] == REFUSE for c in out):
            out.append(change(NOTE, "Không đổi lược đồ: chỉ sinh lại quyền, danh mục, biểu mẫu"))
        return out


def changes(old: dict, new: dict, templates: dict) -> list[dict]:
    """Mọi thay đổi từ bản chụp old sang new, theo thứ tự chạy trong migration."""
    return Diff(old, new, templates).changes()


def follow_on(found: list[dict]) -> str:
    """Phần up và down của migration nối tiếp, chưa có header. Phần down chỉ gỡ cái đã thêm."""
    up = ["-- migrate:up"]
    for item in found:
        if item["up"]:
            up += item["up"] + [""]
    down = ["-- migrate:down"]
    if any(item["up"] and not item["down"] for item in found):
        down.append(
            "-- Ràng buộc đã nới hay siết không lùi lại: lùi có thể hỏng vì dữ liệu ghi sau, làm kẹt gỡ gói."
        )
    for item in reversed(found):
        down += item["down"]
    return "\n".join(up + down) + "\n"


def preview(found: list[dict], templates: dict, schema: str) -> str:
    """Câu đếm dòng làm migration dừng, cho người vận hành chạy trên bản cài trước khi xác nhận."""
    lines = []
    for item in found:
        if item["kind"] == PLAN:
            count = templates["evolve"]["count"].format(
                schema=schema, table=item["table"], where=item["where"]
            )
            lines += [f"-- {item['text']}", count]
    return "\n".join(lines)
