# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử API của trang "Thiết kế quy trình" qua route (ADR 0102): 403 trước mọi lời gọi Flowable hay CSDL
# cho người không phải quản trị org; lệch phiên bản và quy trình chỉ xem bị từ chối; lưu deploy BPMN sinh ra
# cho đơn vị có quy trình, ghi khai báo cho bước mới và nhật ký; trả về bản của gói deploy lại đúng tệp cũ.
# Flowable và CSDL được thay bằng bản giả.

import dataclasses
import os

import pytest
from fastapi.testclient import TestClient

from app import design_routes, design_store, flowable_repo, login_store
from app.auth import caller_from_token
from app.design_parse import parse
from app.login_policy import Unit
from app.main import app
from app.policy import Caller, Denied

REPO = os.path.join(os.path.dirname(__file__), "..", "..", "..")
SUPPLY = open(f"{REPO}/apps/supplies-commune/bpmn/supply-request.bpmn20.xml", "rb").read()
REVIEW = open(f"{REPO}/apps/facilities-commune/bpmn/facilities-review.bpmn20.xml", "rb").read()
ADMIN_TINH = Caller(
    sub="s-tinh", username="admin.tinh", tenant="tinh-mau", roles=frozenset({"user", "tenant_admin"})
)
ORG = [Unit("tinh-mau", "Tỉnh", None), Unit("xa-a", "Xã A", "tinh-mau"), Unit("xa-b", "Xã B", "tinh-mau")]
BASE = "supply-request-0123456789ab"


@pytest.fixture
def stack(monkeypatch) -> dict:
    state: dict = {
        "caller": ADMIN_TINH,
        "calls": [],
        "deployed": [],
        "records": [],
        "prepared": [],
        "fail": None,
    }
    # (tenant, khóa) -> định nghĩa mới nhất; xa-b chưa cài gói nên không có supply-request.
    state["latest"] = {
        (tenant, key): {
            "id": f"{key}:3:{tenant}",
            "key": key,
            "name": key,
            "version": 3,
            "deploymentId": f"d-{tenant}",
        }
        for tenant in ("tinh-mau", "xa-a")
        for key in ("supply-request", "facilities-review")
    }
    state["names"] = {"d-tinh-mau": BASE, "d-xa-a": BASE}
    state["bpmn"] = {f"supply-request:3:{t}": SUPPLY for t in ("tinh-mau", "xa-a")} | {
        f"facilities-review:3:{t}": REVIEW for t in ("tinh-mau", "xa-a")
    }

    def org_units(root):
        state["calls"].append("org")
        return ORG if root == "tinh-mau" else []

    def deploy(tenant, name, content):
        if tenant == state["fail"]:
            raise Denied(502, "Flowable lỗi.")
        state["deployed"].append((tenant, name, content))
        definition = {
            "id": f"new:{tenant}",
            "key": "supply-request",
            "version": 4,
            "deploymentId": f"n-{tenant}",
        }
        state["latest"][(tenant, "supply-request")] = definition
        state["names"][f"n-{tenant}"] = name
        state["bpmn"][definition["id"]] = content
        return definition

    monkeypatch.setattr(login_store, "org_units", org_units)
    monkeypatch.setattr(
        flowable_repo, "latest_definition", lambda key, tenant: state["latest"].get((tenant, key))
    )
    monkeypatch.setattr(
        flowable_repo,
        "latest_definitions",
        lambda tenant: [d for (t, _), d in state["latest"].items() if t == tenant],
    )
    monkeypatch.setattr(flowable_repo, "resource", lambda definition: state["bpmn"][definition])
    monkeypatch.setattr(flowable_repo, "deployment_name", lambda deployment: state["names"][deployment])
    monkeypatch.setattr(
        flowable_repo,
        "definition_named",
        lambda key, tenant, name: {"id": f"supply-request:3:{tenant}"} if name == BASE else None,
    )
    monkeypatch.setattr(flowable_repo, "deploy", deploy)
    monkeypatch.setattr(design_store, "history", lambda root, key: [])
    declared = {(tenant, "approve"): {"title": "title"} for tenant in ("tinh-mau", "xa-a")}
    monkeypatch.setattr(design_store, "declarations", lambda key: declared)
    monkeypatch.setattr(design_store, "authority_roots", lambda key, tenants: set())
    monkeypatch.setattr(
        design_store,
        "prepare",
        lambda steps, authorities, actor: state["prepared"].append((steps, authorities)),
    )
    monkeypatch.setattr(design_store, "record", lambda entry: state["records"].append(entry))
    monkeypatch.setattr(design_routes, "_resources", {})
    app.dependency_overrides[caller_from_token] = lambda: state["caller"]
    yield state
    app.dependency_overrides.clear()


