# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Tách phần dùng được của bản nháp cấu hình gói còn lỗi sau lượt sửa (ADR 0071): bỏ khỏi app.yaml các mục menu
# hay khối có lỗi, bỏ tệp không thuộc mục nào, rồi kiểm lại bằng chính draft_check.check cho tới khi phần còn
# lại hết lỗi. Bỏ một mục có thể làm mục khác trỏ tới nó sai (khối trên trang, khối trong chi tiết dòng,
# record, thẻ số), nên lặp tới khi không còn lỗi; phần trả về vì thế qua mọi bước kiểm mà bản nháp qua được.
# Lỗi ở phần chung của app.yaml (tên gói, lược đồ, menu trống) không thuộc mục nào nên không tách được.
# drafts.py gọi `trim` khi lượt cuối còn lỗi; draft_report.py viết câu trả cho người dùng từ kết quả.

import re
from dataclasses import dataclass

import yaml

from . import draft_check, draft_yaml
from .draft_check import APP_FILE, REPEATED_IDS, Checked, Problem
from .draft_contracts import Contracts

SECTIONS = ("menu", "blocks")
# Vị trí jsonschema ghi cho lỗi trong một mục: $.menu[2] hay $.blocks[0], theo sau là chỗ trong mục đó.
_ENTRY = re.compile(r"\$\.(menu|blocks)\[(\d+)\]")
FOLLOWS = "Mục này bị tách theo vì trỏ tới một mục đã tách ra ở trên."


@dataclass
class SetAside:
    item: str | None
    component: str | None
    files: list[tuple[str, str]]
    reasons: list[str]


@dataclass
class Trimmed:
    files: list[tuple[str, str]]
    checked: Checked
    set_aside: list[SetAside]
    # Lỗi đã làm tách các mục và tệp, theo thứ tự gặp.
    problems: list[Problem]
    total: int
    # Mọi mục đều lỗi: không còn gì dùng được, `files` và `checked` vẫn là của bản nháp ban đầu.
    nothing_left: bool = False


def trim(files: list[tuple[str, str]], checked: Checked, contracts: Contracts) -> Trimmed | None:
    """Phần dùng được của bản nháp; None khi lỗi nằm ở phần chung của app.yaml, không thuộc mục nào."""
    contents: dict[str, str] = {}
    for path, content in files:
        contents.setdefault(path, content)
    app = _app(contents.get(APP_FILE))
    if app is None:
        return None
    total = len(_entries(app))
    result = Trimmed(files, checked, [], [], total)
    follows, rewritten = False, False
    while result.checked.problems:
        blamed, extra = _blame(result.checked.problems, app)
        if blamed is None or not (blamed or extra):
            return None
        _set_aside_files(extra, contents, result)
        _set_aside_items(app, blamed, contents, result, follows)
        app = _without(app, blamed)
        if not any(app.get(section) for section in SECTIONS):
            result.files, result.checked, result.nothing_left = files, checked, True
            return result
        rewritten = rewritten or bool(blamed)
        result.files = _rebuilt(app, contents, rewritten)
        result.checked = draft_check.check(result.files, contracts)
        follows = True
    return result


def _app(content: str | None) -> dict | None:
    if content is None:
        return None
    try:
        app = draft_yaml.load(content)
    except yaml.YAMLError:
        return None
    return app if isinstance(app, dict) else None


def _listed(app: dict, section: str) -> list:
    # menu hay blocks không phải danh sách là lỗi schema ở phần chung (trim trả None); đếm, duyệt nó như danh
    # sách thì lỗi 500.
    listed = app.get(section)
    return listed if isinstance(listed, list) else []


def _entries(app: dict) -> list[tuple[str, int, object]]:
    return [(s, index, entry) for s in SECTIONS for index, entry in enumerate(_listed(app, s))]


def _blame(problems: list[Problem], app: dict) -> tuple[dict | None, list[str]]:
    """Lỗi của từng mục, khóa (mục, vị trí); và các tệp có lỗi không thuộc mục nào. None khi có lỗi chung."""
    entries = _entries(app)
    blamed: dict[tuple[str, int], list[Problem]] = {}
    extra: list[str] = []
    for problem in problems:
        if problem.path == APP_FILE:
            places = _app_places(problem.message, entries)
            if not places:
                return None, []
        else:
            places = [(s, i) for s, i, entry in entries if _config(entry) == problem.path]
            if not places and problem.path not in extra:
                extra.append(problem.path)
        for place in places:
            blamed.setdefault(place, []).append(problem)
    return blamed, extra


