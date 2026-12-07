# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm khai báo bước (contracts/workflow.schema.json) khớp với BPMN và với chính nó, những luật JSON
# Schema không diễn đạt được: mỗi quy trình có bước người làm thì có đúng một tệp khai báo, mỗi userTask
# có khai báo, không khai bước mà BPMN không có, `id` nút không trùng trong một bước, trường bắt buộc của
# biểu mẫu có trong biểu mẫu. Thiếu bước này, task của bước quên khai báo hiện ra trên bảng việc mà không
# có nút để xử lý. BPMN của gói chỉ được dùng {{tên}} đã khai trong `settings` của app.yaml cùng gói
# (ADR 0019); BPMN của lõi không có settings. Bước đọc bảng phân cấp thẩm quyền phải có dòng gốc khai sẵn
# (scripts/workflow_authorities.py, ADR 0028). Trường mà khai báo của một bước gửi phải khớp formProperty của
# userTask đó (scripts/workflow_fields.py), và biến mà iot-bridge hay nút danh mục gửi lúc khởi tạo không được
# trùng trường của bước (scripts/workflow_starts.py, ADR 0031). Cờ niêm phong `mortise:seal` chỉ là true hay
# false (ADR 0053), `mortise:record` của bước chờ là tên biến, câu thông báo `mortise:notify` có độ dài hợp lệ
# (ADR 0073); các thuộc tính này đọc bằng chính mã của workflow-api. `record` của bước trỏ tới một danh mục
# trong menu của gói (scripts/workflow_records.py, ADR 0111).
# Gọi từ scripts/contracts.sh:
# --bpmn <tệp BPMN...> --steps <tệp khai báo...> [--authorities <bảng phân cấp của lõi...>]
# [--rules <luật ngưỡng của lõi...>] [--catalogs <cấu hình danh mục...>] [--packages <thư mục gói...>]; bảng,
# luật và danh mục của gói đọc từ app.yaml.

import argparse
import importlib.util
import os
import sys
import xml.etree.ElementTree as ET

import workflow_authorities
import workflow_fields
import workflow_records
import workflow_starts
import yaml
from workflow_settings import placeholders