client = TestClient(app)


def with_finance() -> dict:
    design = parse(SUPPLY, "supply-request").model_dump(mode="json")
    finance = {
        "kind": "task",
        "id": "finance",
        "name": "Phòng Tài chính xem xét",
        "role": "manager",
        "fields": ["comment"],
    }
    design["steps"].insert(0, finance)
    return design


@pytest.mark.parametrize(
    "caller",
    [
        dataclasses.replace(ADMIN_TINH, roles=frozenset({"user", "manager"})),
        Caller(sub="svc", username="svc", tenant="tinh-mau", roles=frozenset({"tenant_admin"}), service=True),
    ],
)
def test_not_admin_refused_before_any_call(stack, caller):
    stack["caller"] = caller
    for response in (
        client.get("/v1/workflow/process-designs"),
        client.put(
            "/v1/workflow/process-designs/supply-request", json={"version": 3, "design": with_finance()}
        ),
        client.post("/v1/workflow/process-designs/supply-request/restore", json={"version": 3}),
    ):
        assert response.status_code == 403
    assert stack["calls"] == []
    assert stack["deployed"] == []


def test_unit_admin_is_not_org_admin(stack):
    stack["caller"] = dataclasses.replace(ADMIN_TINH, tenant="xa-a")
    response = client.put(
        "/v1/workflow/process-designs/supply-request", json={"version": 3, "design": with_finance()}
    )
    assert response.status_code == 403
    assert stack["deployed"] == []


def test_list_marks_hand_written_read_only(stack):
    processes = {p["key"]: p for p in client.get("/v1/workflow/process-designs").json()["processes"]}
    assert processes["supply-request"]["editable"] is True
    assert processes["facilities-review"]["editable"] is False
    assert "chỉ xem" in processes["facilities-review"]["reason"]


def test_read_only_process_cannot_be_saved(stack):
    view = client.get("/v1/workflow/process-designs/facilities-review").json()
    assert view["design"] is None
    assert {"id": "publication", "kind": "wait", "name": "Công khai"} in view["nodes"]
    response = client.put(
        "/v1/workflow/process-designs/facilities-review", json={"version": 3, "design": with_finance()}
    )
    assert response.status_code == 409


def test_stale_version_refused(stack):
    response = client.put(
        "/v1/workflow/process-designs/supply-request", json={"version": 2, "design": with_finance()}
    )
    assert response.status_code == 409
    assert stack["deployed"] == []


def test_xml_in_body_refused(stack):
    response = client.put(
        "/v1/workflow/process-designs/supply-request", json={"version": 3, "bpmn": "<definitions/>"}
    )
    assert response.status_code == 422
    assert stack["deployed"] == []


