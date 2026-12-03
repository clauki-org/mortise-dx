# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# API của trang "Thiết kế quy trình" (ADR 0102): quản trị org xem quy trình của org dưới dạng danh sách
# bước, lưu là deploy phiên bản mới cho mọi đơn vị của org đang có quy trình đó, hay trả về bản của gói. Hồ
# sơ đang chạy giữ phiên bản cũ (Flowable gắn hồ sơ với định nghĩa lúc mở). Chỉ tenant_admin của tenant gốc
# gọi được; mọi lần deploy ghi vào core.process_designs. Hồ sơ mở trên phiên bản mới vẫn qua đúng các kiểm
# tra của main.py: vai trò, đơn vị, bảng phân cấp, người lập không tự duyệt, trường của bước.

import hashlib
import logging
import re
import threading
from typing import Annotated

from fastapi import APIRouter, Body, Depends

from . import design_store, flowable_repo, login_store
from .auth import caller_from_token
from .authority import authority_steps, static_groups
from .decisions import decision_variables
from .design_bpmn import generate
from .design_model import ProcessDesign, canonical, tasks_of, validate
from .design_parse import OutsideSubset, parse
from .design_schemas import DesignDeployed, DesignRestore, DesignSave, ProcessDesigns, ProcessDesignView
from .design_steps import check_designer, check_kept, declaration, roles_for, template_of
from .fields import step_fields
from .login_policy import Unit
from .names import node_names
from .notice import texts_of
from .policy import Caller, Denied
from .schemas import error_responses
from .seal import seal_of

router = APIRouter()
CallerDep = Annotated[Caller, Depends(caller_from_token)]
# Tên deployment của bản thiết kế: tên bản của gói, thêm hậu tố này và băm. Bộ cài gói
# (scripts/app-deploy.py) nhận ra hậu tố và giữ bản thiết kế khi tệp của gói không đổi; trả về bản của gói
# là deploy lại deployment mang tên gốc.
ORG_SUFFIX = "-org-"
_DESIGNED = re.compile(r"-org-[0-9a-f]{12}\Z")
log = logging.getLogger("workflow-api.design")
# Hai lần lưu cùng lúc phải lần lượt, để lần sau thấy phiên bản lần trước vừa tạo và bị từ chối vì lệch
# phiên bản. Khóa trong tiến trình chỉ đủ khi chạy một bản workflow-api, như login_routes.py.
_lock = threading.Lock()
# BPMN của một định nghĩa không đổi sau khi deploy, nên nhớ theo mã định nghĩa.
_resources: dict[str, bytes] = {}


def _org(caller: Caller) -> list[Unit]:
    check_designer(caller, None)
    org = login_store.org_units(caller.tenant)
    check_designer(caller, org)
    return org


def _bpmn(definition: dict) -> bytes:
    if definition["id"] not in _resources:
        _resources[definition["id"]] = flowable_repo.resource(definition["id"])
    return _resources[definition["id"]]


def _read(bpmn: bytes, key: str) -> tuple[ProcessDesign | None, str | None]:
    try:
        return parse(bpmn, key), None
    except OutsideSubset as error:
        return None, f"Quy trình viết tay ngoài tập trình thiết kế sửa được ({error}); chỉ xem được."


def _summary(definition: dict) -> dict:
    design, reason = _read(_bpmn(definition), definition["key"])
    return {
        "key": definition["key"],
        "name": definition.get("name") or definition["key"],
        "version": definition["version"],
        "editable": design is not None,
        "reason": reason,
        "designed": _DESIGNED.search(flowable_repo.deployment_name(definition["deploymentId"])) is not None,
    }


def _latest(key: str, tenant: str) -> dict:
    definition = flowable_repo.latest_definition(key, tenant)
    if definition is None:
        raise Denied(404, f"Đơn vị gốc của org chưa có quy trình '{key}'.")
    return definition


@router.get(
    "/v1/workflow/process-designs", response_model=ProcessDesigns, responses=error_responses(403, 502, 503)
)
def list_designs(caller: CallerDep) -> dict:
    """Quy trình của tenant gốc, kèm sửa được hay chỉ xem. Chỉ quản trị org."""
    _org(caller)
    return {"processes": [_summary(d) for d in flowable_repo.latest_definitions(caller.tenant)]}


