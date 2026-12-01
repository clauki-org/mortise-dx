# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần kho định nghĩa (repository) của REST API Flowable mà trình thiết kế quy trình cần (ADR 0102): đọc
# phiên bản mới nhất, đọc BPMN, tìm deployment theo tên, deploy phiên bản mới cho một tenant. Dùng chung
# client và cách báo lỗi của flowable.py. Flowable đặt tên deployment theo tên tệp tải lên, như
# scripts/app-deploy.py.

from .flowable import _call, _ensure_ok

# Số quy trình của một tenant nhỏ (vài gói, mỗi gói vài quy trình); vượt thì danh sách thiếu, không sai.
PAGE = 500


def latest_definitions(tenant: str) -> list[dict]:
    """Phiên bản mới nhất của mọi quy trình trong `tenant`."""
    params = {"tenantId": tenant, "latest": "true", "size": PAGE, "sort": "key"}
    response = _call("GET", "/repository/process-definitions", params=params)
    _ensure_ok(response, "đọc danh sách quy trình")
    return response.json()["data"]


def latest_definition(key: str, tenant: str) -> dict | None:
    params = {"key": key, "tenantId": tenant, "latest": "true"}
    response = _call("GET", "/repository/process-definitions", params=params)
    _ensure_ok(response, "đọc định nghĩa quy trình")
    found = response.json()["data"]
    return found[0] if found else None


def resource(definition_id: str) -> bytes:
    response = _call("GET", f"/repository/process-definitions/{definition_id}/resourcedata")
    _ensure_ok(response, "đọc BPMN của quy trình")
    return response.content


def deployment_name(deployment_id: str) -> str:
    response = _call("GET", f"/repository/deployments/{deployment_id}")
    _ensure_ok(response, "đọc deployment")
    return response.json()["name"]


def definition_named(key: str, tenant: str, name: str) -> dict | None:
    """Định nghĩa của quy trình `key` trong deployment mới nhất mang tên `name` của `tenant`."""
    params = {"name": name, "tenantId": tenant, "sort": "deployTime", "order": "desc", "size": 1}
    response = _call("GET", "/repository/deployments", params=params)
    _ensure_ok(response, "tìm deployment")
    deployments = response.json()["data"]
    if not deployments:
        return None
    params = {"key": key, "tenantId": tenant, "deploymentId": deployments[0]["id"]}
    response = _call("GET", "/repository/process-definitions", params=params)
    _ensure_ok(response, "đọc định nghĩa trong deployment")
    found = response.json()["data"]
    return found[0] if found else None


def deploy(tenant: str, name: str, content: bytes) -> dict:
    """Deploy `content` thành phiên bản mới của `tenant`; trả định nghĩa vừa tạo."""
    files = {"file": (f"{name}.bpmn20.xml", content, "application/xml")}
    response = _call("POST", "/repository/deployments", data={"tenantId": tenant}, files=files)
    _ensure_ok(response, f"deploy quy trình cho {tenant}")
    deployment = response.json()["id"]
    response = _call("GET", "/repository/process-definitions", params={"deploymentId": deployment})
    _ensure_ok(response, "đọc định nghĩa vừa deploy")
    return response.json()["data"][0]
