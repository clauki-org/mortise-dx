# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Gọi REST API của Flowable bằng tài khoản kỹ thuật. Chỉ module này biết đường dẫn và
# định dạng của Flowable; phần còn lại làm việc với dict đơn giản.

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field

import httpx

from .authority import authority_steps, static_groups
from .config import settings
from .decisions import decision_variables
from .fields import step_fields
from .names import node_names
from .notice import texts_of
from .policy import IDEMPOTENCY_VARIABLE, RESERVED_PREFIX, Denied, TaskView
from .seal import records_of, seal_of

log = logging.getLogger("workflow-api.flowable")

_client = httpx.Client(
    base_url=f"{settings.flowable_url}/service",
    auth=(settings.flowable_user, settings.flowable_password),
    timeout=10,
)


def _call(method: str, path: str, **kwargs) -> httpx.Response:
    try:
        response = _client.request(method, path, **kwargs)
    except httpx.HTTPError as error:
        raise Denied(503, f"Không kết nối được Flowable ({error}); kiểm tra `make ps`.") from error
    return response


def _ensure_ok(response: httpx.Response, action: str) -> None:
    if response.is_success:
        return
    try:
        detail = response.json().get("message") or response.text
    except ValueError:
        detail = response.text
    raise Denied(502, f"Flowable từ chối {action} ({response.status_code}): {detail}")


def _as_flowable(variables: dict[str, object]) -> list[dict[str, object]]:
    return [{"name": name, "value": value} for name, value in variables.items()]


def start(key: str, tenant: str, variables: dict[str, object]) -> dict:
    response = _call(
        "POST",
        "/runtime/process-instances",
        json={"processDefinitionKey": key, "tenantId": tenant, "variables": _as_flowable(variables)},
    )
    # Flowable trả 400 khi tenant chưa có quy trình với khóa này.
    if response.status_code == 400:
        raise Denied(404, f"Tenant chưa có quy trình '{key}'.")
    _ensure_ok(response, "khởi tạo quy trình")
    return response.json()


def started_with(
    tenant: str, key: str, initiator: str, idempotency_key: str, *, open_only: bool = False
) -> dict | None:
    """Quy trình `key` mà `initiator` đã khởi tạo với cùng Idempotency-Key.

    Mặc định tính cả quy trình đã kết thúc; open_only thì chỉ tính quy trình còn mở.
    """
    query: dict[str, object] = {
        "tenantId": tenant,
        "processDefinitionKey": key,
        "variables": [
            {"name": name, "value": value, "operation": "equals", "type": "string"}
            for name, value in (("initiator", initiator), (IDEMPOTENCY_VARIABLE, idempotency_key))
        ],
    }
    if open_only:
        query["finished"] = False
    response = _call("POST", "/query/historic-process-instances", json=query)
    _ensure_ok(response, "tìm quy trình đã khởi tạo")
    data = response.json()["data"]
    return data[0] if data else None


# Một trang của truy vấn task, và số trang tối đa cho một lần đọc bảng việc. Chạm trần thì ghi cảnh báo thay
# vì lặng lẽ bỏ task: người vận hành phải biết bảng việc của ai đang thiếu.
PAGE_SIZE = 200
MAX_PAGES = 10


def tasks(tenant: str | None, *, groups: list[str] | None = None, assignee: str | None = None) -> list[dict]:
    """Task đang chờ, đọc hết các trang; tenant None là mọi tenant. Theo `groups` thì chỉ task chưa nhận."""
    # Sắp theo id để các trang không chồng hay sót nhau khi đọc lần lượt.
    query: dict[str, object] = {"includeProcessVariables": True, "sort": "id"}
    if tenant is not None:
        query["tenantId"] = tenant
    if groups is not None:
        query |= {"candidateGroupIn": groups, "unassigned": True}
    if assignee is not None:
        query["assignee"] = assignee
    who = f"tenant {tenant or 'mọi tenant'}, nhóm {groups}, người nhận {assignee}"
    return read_all("/query/tasks", query, "truy vấn task", who)


def read_all(
    path: str, query: dict[str, object], action: str, who: str, *, complete: bool = False
) -> list[dict]:
    """Mọi trang của một truy vấn POST /query/...; `query` phải có `sort` để các trang không chồng nhau.

    `complete`: chạm trần thì từ chối thay vì trả phần đã đọc. Niêm phong cần vậy: băm trên lịch sử thiếu thì
    lần kiểm sau báo lệch dù không ai sửa gì.
    """
    found: list[dict] = []
    for _ in range(MAX_PAGES):
        response = _call("POST", path, json=query | {"start": len(found), "size": PAGE_SIZE})
        _ensure_ok(response, action)
        page = response.json()
        found += page["data"]
        if not page["data"] or len(found) >= page["total"]:
            return found
    if complete:
        raise Denied(
            502, f"{action.capitalize()} ({who}) có {page['total']} dòng, nhiều hơn workflow-api đọc được."
        )
    log.warning("%s (%s) có %s dòng, chỉ đọc %s", action.capitalize(), who, page["total"], len(found))
    return found