@router.get(
    "/v1/workflow/process-designs/{key}",
    response_model=ProcessDesignView,
    responses=error_responses(403, 404, 502, 503),
)
def get_design(key: str, caller: CallerDep) -> dict:
    """Một quy trình: danh sách bước nếu sửa được, các nút để vẽ sơ đồ, lịch sử deploy. Chỉ quản trị org."""
    _org(caller)
    definition = _latest(key, caller.tenant)
    bpmn = _bpmn(definition)
    design, _ = _read(bpmn, key)
    try:
        nodes = node_names(bpmn, key)
    except ValueError as error:
        raise Denied(502, f"Không đọc được BPMN của quy trình '{key}' ({error}).") from error
    return _summary(definition) | {
        "design": design,
        "nodes": [{"id": node, "kind": kind, "name": name} for node, (kind, name) in nodes.items()],
        "roles": sorted(roles_for(design)) if design else [],
        "history": design_store.history(caller.tenant, key),
        "taken": sorted({step for _, step in design_store.declarations(key)}),
    }


@router.put(
    "/v1/workflow/process-designs/{key}",
    response_model=DesignDeployed,
    responses=error_responses(403, 404, 409, 502, 503),
)
def save_design(key: str, body: Annotated[DesignSave, Body()], caller: CallerDep) -> dict:
    """Kiểm, sinh BPMN và deploy phiên bản mới cho mọi đơn vị của org đang có quy trình. Chỉ quản trị org."""
    org = _org(caller)
    with _lock:
        definition = _fresh(key, caller.tenant, body.version)
        current, reason = _read(_bpmn(definition), key)
        if current is None:
            raise Denied(409, reason or "Quy trình chỉ xem được.")
        design = body.design
        validate(design, roles_for(current))
        check_kept(current, design)
        root_name = flowable_repo.deployment_name(definition["deploymentId"])
        if canonical(design) == current:
            # Lần lưu trước hỏng giữa chừng: đơn vị chưa nhận thì nhận đúng bản tenant gốc đang dùng.
            bpmn, name = _bpmn(definition), root_name
        else:
            bpmn = generate(key, design)
            _check_generated(bpmn, key, design)
            name = f"{_base(root_name)}{ORG_SUFFIX}{hashlib.sha256(bpmn).hexdigest()[:12]}"
        tenants = _lagging(key, org, name)
        if not tenants:
            return {"key": key, "version": definition["version"], "tenants": [], "changed": False}
        _prepare(key, current, design, tenants, caller)
        entry = _entry(key, "deploy", caller, definition, name, design)
        version = _deploy_all(tenants, name, lambda _: bpmn, entry) or definition["version"]
    return {"key": key, "version": version, "tenants": tenants, "changed": True}


@router.post(
    "/v1/workflow/process-designs/{key}/restore",
    response_model=DesignDeployed,
    responses=error_responses(403, 404, 409, 502, 503),
)
def restore_design(key: str, body: Annotated[DesignRestore, Body()], caller: CallerDep) -> dict:
    """Deploy lại bản của gói (đúng tệp bộ cài đã deploy) cho mọi đơn vị của org. Chỉ quản trị org."""
    org = _org(caller)
    with _lock:
        definition = _fresh(key, caller.tenant, body.version)
        base = _base(flowable_repo.deployment_name(definition["deploymentId"]))
        tenants = _lagging(key, org, base)
        if not tenants:
            raise Denied(409, f"Quy trình '{key}' đang dùng bản của gói ở mọi đơn vị.")

        def original(tenant: str) -> bytes:
            found = flowable_repo.definition_named(key, tenant, base)
            if found is None:
                raise Denied(
                    409, f"Đơn vị {tenant} không còn bản của gói; người vận hành chạy `make app-install`."
                )
            return _bpmn(found)

        entry = _entry(key, "restore", caller, definition, base, None)
        version = _deploy_all(tenants, base, original, entry) or definition["version"]
    return {"key": key, "version": version, "tenants": tenants, "changed": True}


def _base(name: str) -> str:
    """Tên bản của gói mà deployment `name` dựa vào; chính `name` nếu nó là bản của gói."""
    return _DESIGNED.sub("", name)


def _fresh(key: str, root: str, version: int) -> dict:
    definition = _latest(key, root)
    if definition["version"] != version:
        raise Denied(
            409,
            f"Quy trình '{key}' vừa có phiên bản {definition['version']} (đang mở bản {version}); "
            "tải lại trang.",
        )
    return definition


def _lagging(key: str, org: list[Unit], name: str) -> list[str]:
    """Đơn vị của org có quy trình mà bản mới nhất chưa phải deployment `name`, tenant gốc trước. Đơn vị
    chưa cài
    gói thì không nhận quy trình."""
    lagging = []
    for unit in org:
        latest = flowable_repo.latest_definition(key, unit.id)
        if latest is not None and flowable_repo.deployment_name(latest["deploymentId"]) != name:
            lagging.append(unit.id)
    return lagging