BPMN = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _api_module(name: str):
    """Mã đọc BPMN của workflow-api; seal.py và notice.py chỉ dùng thư viện chuẩn nên nạp được theo đường dẫn.
    Đọc khác workflow-api thì giá trị sai lọt qua đây và quy trình chỉ hỏng (502) khi đã deploy."""
    path = os.path.join(REPO, "core", "workflow-api", "app", f"{name}.py")
    spec = importlib.util.spec_from_file_location(f"workflow_{name}_api", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


seal_api = _api_module("seal")
notice_api = _api_module("notice")


class Unreadable(Exception):
    pass


def parse(bpmn_files: list[str]) -> dict[str, ET.Element]:
    roots = {}
    for path in bpmn_files:
        try:
            # Tệp BPMN nằm trong repo, do người đóng góp viết, không phải dữ liệu từ bên ngoài.
            roots[path] = ET.parse(path).getroot()  # noqa: S314
        except (ET.ParseError, OSError) as error:
            raise Unreadable(f"{path}: không đọc được BPMN ({error})") from error
    return roots


def user_tasks(roots: dict[str, ET.Element]) -> tuple[dict[str, set[str]], list[str]]:
    """Khóa quy trình -> id các userTask, chỉ với quy trình có ít nhất một userTask."""
    found: dict[str, set[str]] = {}
    where: dict[str, str] = {}
    errors = []
    for path, root in roots.items():
        for process in root.iter(f"{BPMN}process"):
            key = process.get("id")
            if not key:
                errors.append(f"{path}: có phần tử <process> không có id")
                continue
            # Flowable chỉ giữ một định nghĩa cho mỗi khóa, nên hai tệp cùng khóa là lỗi, không phải hai nửa.
            if key in where:
                errors.append(f"{path}: quy trình '{key}' đã có ở {where[key]}")
                continue
            where[key] = path
            tasks = {task.get("id") for task in process.iter(f"{BPMN}userTask")}
            if tasks:
                found[key] = tasks
    return found, errors


def read_declaration(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as file:
            declared = yaml.safe_load(file)
    except (yaml.YAMLError, OSError) as error:
        raise Unreadable(f"{path}: không đọc được YAML ({error})") from error
    if not isinstance(declared, dict) or "process" not in declared or "steps" not in declared:
        raise Unreadable(f"{path}: không phải khai báo bước; kiểm lại theo contracts/workflow.schema.json")
    return declared


def declared_steps(declarations: list[str]) -> dict[str, tuple[str, dict]]:
    """Khóa quy trình -> (tệp khai báo, các bước), theo tệp đầu tiên khai quy trình; tệp trùng đã bị báo."""
    found: dict[str, tuple[str, dict]] = {}
    for path in declarations:
        declared = read_declaration(path)
        found.setdefault(declared["process"], (path, declared["steps"]))
    return found


def step_problems(path: str, name: str, step: dict) -> list[str]:
    errors = []
    ids = [action["id"] for action in step["actions"]]
    for duplicate in sorted({i for i in ids if ids.count(i) > 1}):
        errors.append(f"{path}: bước '{name}' có hai nút cùng id '{duplicate}'")
    form = step.get("form", {})
    for field in sorted(set(form.get("required", [])) - set(form.get("properties", {}))):
        errors.append(f"{path}: bước '{name}' bắt buộc trường '{field}' mà biểu mẫu không có")
    return errors


def problems(processes: dict[str, set[str]], declarations: list[str]) -> list[str]:
    errors = []
    seen: dict[str, str] = {}
    for path in declarations:
        declared = read_declaration(path)
        process, steps = declared["process"], declared["steps"]
        for name, step in steps.items():
            errors += step_problems(path, name, step)
        if process in seen:
            errors.append(f"{path}: quy trình '{process}' đã khai ở {seen[process]}")
            continue
        seen[process] = path
        if process not in processes:
            errors.append(f"{path}: không có BPMN nào chứa quy trình '{process}' có bước người làm")
            continue
        for name in sorted(processes[process] - steps.keys()):
            errors.append(f"{path}: thiếu khai báo cho userTask '{name}'")
        for name in sorted(steps.keys() - processes[process]):
            errors.append(f"{path}: khai bước '{name}' mà quy trình '{process}' không có")
    for process in sorted(processes.keys() - seen.keys()):
        errors.append(f"quy trình '{process}' có bước người làm nhưng chưa có tệp khai báo bước")
    return errors


def settings_problems(bpmn_files: list[str]) -> list[str]:
    errors = []
    for path in bpmn_files:
        parts = os.path.normpath(path).split(os.sep)
        declared: dict = {}
        if len(parts) > 2 and parts[0] == "apps":
            with open(os.path.join("apps", parts[1], "app.yaml"), encoding="utf-8") as file:
                declared = yaml.safe_load(file).get("settings") or {}
        with open(path, encoding="utf-8") as file:
            missing = sorted(placeholders(file.read()) - declared.keys())
        if missing:
            errors.append(f"{path}: dùng {', '.join(missing)} mà settings của app.yaml chưa khai")
    return errors


def attribute_problems(roots: dict[str, ET.Element]) -> list[str]:
    errors = []
    for path, root in roots.items():
        for process in root.iter(f"{BPMN}process"):
            try:
                seal_api.seal_flag(process)
                seal_api.wait_records(process)
                notice_api.process_texts(process)
            except ValueError as error:
                errors.append(f"{path}: {error}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bpmn", nargs="*", default=[], required=True)
    parser.add_argument("--steps", nargs="*", default=[], required=True)
    parser.add_argument("--authorities", nargs="*", default=[])
    # Luật ngưỡng và danh mục không thuộc gói nào (của lõi, hay của ví dụ sai); của gói đọc từ app.yaml.
    parser.add_argument("--rules", nargs="*", default=[])
    parser.add_argument("--catalogs", nargs="*", default=[])
    # Thư mục gói có bảng phân cấp phải kiểm dù không có BPMN nào.
    parser.add_argument("--packages", nargs="*", default=[])
    args = parser.parse_args()
    try:
        roots = parse(args.bpmn)
        processes, errors = user_tasks(roots)
        errors += problems(processes, args.steps)
        errors += settings_problems(args.bpmn)
        errors += attribute_problems(roots)
        errors += workflow_authorities.problems(roots, args.authorities, args.packages)
        errors += workflow_fields.problems(roots, declared_steps(args.steps))
        errors += workflow_starts.problems(roots, args.rules, args.catalogs, args.packages)
        errors += workflow_records.problems(args.steps)
    except Unreadable as error:
        errors = [str(error)]
    for error in errors:
        print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