def task(task_id: str) -> dict | None:
    response = _call("POST", "/query/tasks", json={"taskId": task_id, "includeProcessVariables": True})
    _ensure_ok(response, "đọc task")
    data = response.json()["data"]
    return data[0] if data else None


def task_view(raw: dict) -> TaskView:
    """Những gì policy.py cần biết về một task đọc bằng task(); hỏi Flowable thêm nhóm ứng viên."""
    variables = {v["name"]: v.get("value") for v in raw.get("variables", [])}
    return TaskView(
        tenant=raw.get("tenantId") or "",
        assignee=raw.get("assignee"),
        candidate_groups=candidate_groups(raw["id"]),
        category=raw.get("category"),
        initiator=variables.get("initiator"),
        # Biến chỉ lõi đặt được (check_variables), nên có biến là bước này lấy vai trò từ bảng phân cấp.
        authority=f"{RESERVED_PREFIX}{raw.get('taskDefinitionKey')}" in variables,
    )


def candidate_groups(task_id: str) -> frozenset[str]:
    response = _call("GET", f"/runtime/tasks/{task_id}/identitylinks")
    _ensure_ok(response, "đọc nhóm ứng viên")
    return frozenset(
        link["group"] for link in response.json() if link["type"] == "candidate" and link["group"]
    )


def claim_and_complete(task_id: str, assignee: str, variables: dict[str, object]) -> None:
    for body in (
        {"action": "claim", "assignee": assignee},
        {"action": "complete", "variables": _as_flowable(variables)},
    ):
        response = _call("POST", f"/runtime/tasks/{task_id}", json=body)
        # 409: task đã được người khác nhận giữa lúc kiểm quyền và lúc nhận.
        if response.status_code == 409:
            raise Denied(409, "Task vừa được người khác nhận.")
        _ensure_ok(response, "xử lý task")


def assign(task_id: str, assignee: str | None, current: str | None) -> None:
    """Giao task cho `assignee`, hay trả về nhóm khi None (ADR 0111).

    Task chưa ai nhận thì dùng claim: hai người cùng giao một lúc thì người sau nhận 409 thay vì ghi đè lặng
    lẽ. Task đã giao thì claim bị Flowable từ chối, nên đổi người hay trả lại bằng PUT, thân có `assignee`
    (null là bỏ người nhận).
    """
    if current is None and assignee is not None:
        response = _call("POST", f"/runtime/tasks/{task_id}", json={"action": "claim", "assignee": assignee})
    else:
        response = _call("PUT", f"/runtime/tasks/{task_id}", json={"assignee": assignee})
    if response.status_code == 409:
        raise Denied(409, "Việc vừa được người khác nhận; tải lại để xem người đang giữ việc.")
    _ensure_ok(response, "giao task")


# Định nghĩa quy trình đã deploy không bao giờ đổi, nên nhớ khóa của nó suốt đời tiến trình.
_process_keys: dict[str, str] = {}


def process_key(definition_id: str) -> str:
    # Mã định nghĩa chỉ có dạng `khóa:phiên bản:id` khi đủ ngắn; Flowable bỏ phần khóa khi mã dài quá
    # 64 ký tự, nên cắt chuỗi sẽ sai với khóa dài. Hỏi thẳng định nghĩa thay vì đoán.
    if definition_id not in _process_keys:
        response = _call("GET", f"/repository/process-definitions/{definition_id}")
        _ensure_ok(response, "đọc định nghĩa quy trình")
        _process_keys[definition_id] = response.json()["key"]
    return _process_keys[definition_id]


def timer_jobs(instance_id: str) -> list[dict]:
    """Hẹn giờ đang chờ của một hồ sơ: elementId là nút BPMN, dueDate là lúc hết hạn."""
    query = {"processInstanceId": instance_id, "start": 0, "size": PAGE_SIZE}
    response = _call("GET", "/management/timer-jobs", params=query)
    _ensure_ok(response, "đọc hẹn giờ")
    # Khóa lọc Flowable không biết bị bỏ qua im lặng (ADR 0032): lọc lại để không ghi hạn của hồ sơ khác.
    return [job for job in response.json()["data"] if job.get("processInstanceId") == instance_id]


