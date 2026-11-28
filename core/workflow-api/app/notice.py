# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Câu chữ của thông báo trong ứng dụng (ADR 0073), gói khai ngay trong BPMN bằng thuộc tính của không gian tên
# Mortise, như cờ niêm phong (seal.py): `mortise:notify` trên userTask là câu cho người làm bước, trên
# endEvent là câu cho người lập khi hồ sơ kết thúc ở đó; `mortise:notify-initiator` trên userTask là câu cho
# người lập khi hồ sơ sang bước đó. Thiếu thì dùng câu mặc định ghép từ tên nút. Câu chỉ lấy từ BPMN, không từ
# biến của hồ sơ: biến có thể chứa ý kiến hay quyết định mà người lập không được thấy (ADR 0032). Hàm thuần,
# chỉ dùng thư viện chuẩn, không import tương đối: flowable.py dùng khi đọc định nghĩa,
# scripts/check-workflow-steps.py nạp theo đường dẫn để `make check-fast` từ chối câu sai trước khi deploy.

import xml.etree.ElementTree as ET

BPMN = "{http://www.omg.org/spec/BPMN/20100524/MODEL}"
MORTISE = "https://mortise-dx/bpmn"
NOTIFY = f"{{{MORTISE}}}notify"
NOTIFY_INITIATOR = f"{{{MORTISE}}}notify-initiator"
# Cùng giới hạn với cột title của core.notifications; dài hơn thì CSDL từ chối cả lần ghi.
MAX_LENGTH = 300


def process_texts(process: ET.Element) -> dict[str, dict[str, str]]:
    """id nút -> {"notify": ..., "initiator": ...} đã khai trong một <process>. Ném ValueError nếu câu rỗng,
    quá dài hay `mortise:notify-initiator` nằm ngoài userTask."""
    found: dict[str, dict[str, str]] = {}
    for tag, allowed in (("userTask", (NOTIFY, NOTIFY_INITIATOR)), ("endEvent", (NOTIFY,))):
        for node in process.iter(f"{BPMN}{tag}"):
            texts = {_key(name): _checked(node, name) for name in allowed if node.get(name) is not None}
            if node.get(NOTIFY_INITIATOR) is not None and tag != "userTask":
                raise ValueError(
                    f'mortise:notify-initiator chỉ khai trên userTask, không trên "{node.get("id")}"'
                )
            if texts:
                found[node.get("id", "")] = texts
    return found


def texts_of(bpmn: bytes, key: str) -> dict[str, dict[str, str]]:
    """Câu đã khai của quy trình `key` trong BPMN đã deploy; ném ValueError như process_texts."""
    try:
        # BPMN chỉ vào được Flowable qua bộ cài bằng tài khoản quản trị, như decisions.py.
        root = ET.fromstring(bpmn)  # noqa: S314
    except ET.ParseError as error:
        raise ValueError(f"BPMN sai cú pháp: {error}") from error
    process = next((p for p in root.iter(f"{BPMN}process") if p.get("id") == key), None)
    if process is None:
        raise ValueError(f'không có <process id="{key}">')
    return process_texts(process)


def task_title(texts: dict[str, dict[str, str]], step: str, name: str) -> str:
    return texts.get(step, {}).get("notify") or _cut(f"Việc mới: {name}")


def due_title(texts: dict[str, dict[str, str]], step: str, name: str) -> str:
    declared = texts.get(step, {}).get("notify")
    return _cut(f"Sắp đến hạn: {declared or name}")


def step_title(texts: dict[str, dict[str, str]], step: str, name: str) -> str:
    return texts.get(step, {}).get("initiator") or _cut(f"Hồ sơ của bạn đã sang bước: {name}")


def ended_title(texts: dict[str, dict[str, str]], end: str, name: str) -> str:
    return texts.get(end, {}).get("notify") or _cut(f"Hồ sơ của bạn đã kết thúc: {name}")


def _key(attribute: str) -> str:
    return "initiator" if attribute == NOTIFY_INITIATOR else "notify"


def _checked(node: ET.Element, attribute: str) -> str:
    value = (node.get(attribute) or "").strip()
    label = "mortise:notify-initiator" if attribute == NOTIFY_INITIATOR else "mortise:notify"
    if not value or len(value) > MAX_LENGTH:
        raise ValueError(f'{label} của "{node.get("id")}" phải có từ 1 tới {MAX_LENGTH} ký tự')
    return value


def _cut(text: str) -> str:
    # Tên nút trong BPMN không bị giới hạn độ dài; câu mặc định cắt bớt để không vượt cột title.
    return text if len(text) <= MAX_LENGTH else text[: MAX_LENGTH - 1] + "…"