def test_save_deploys_to_holders_and_records(stack):
    response = client.put(
        "/v1/workflow/process-designs/supply-request", json={"version": 3, "design": with_finance()}
    )
    assert response.status_code == 200, response.text
    assert response.json() == {
        "key": "supply-request",
        "version": 4,
        "tenants": ["tinh-mau", "xa-a"],
        "changed": True,
    }
    names = {name for _, name, _ in stack["deployed"]}
    assert len(names) == 1 and names.pop().startswith(f"{BASE}-org-")
    content = stack["deployed"][0][2]
    assert [t.id for t in parse(content, "supply-request").steps] == ["finance", "approve"]
    steps, authorities = stack["prepared"][0]
    # Bước mới nhận khai báo ở cả hai đơn vị, mượn tên hồ sơ của bước đã có; bước cũ giữ khai báo của gói.
    assert {(row["tenant"], row["step"]) for row in steps} == {("tinh-mau", "finance"), ("xa-a", "finance")}
    assert steps[0]["config"]["title"] == "title"
    assert steps[0]["config"]["actions"] == [{"id": "done", "label": "Hoàn thành", "variables": {}}]
    assert authorities == []
    assert stack["records"][0]["tenants"] == ["tinh-mau", "xa-a"]
    assert stack["records"][0]["actor_name"] == "admin.tinh"


def test_existing_step_keeps_decision(stack):
    design = with_finance()
    design["steps"][1]["decision"] = None
    response = client.put(
        "/v1/workflow/process-designs/supply-request", json={"version": 3, "design": design}
    )
    assert response.status_code == 400
    assert "giữ nguyên" in response.json()["error"]


def test_partial_failure_recorded_then_resumed(stack):
    stack["fail"] = "xa-a"
    response = client.put(
        "/v1/workflow/process-designs/supply-request", json={"version": 3, "design": with_finance()}
    )
    assert response.status_code == 502
    assert stack["records"][0]["tenants"] == ["tinh-mau"]
    assert stack["records"][0]["failed"] == "Flowable lỗi."
    stack["fail"] = None
    response = client.put(
        "/v1/workflow/process-designs/supply-request", json={"version": 4, "design": with_finance()}
    )
    assert response.json()["tenants"] == ["xa-a"]
    assert stack["deployed"][0][2] == stack["deployed"][1][2]


def test_unchanged_design_deploys_nothing(stack):
    design = parse(SUPPLY, "supply-request").model_dump(mode="json")
    response = client.put(
        "/v1/workflow/process-designs/supply-request", json={"version": 3, "design": design}
    )
    assert response.json()["changed"] is False
    assert stack["deployed"] == []


def test_authority_step_needs_default_role(stack):
    design = with_finance()
    design["steps"][0] |= {"authority": True, "role": None}
    response = client.put(
        "/v1/workflow/process-designs/supply-request", json={"version": 3, "design": design}
    )
    assert response.status_code == 400
    design["steps"][0]["role"] = "manager"
    response = client.put(
        "/v1/workflow/process-designs/supply-request", json={"version": 3, "design": design}
    )
    assert response.status_code == 200
    _, authorities = stack["prepared"][-1]
    assert {(row["tenant"], row["role"]) for row in authorities} == {
        ("tinh-mau", "manager"),
        ("xa-a", "manager"),
    }


def test_restore_redeploys_package_file(stack):
    client.put("/v1/workflow/process-designs/supply-request", json={"version": 3, "design": with_finance()})
    response = client.post("/v1/workflow/process-designs/supply-request/restore", json={"version": 4})
    assert response.status_code == 200
    assert stack["deployed"][-1] == ("xa-a", BASE, SUPPLY)
    assert stack["records"][-1]["action"] == "restore"
    response = client.post("/v1/workflow/process-designs/supply-request/restore", json={"version": 4})
    assert response.status_code == 409


def test_reused_step_id_with_other_buttons_refused(stack):
    # Bước finance đã có ở bản trước với nút khác; bước mới cùng mã sẽ nhận khai báo cũ.
    stack_declared = design_store.declarations("supply-request")
    stack_declared[("xa-a", "finance")] = {
        "actions": [{"id": "approve", "label": "Duyệt", "variables": {"ok": True}}]
    }
    view = client.get("/v1/workflow/process-designs/supply-request").json()
    assert "finance" in view["taken"]
    response = client.put(
        "/v1/workflow/process-designs/supply-request", json={"version": 3, "design": with_finance()}
    )
    assert response.status_code == 400
    assert "đã dùng" in response.json()["error"]
    assert stack["deployed"] == []
