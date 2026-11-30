# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm bản nháp cấu hình gói (ADR 0071) theo những luật của `scripts/contracts.sh package` áp được cho một gói
# chỉ gồm app.yaml và cấu hình thành phần: app.yaml theo app.schema.json; mỗi tệp cấu hình theo schema của
# thành phần mà mục menu hay khối trỏ tới nó khai, không theo tên thư mục hay nhãn mô hình tự ghi; id của mục
# menu và khối không trùng (scripts/app-deploy.py); luật giữa các mục (draft_cross.py): khối trên trang, khối
# trong chi tiết dòng, liên kết và thẻ số trỏ tới mục có thật, đúng loại. Thêm: mỗi mục có đúng tệp của nó,
# không có tệp thừa, đường dẫn nằm trong gói. Tệp quy trình, luật, văn bản, bảng thẩm quyền mà app.yaml khai
# không phải lỗi của bản nháp: chúng vào danh sách tệp còn phải viết trước khi cài. Phần cần BPMN, bảng hay
# quyền Hasura của scripts/check-*.py không làm ở đây vì bản nháp chưa có những phần đó. YAML đọc bằng
# draft_yaml.py; drafts.py gọi `check`.

import re
from collections import Counter
from dataclasses import dataclass, field

import yaml
from jsonschema import Draft202012Validator

from . import draft_cross, draft_yaml
from .draft_contracts import Contracts

APP_FILE = "app.yaml"
# Mục của app.yaml chứa danh sách tệp mà bản nháp không viết (scripts/check-app-manifest.py kiểm có thật).
FILE_LISTS = ("workflows", "rules", "knowledge", "authorities")
# Đầu lời báo id trùng; draft_trim.py đọc các id sau nó để tách đúng các mục đó.
REPEATED_IDS = "id trong menu và blocks bị trùng: "


@dataclass(frozen=True)
class Problem:
    path: str
    message: str


@dataclass
class Checked:
    # Thành phần của từng tệp theo app.yaml; app.yaml, tệp thừa và tệp của mục khai thành phần chưa có bản mô
    # tả là None.
    components: dict[str, str | None] = field(default_factory=dict)
    # id mục menu hay khối tới thành phần nó khai, chỉ với thành phần có bản mô tả: lý do chọn tra theo bảng
    # này.
    items: dict[str, str] = field(default_factory=dict)
    # Tệp cấu hình tới id mục menu hay khối trỏ tới nó: giao diện đặt lý do chọn của mục dưới đúng tệp, vì hai
    # mục cùng thành phần thì thành phần không phân biệt được tệp nào của mục nào.
    owners: dict[str, str] = field(default_factory=dict)
    problems: list[Problem] = field(default_factory=list)
    # Tệp app.yaml khai mà bản nháp không có; người dùng viết trước khi cài.
    to_write: list[Problem] = field(default_factory=list)


def check(files: list[tuple[str, str]], contracts: Contracts) -> Checked:
    """Kiểm các tệp (đường dẫn, nội dung YAML) của một bản nháp; trả thành phần của từng tệp và mọi lỗi."""
    result = Checked()
    contents = _contents(files, contracts.path_pattern, result)
    if APP_FILE not in contents:
        result.problems.append(Problem(APP_FILE, "Bản nháp không có app.yaml."))
        return result
    result.components[APP_FILE] = None
    app = _parse(APP_FILE, contents[APP_FILE], result)
    if app is None:
        return result
    _validate(APP_FILE, app, contracts.app_validator, result)
    if not isinstance(app, dict):
        return result
    entries = _entries(app)
    _unique_ids(entries, result)
    items = draft_cross.components_by_id(entries)
    configs = {}
    for label, item in entries:
        config = _check_item(label, item, contents, contracts, result)
        if isinstance(config, dict) and draft_cross.entry_id(item) in items:
            configs[item["id"]] = config
    for path, problem in draft_cross.cross_problems(entries, items, configs, contracts):
        result.problems.append(Problem(path, problem))
    _files_to_write(app, contents, result)
    _extra_files(contents, result)
    return result