def _check_generated(bpmn: bytes, key: str, design: ProcessDesign) -> None:
    # Bộ sinh và bộ đọc phải khớp nhau, và mọi phần đọc BPMN của lõi phải đọc được bản mới, trước khi
    # Flowable nhận nó: deploy rồi mới lỗi thì hồ sơ mở trên bản mới bị workflow-api từ chối
    # (flowable._load).
    try:
        if parse(bpmn, key) != canonical(design):
            raise ValueError("đọc lại BPMN vừa sinh không ra đúng danh sách bước")
        for read in (
            decision_variables,
            authority_steps,
            step_fields,
            node_names,
            static_groups,
            seal_of,
            texts_of,
        ):
            read(bpmn, key)
    except ValueError as error:
        raise Denied(500, f"BPMN sinh ra không qua bước kiểm ({error}); báo người phát triển.") from error


def _prepare(
    key: str, current: ProcessDesign, design: ProcessDesign, tenants: list[str], caller: Caller
) -> None:
    declared = design_store.declarations(key)
    root = {step: config for (tenant, step), config in declared.items() if tenant == caller.tenant}
    template = template_of(current, root)
    _check_unused(current, design, declared, template)
    # Bước chưa có khai báo ở đơn vị nào thì nhận khai báo sinh sẵn: bước mới, hay đơn vị lần trước chưa
    # nhận.
    steps = [
        {"tenant": tenant, "process": key, "step": task.id, "config": declaration(task, template)}
        for task in tasks_of(design)
        for tenant in tenants
        if (tenant, task.id) not in declared
    ]
    roots = design_store.authority_roots(key, tenants)
    authorities = []
    for task in (task for task in tasks_of(design) if task.authority):
        missing = [tenant for tenant in tenants if (tenant, task.id) not in roots]
        if missing and task.role is None:
            raise Denied(
                400,
                f"Bước '{task.name}' theo bảng phân cấp: {', '.join(missing)} chưa có dòng nào; "
                "chọn vai trò mặc định.",
            )
        authorities += [
            {"tenant": t, "process": key, "step": task.id, "role": task.role, "title": task.name}
            for t in missing
        ]
    design_store.prepare(steps, authorities, caller.sub)


def _check_unused(current: ProcessDesign, design: ProcessDesign, declared: dict, template: dict) -> None:
    # Mã của bước đã bỏ vẫn còn khai báo (hồ sơ cũ còn chạy trên nó). Bước mới mang lại mã đó mà khác nút thì
    # khai báo cũ thắng và bảng việc hiện sai nút; chỉ cho dùng lại khi khai báo trùng khớp (lần lưu trước
    # hỏng giữa chừng).
    known = {task.id for task in tasks_of(current)}
    reused = sorted(
        {
            task.name
            for task in tasks_of(design)
            if task.id not in known
            for (_, step), config in declared.items()
            if step == task.id and config != declaration(task, template)
        }
    )
    if reused:
        raise Denied(
            400,
            f"Mã của bước {', '.join(reused)} đã dùng cho một bước trước đây; "
            "tải lại trang rồi thêm lại bước.",
        )


def _entry(
    key: str, action: str, caller: Caller, definition: dict, name: str, design: ProcessDesign | None
) -> dict:
    return {
        "root": caller.tenant,
        "process": key,
        "action": action,
        "actor": caller.sub,
        "actor_name": caller.username,
        "from_version": definition["version"],
        "deployment": name,
        "design": design.model_dump(mode="json") if design else None,
    }


def _deploy_all(tenants: list[str], name: str, content, entry: dict) -> int:
    """Deploy cho từng đơn vị; ghi nhật ký cả khi hỏng giữa chừng, với các đơn vị đã nhận. Trả phiên bản mới ở
    đơn vị đầu (tenant gốc khi nó nằm trong danh sách), 0 khi tenant gốc không phải deploy."""
    reached: list[str] = []
    version = 0
    failure: Denied | None = None
    for tenant in tenants:
        try:
            created = flowable_repo.deploy(tenant, name, content(tenant))
        except Denied as error:
            failure = error
            break
        reached.append(tenant)
        if tenant == entry["root"]:
            version = created["version"]
    try:
        design_store.record(entry | {"tenants": reached, "failed": failure.reason if failure else None})
    except Denied as error:
        # Flowable đã nhận bản mới mà CSDL không nhận dòng nhật ký. Không gỡ deployment: hồ sơ có thể đã mở
        # trên nó. Ghi log đủ để người vận hành thêm dòng tay.
        log.error("Không ghi được nhật ký thiết kế quy trình %s: %s (%s)", entry, error.reason, reached)
        raise Denied(
            503,
            f"Đã deploy cho {', '.join(reached) or 'chưa đơn vị nào'} nhưng không ghi được nhật ký; "
            "báo người vận hành kiểm CSDL.",
        ) from error
    if failure is not None:
        done = ", ".join(reached) or "chưa đơn vị nào"
        raise Denied(
            failure.status, f"{failure.reason} Đã nhận bản mới: {done}; bấm lại để deploy cho phần còn lại."
        )
    return version
