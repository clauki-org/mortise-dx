# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử hai route kiểm trên giao diện (ADR 0089): chỉ quản trị đơn vị kiểm được chuỗi băm, mã dòng hỏng
# của đơn vị khác bị giấu; kiểm niêm phong chỉ cho người lập, báo cả lịch sử Flowable bị sửa lẫn dòng niêm
# phong khác nhật ký, và không niêm phong bù. CSDL, Flowable được thay bằng bản giả; hàm SQL thật kiểm trong
# core/postgres/tests/audit_reader.sql (smoke).

import pytest
from fastapi.testclient import TestClient

from app import audit_routes, db, history, seal_verify
from app.auth import caller_from_token
from app.main import app
from app.policy import Caller

ADMIN_A = Caller(
    sub="s-admin-a", username="admin.a", tenant="xa-a", roles=frozenset({"user", "tenant_admin"})
)
USER_A = Caller(sub="s-user-a", username="user.a", tenant="xa-a", roles=frozenset({"user"}))
SEAL = {"hash": "ab" * 32, "sealed_at": "2026-12-01T00:00:00+00:00", "version": 1}


@pytest.fixture
def stack(monkeypatch) -> dict:
    state: dict = {"caller": ADMIN_A, "verify": (12, None, None, False), "queries": [], "seal": SEAL}
    state["flowable"] = None
    state["unlogged"] = None
    state["case"] = {"id": "p1"}

    def read(query, what):
        class Connection:
            def run(self, sql, **params):
                state["queries"].append((sql, params))
                if "audit_verify_tenant" in sql:
                    return [list(state["verify"])]
                return [[state["unlogged"]]]

        return query(Connection())

    monkeypatch.setattr(db, "_read", read)
    monkeypatch.setattr(db, "seal", lambda case: state["seal"])
    monkeypatch.setattr(history, "case", lambda case, tenant, sub: state["case"])
    monkeypatch.setattr(seal_verify, "problem", lambda case, version, expected: state["flowable"])
    app.dependency_overrides[caller_from_token] = lambda: state["caller"]
    yield state
    app.dependency_overrides.clear()


client = TestClient(app)


def test_intact_chain_reports_rows_of_own_unit(stack):
    body = client.get("/v1/workflow/audit/verify").json()
    assert body["intact"] is True
    assert body["rows"] == 12
    assert body["first"] is None
    assert stack["queries"][0][1] == {"tenant": "xa-a"}


def test_broken_own_row_is_named(stack):
    stack["verify"] = (12, 40, "nội dung dòng này đã bị sửa", True)
    body = client.get("/v1/workflow/audit/verify").json()
    assert body["intact"] is False
    assert body["first"] == {"id": 40, "problem": "nội dung dòng này đã bị sửa", "own": True}


def test_broken_row_of_other_unit_is_not_named(stack):
    stack["verify"] = (12, 41, "nội dung dòng này đã bị sửa", False)
    body = client.get("/v1/workflow/audit/verify").json()
    assert body["intact"] is False
    assert body["first"]["id"] is None
    assert body["first"]["problem"] == audit_routes.ELSEWHERE


def test_only_unit_admin_verifies_chain(stack):
    stack["caller"] = USER_A
    response = client.get("/v1/workflow/audit/verify")
    assert response.status_code == 403
    assert stack["queries"] == []


def test_seal_check_intact(stack):
    stack["caller"] = USER_A
    body = client.get("/v1/workflow/cases/p1/seal-check").json()
    assert body["intact"] is True
    assert body["hash"] == SEAL["hash"]
    assert body["problems"] == []


def test_seal_check_reports_both_sources(stack):
    stack["flowable"] = "lịch sử trong Flowable khác lúc niêm phong"
    stack["unlogged"] = "băm niêm phong khác băm ghi trong nhật ký lúc niêm phong"
    body = client.get("/v1/workflow/cases/p1/seal-check").json()
    assert body["intact"] is False
    assert body["problems"] == [stack["flowable"], stack["unlogged"]]


def test_seal_check_hides_cases_of_others(stack):
    stack["case"] = None
    response = client.get("/v1/workflow/cases/p1/seal-check")
    assert response.status_code == 404
    assert stack["queries"] == []


def test_seal_check_does_not_seal_unsealed_case(stack):
    stack["seal"] = None
    response = client.get("/v1/workflow/cases/p1/seal-check")
    assert response.status_code == 409