def instance(instance_id: str) -> dict | None:
    response = _call("GET", f"/history/historic-process-instances/{instance_id}")
    if response.status_code == 404:
        return None
    _ensure_ok(response, "đọc quy trình")
    return response.json()


def instance_variables(instance_id: str) -> dict[str, object]:
    """Biến của hồ sơ đang chạy; hồ sơ đã kết thúc hay bị xóa thì rỗng."""
    response = _call("GET", f"/runtime/process-instances/{instance_id}/variables")
    if response.status_code == 404:
        return {}
    _ensure_ok(response, "đọc biến của hồ sơ")
    return {v["name"]: v.get("value") for v in response.json()}


@dataclass(frozen=True)
class Definition:
    # Biến quyết định (ADR 0025): người lập không được đặt sẵn.
    decisions: frozenset[str]
    # Bước đọc vai trò từ bảng phân cấp thẩm quyền (ADR 0028).
    authorities: frozenset[str]
    # id của userTask -> trường bước đó ghi (ADR 0031).
    fields: Mapping[str, frozenset[str]] = field(default_factory=dict)
    # id của bước người làm, bước chờ và kết quả -> (loại, tên), cho người lập theo dõi hồ sơ (ADR 0032).
    nodes: Mapping[str, tuple[str, str]] = field(default_factory=dict)
    # Vai trò viết thẳng trong candidateGroups của các bước, để biết ai được xem số hồ sơ (ADR 0035).
    groups: frozenset[str] = frozenset()
    # Quy trình khai mortise:seal="true": niêm phong hồ sơ khi kết thúc (ADR 0053).
    seal: bool = False
    # Câu thông báo gói khai trong BPMN, theo id nút (ADR 0073); thiếu thì notify.py dùng câu mặc định.
    texts: Mapping[str, Mapping[str, str]] = field(default_factory=dict)
    # id bước chờ -> biến mà mortise:record khai; giá trị biến ghi kèm hạn của bước (seal.py).
    records: Mapping[str, str] = field(default_factory=dict)

    @property
    def waits(self) -> frozenset[str]:
        """id các bước chờ (intermediateCatchEvent); chỉ hẹn giờ ở các nút này được ghi hạn (ADR 0053)."""
        return frozenset(node for node, (kind, _) in self.nodes.items() if kind == "wait")

    @property
    def tracked(self) -> bool:
        """Có việc cho workflow-api sau mỗi bước (niêm phong, ghi hạn). Không có thì không gọi thêm Flowable
        hay CSDL, để quy trình khác vẫn chạy khi CSDL lỗi."""
        return self.seal or bool(self.waits)


# Điều lõi cần biết về một định nghĩa, theo mã định nghĩa; định nghĩa đã deploy không đổi nên nhớ suốt đời
# tiến trình. Không nhớ theo khóa quy trình: deploy phiên bản mới thì khóa giữ nguyên mà BPMN có thể khác.
_definitions: dict[str, Definition] = {}


def definition(key: str, tenant: str) -> Definition:
    """Định nghĩa của phiên bản mới nhất của quy trình `key`, tức bản sắp khởi tạo."""
    query = {"key": key, "tenantId": tenant, "latest": "true"}
    response = _call("GET", "/repository/process-definitions", params=query)
    _ensure_ok(response, "đọc định nghĩa quy trình")
    found = response.json()["data"]
    if not found:
        raise Denied(404, f"Tenant chưa có quy trình '{key}'.")
    return _load(found[0]["id"], key)


def definition_of(definition_id: str) -> Definition:
    """Định nghĩa mà một hồ sơ đang chạy, theo processDefinitionId của task.

    Không dùng phiên bản mới nhất: hồ sơ lập trước khi deploy lại vẫn chạy BPMN cũ, với bước và trường của nó.
    """
    return _load(definition_id, process_key(definition_id))


def _load(definition_id: str, key: str) -> Definition:
    if definition_id not in _definitions:
        response = _call("GET", f"/repository/process-definitions/{definition_id}/resourcedata")
        _ensure_ok(response, "đọc BPMN của quy trình")
        # Không đọc được thì từ chối: cho qua là để người lập hay người làm bước khác ghi được quyết định
        # và nội dung của người duyệt, và bước phân cấp không có vai trò.
        try:
            _definitions[definition_id] = Definition(
                decision_variables(response.content, key),
                authority_steps(response.content, key),
                step_fields(response.content, key),
                node_names(response.content, key),
                static_groups(response.content, key),
                seal_of(response.content, key),
                texts_of(response.content, key),
                records_of(response.content, key),
            )
        except ValueError as error:
            reason = f"Không đọc được BPMN của quy trình '{key}' ({error}); deploy lại quy trình."
            raise Denied(502, reason) from error
    return _definitions[definition_id]