def _contents(files: list[tuple[str, str]], path_pattern: str, result: Checked) -> dict[str, str]:
    contents: dict[str, str] = {}
    for path, content in files:
        if path in contents:
            result.problems.append(Problem(path, "Tệp này có hai lần trong bản nháp."))
        elif not re.fullmatch(path_pattern, path):
            result.problems.append(
                Problem(path, "Đường dẫn phải nằm trong thư mục gói, không có đoạn . hay ..")
            )
        else:
            contents[path] = content
    return contents


def _extra_files(contents: dict[str, str], result: Checked) -> None:
    # Tệp chưa có thành phần sau mọi bước trên là tệp không mục menu hay khối nào trỏ tới.
    for path in contents:
        if path not in result.components:
            result.components[path] = None
            result.problems.append(
                Problem(path, "Bản nháp chỉ gồm app.yaml và tệp cấu hình mà menu hay blocks trỏ tới.")
            )


def _entries(app: dict) -> draft_cross.Entries:
    # Mục menu rồi tới khối, như scripts/app_entries.py: khối có cùng dạng và qua cùng bước kiểm.
    found = []
    for section in ("menu", "blocks"):
        listed = app.get(section)
        for index, item in enumerate(listed if isinstance(listed, list) else []):
            if isinstance(item, dict):
                found.append((f"$.{section}[{index}]", item))
    return found


def _unique_ids(entries: draft_cross.Entries, result: Checked) -> None:
    # Chỉ nêu id bị trùng, để lượt sửa biết đổi id nào; mục thiếu id hay id sai kiểu thì schema đã báo.
    counts = Counter(item["id"] for _, item in entries if isinstance(item.get("id"), str))
    repeated = sorted(id_ for id_, count in counts.items() if count > 1)
    if repeated:
        result.problems.append(Problem(APP_FILE, f"{REPEATED_IDS}{', '.join(repeated)}."))


def _check_item(
    label: str, item: dict, contents: dict[str, str], contracts: Contracts, result: Checked
) -> object | None:
    """Kiểm tệp cấu hình của một mục; trả cấu hình đã qua schema, None khi thiếu, không đọc được hay sai."""
    name, path = item.get("component"), item.get("config")
    if not isinstance(name, str) or not isinstance(path, str):
        return None  # app.schema.json đã báo thiếu hay sai kiểu.
    component = contracts.components.get(name)
    if component is None:
        result.problems.append(
            Problem(APP_FILE, f"{label}.component: thành phần {name!r} không có bản mô tả trong contracts/.")
        )
        if path in contents:
            result.components[path] = None
        return None
    if isinstance(item.get("id"), str):
        result.items.setdefault(item["id"], name)
    if path not in contents:
        result.problems.append(
            Problem(path, f"Mục {item.get('id')!r} trỏ tới tệp này nhưng bản nháp không có.")
        )
        return None
    result.components[path] = name
    if isinstance(item.get("id"), str):
        result.owners.setdefault(path, item["id"])
    config = _parse(path, contents[path], result)
    if config is None:
        return None
    before = len(result.problems)
    _validate(path, config, component.validator, result)
    return config if len(result.problems) == before else None


def _files_to_write(app: dict, contents: dict[str, str], result: Checked) -> None:
    for section in FILE_LISTS:
        listed = app.get(section)
        for index, path in enumerate(listed if isinstance(listed, list) else []):
            # Tệp có trong bản nháp thì là tệp thừa (check() báo): bản nháp không viết quy trình hay luật.
            if isinstance(path, str) and path not in contents:
                result.to_write.append(
                    Problem(path, f"app.yaml khai ở {section}[{index}]; viết tệp này trước khi cài.")
                )


def _parse(path: str, content: str, result: Checked) -> object | None:
    try:
        return draft_yaml.load(content)
    except yaml.YAMLError as error:
        result.problems.append(Problem(path, f"Không đọc được YAML: {error}"))
        return None


def _validate(path: str, document: object, validator: Draft202012Validator, result: Checked) -> None:
    for error in sorted(validator.iter_errors(document), key=lambda e: (e.json_path, e.message)):
        result.problems.append(Problem(path, f"{error.json_path}: {error.message}"))
