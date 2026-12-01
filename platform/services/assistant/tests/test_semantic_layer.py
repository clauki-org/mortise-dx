# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử lớp ngữ nghĩa (ADR 0084) với Hasura giả, trên ví dụ của hợp đồng
# (contracts/examples/semantics.example.yaml): lớp chỉ đọc bằng token người hỏi với vai trò user, gói sai dạng
# bị bỏ mà không làm hỏng gói khác, danh sách điều hỏi được lọc theo vai trò trong token và không lộ nguồn hay
# cột, schema ý định nhận ý định hợp lệ và từ chối mã không có trong gói.

from pathlib import Path

import httpx
import jsonschema
import pytest
import yaml
from fastapi.testclient import TestClient

from app import semantic_layer
from app.auth import caller_from_token
from app.main import app
from app.retrieval import Caller
from app.semantic_view import intent_schema
from tests.passages import USER_A

client = TestClient(app)
EXAMPLE = Path(__file__).parents[4] / "contracts/examples/semantics.example.yaml"
LAYER = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
MANAGER = Caller(sub="m-a", tenant="xa-a", token="token-of-manager-a", roles=("user", "manager"))  # noqa: S106
ROLLUP = Caller(sub="r", tenant="tinh", token="token-of-leader", roles=("rollup_reader",))  # noqa: S106


class FakeHasura:
    def __init__(self, rows=None, errors=None):
        self.rows = [{"app": "example", "layer": LAYER}] if rows is None else rows
        self.errors, self.calls = errors, []

    def post(self, url, json, headers):
        self.calls.append((json, headers))
        if self.errors:
            return httpx.Response(200, json={"errors": self.errors})
        return httpx.Response(200, json={"data": {"platform_semantic_layers": self.rows}})


@pytest.fixture
def hasura(monkeypatch):
    def install(fake: FakeHasura, caller: Caller = USER_A) -> FakeHasura:
        monkeypatch.setattr(semantic_layer, "_client", fake)
        monkeypatch.setitem(app.dependency_overrides, caller_from_token, lambda: caller)
        return fake

    return install


def test_load_reads_with_caller_token_as_user(hasura):
    fake = hasura(FakeHasura())
    packages = semantic_layer.load(USER_A)
    ((body, headers),) = fake.calls
    assert body == {"query": semantic_layer.QUERY}
    assert headers == {"Authorization": "Bearer token-of-user-a", "X-Hasura-Role": "user"}
    items = packages["example"].entities["items"]
    assert items.source == "app_example_items"
    assert dict(items.rowsets) == {"user": "assigned_to_me", "manager": "whole_unit"}
    assert [d.id for d in items.dimensions] == ["status", "name", "group"]
    assert items.dimensions[0].values[0].synonyms == ("chưa xong",)
    assert items.joins == (("group", "groups"),)
    groups = packages["example"].entities["groups"]
    assert (groups.aggregate_only, groups.min_group_size, groups.columns) == (True, 3, ())


def test_loaded_layer_is_read_only(hasura):
    hasura(FakeHasura())
    items = semantic_layer.load(USER_A)["example"].entities["items"]
    with pytest.raises(TypeError):
        items.rowsets["user"] = "whole_unit"
    with pytest.raises(AttributeError):
        items.source = "app_other"


def test_malformed_package_is_skipped_not_fatal(hasura):
    broken = {"entities": [{"id": "x", "label": "X"}]}
    hasura(FakeHasura(rows=[{"app": "broken", "layer": broken}, {"app": "example", "layer": LAYER}]))
    assert list(semantic_layer.load(USER_A)) == ["example"]


def ask(body: dict | None = None) -> dict:
    response = client.post("/v1/assistant/semantics", json=body or {})
    return {"status": response.status_code, **response.json()}


def test_user_sees_assigned_rows_and_unit_totals(hasura):
    hasura(FakeHasura())
    result = ask()
    assert result["status"] == 200
    ((package),) = result["packages"]
    assert package["unit_noun"] == "đơn vị"
    assert {e["id"]: e["rowsets"] for e in package["entities"]} == {
        "items": ["assigned_to_me"],
        "groups": ["whole_unit"],
    }
    # Người hỏi chỉ thấy nhãn: nguồn, cột và tên vai trò ở lại trong dịch vụ.
    text = str(result)
    for hidden in ("app_example", "tenant_id", "item_count", "manager"):
        assert hidden not in text


def test_roles_in_token_decide_rowsets(hasura):
    hasura(FakeHasura(), MANAGER)
    (package,) = ask()["packages"]
    assert package["entities"][0]["rowsets"] == ["assigned_to_me", "whole_unit"]


def test_package_without_askable_entity_is_absent(hasura):
    hasura(FakeHasura(), ROLLUP)
    assert ask() == {"status": 200, "packages": []}


def test_filter_by_app(hasura):
    hasura(FakeHasura())
    assert ask({"app": "other"})["packages"] == []
    assert len(ask({"app": "example"})["packages"]) == 1


def test_hasura_error_is_502(hasura):
    hasura(FakeHasura(errors=[{"message": "field not found"}]))
    result = ask()
    assert result["status"] == 502
    assert "field not found" not in result["error"]


def test_intent_schema_accepts_declared_intent_only():
    package = semantic_layer.package("example", LAYER)
    schema = intent_schema(package)
    jsonschema.Draft202012Validator.check_schema(schema)
    intent = {
        "kind": "data",
        "entity": "items",
        "form": "list",
        "measure": "item-count",
        "filters": [{"dimension": "status", "value": "chưa xong"}],
        "time": {"field": "created-on", "from": "2026-01-01", "to": None},
        "rowset": "unknown",
        "units": [],
    }
    jsonschema.validate(intent, schema)
    for field, wrong in (("entity", "app_example_items"), ("kind", "documents"), ("rowset", "all")):
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({**intent, field: wrong}, schema)
    assert schema["properties"]["entity"] == {"type": ["string", "null"], "enum": ["items", "groups", None]}
    assert schema["properties"]["time"]["properties"]["field"]["enum"] == ["created-on", None]
    assert "documents" in intent_schema(package, documents=True)["properties"]["kind"]["enum"]