def _field(entry: object, key: str) -> object:
    return entry.get(key) if isinstance(entry, dict) else None


def _config(entry: object) -> object:
    return _field(entry, "config")


def _app_places(message: str, entries: list) -> list[tuple[str, int]]:
    if found := _ENTRY.match(message):
        return [(found.group(1), int(found.group(2)))]
    if message.startswith(REPEATED_IDS):
        repeated = set(message.removeprefix(REPEATED_IDS).rstrip(".").split(", "))
        # id sai kiểu (danh sách) không băm được: so bằng _text, id đó không thể nằm trong lời báo id trùng.
        return [(s, i) for s, i, entry in entries if _text(_field(entry, "id")) in repeated]
    return []


def _set_aside_files(paths: list[str], contents: dict[str, str], result: Trimmed) -> None:
    for path in paths:
        mine = [p for p in result.checked.problems if p.path == path]
        result.set_aside.append(SetAside(None, None, _file(contents, path), [p.message for p in mine]))
        result.problems += mine


def _set_aside_items(
    app: dict, blamed: dict, contents: dict[str, str], result: Trimmed, follows: bool
) -> None:
    for section, index, entry in _entries(app):
        problems = blamed.get((section, index))
        if problems is not None:
            result.set_aside.append(_set_aside(entry, problems, contents, follows))
            result.problems += [p for p in problems if p not in result.problems]


def _without(app: dict, blamed: dict) -> dict:
    kept = dict(app)
    for section in SECTIONS:
        listed = _listed(app, section)
        remaining = [entry for index, entry in enumerate(listed) if (section, index) not in blamed]
        # blocks rỗng là sai schema (cần ít nhất một khối): bỏ hẳn khóa thì phần còn lại vẫn đúng.
        if remaining or section == "menu":
            kept[section] = remaining
        else:
            kept.pop(section, None)
    return kept


def _set_aside(entry: object, problems: list[Problem], contents: dict[str, str], follows: bool) -> SetAside:
    fields = entry if isinstance(entry, dict) else {}
    name, component, path = (_text(fields.get(key)) for key in ("id", "component", "config"))
    reasons = _reasons(problems, component)
    # Sau vòng đầu, bỏ mục chỉ làm sai được chỗ trỏ tới mục khác: schema của từng tệp không đổi.
    if follows:
        reasons.append(FOLLOWS)
    return SetAside(name, component, _file(contents, path) if path is not None else [], reasons)


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _reasons(problems: list[Problem], component: str | None) -> list[str]:
    """Câu cho người đọc: lỗi schema đếm theo tệp, lỗi khác (đã là câu tiếng Việt) giữ nguyên kèm tệp."""
    reasons, schema = [], {}
    for problem in problems:
        if problem.message.startswith("$"):
            schema[problem.path] = schema.get(problem.path, 0) + 1
        else:
            reasons.append(f"{problem.path}: {problem.message}")
    for path, count in schema.items():
        form = "app.yaml" if path == APP_FILE else f"cấu hình của {component or 'component này'}"
        reasons.insert(0, f"{path}: sai {count} chỗ so với dạng mà {form} nhận.")
    return reasons


def _file(contents: dict[str, str], path: str) -> list[tuple[str, str]]:
    return [(path, contents[path])] if path in contents else []


def _rebuilt(app: dict, contents: dict[str, str], rewrite: bool) -> list[tuple[str, str]]:
    """app.yaml (viết lại khi đã bỏ mục) và tệp cấu hình của các mục còn lại, đúng chữ mô hình viết."""
    configs = [_config(entry) for _, _, entry in _entries(app)]
    text = yaml.safe_dump(app, allow_unicode=True, sort_keys=False) if rewrite else contents[APP_FILE]
    kept = [(APP_FILE, text)]
    kept += [(path, content) for path, content in contents.items() if path in configs and path != APP_FILE]
    return kept
