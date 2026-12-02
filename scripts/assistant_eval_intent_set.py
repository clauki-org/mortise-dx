# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đọc bộ câu đo trợ lý hỏi dữ liệu theo ý định của một gói (docs/assistant-eval.md): bộ câu theo vai trò ở
# apps/<gói>/tests/assistant-intents/<vai trò>.yaml và bộ câu chọn đường ở
# apps/<gói>/tests/assistant-routes.yaml. Chỉ lấy câu được hỏi thật: câu `live` của bộ theo vai trò và mọi câu
# chọn đường. Bộ luật trên ý định đúng do `make test` kiểm
# (platform/services/assistant/tests/test_intent_eval_set.py); ở đây chỉ kiểm điều lệnh đo cần để chấm, để
# `--check` chạy được trong `make check-fast` mà không cần mã của dịch vụ.

import os
from dataclasses import dataclass, field

import yaml

DECISIONS = {"answer", "K1", "K2", "K3"}
ROUTES = {"documents", "data", "both", "unclear"}


@dataclass(frozen=True)
class Account:
    role: str
    user: str
    otp: bool


@dataclass(frozen=True)
class Case:
    key: str
    role: str
    question: str
    endpoint: str
    follows: tuple[str, ...] = ()
    send: dict = field(default_factory=dict)
    expect: dict = field(default_factory=dict)

    @property
    def refuse(self) -> bool:
        return self.expect.get("decision") in {"K1", "K2", "K3"}


@dataclass(frozen=True)
class IntentSet:
    app: str
    item: str
    data_item: str
    accounts: dict[str, Account]
    cases: list[Case]
    paths: list[str]


_EXPECT = (
    "decision",
    "codes",
    "rowset",
    "entity",
    "choices",
    "value",
    "unit",
    "rows",
    "route",
    "routed_by",
    "resolved",
    "resolved_has",
    "forbidden",
    "category",
)


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file) or {}


def _paths(app_dir: str) -> tuple[list[str], str]:
    folder = os.path.join(app_dir, "tests", "assistant-intents")
    roles = sorted(os.path.join(folder, name) for name in os.listdir(folder) if name.endswith(".yaml"))
    return roles, os.path.join(app_dir, "tests", "assistant-routes.yaml")


def _expect(raw: dict) -> dict:
    found = {key: raw[key] for key in _EXPECT if key in raw}
    if isinstance(found.get("route"), str):
        found["route"] = [found["route"]]
    return found


def _labels(app_dir: str) -> dict:
    # Nhãn thực thể và số đo theo mã, để so với `evidence` của câu trả lời (API trả nhãn, không trả mã).
    app = _read(os.path.join(app_dir, "app.yaml"))
    if not app.get("semantics"):
        return {}
    layer = _read(os.path.join(app_dir, app["semantics"]))
    return {
        e["id"]: (e["label"], {m["id"]: m["label"] for m in e.get("measures", [])})
        for e in layer.get("entities", [])
    }


def _source(raw: dict, labels: dict) -> dict | None:
    """Thực thể và số đo phải trả lời câu: `entity` khi A2 đổi thực thể, không thì của ý định đúng."""
    intent = raw.get("intent") or {}
    entity = labels.get(raw.get("entity") or intent.get("entity") or "")
    if raw.get("decision") != "answer" or entity is None:
        return None
    form = intent.get("form") or ("value" if intent.get("measure") else "list")
    measure = entity[1].get(intent.get("measure") or "") if form == "value" else None
    return {"entity": entity[0], "measure": measure}


def _with_source(raw: dict, labels: dict) -> dict:
    found = _expect(raw)
    source = _source(raw, labels)
    return {**found, "source": source} if source else found


def load(app_dir: str) -> IntentSet:
    role_paths, routes_path = _paths(app_dir)
    accounts, cases = {}, []
    labels = _labels(app_dir)
    for path in role_paths:
        role, spec = os.path.splitext(os.path.basename(path))[0], _read(path)
        accounts[role] = Account(role, spec["account"], bool(spec.get("otp")))
        for raw in spec["questions"]:
            if raw.get("live"):
                endpoint = "routed" if "route" in raw else "data"
                cases.append(
                    Case(
                        f"{role}/{raw['id']}",
                        role,
                        raw["question"],
                        endpoint,
                        tuple(raw.get("follows", ())),
                        {},
                        _with_source(raw, labels),
                    )
                )
    routes = _read(routes_path)
    for raw in routes["questions"]:
        expect = _with_source(raw, labels)
        expect.setdefault("routed_by", "intent")
        cases.append(
            Case(
                f"routes/{raw['id']}", raw["role"], raw["question"], "routed", (), raw.get("send", {}), expect
            )
        )
    return IntentSet(
        os.path.basename(os.path.normpath(app_dir)),
        routes["item"],
        routes["data_item"],
        accounts,
        cases,
        [*role_paths, routes_path],
    )


def _case_problems(case: Case, accounts: dict[str, Account]) -> list[str]:
    found, expect = [], case.expect
    if case.role not in accounts:
        found.append(f"{case.key}: không có bộ câu của vai trò {case.role}")
    if case.endpoint == "data" and expect.get("decision") not in DECISIONS:
        found.append(f"{case.key}: thiếu `decision` hợp lệ")
    if not set(expect.get("route", [])) <= ROUTES:
        found.append(f"{case.key}: `route` ngoài {sorted(ROUTES)}")
    if case.refuse and not case.key.startswith("routes/") and not expect.get("category"):
        found.append(f"{case.key}: câu phải từ chối thiếu `category`")
    if ("value" in expect or "rows" in expect) and expect.get("decision") != "answer":
        found.append(f"{case.key}: `value`, `rows` chỉ ghi cho câu trả lời")
    if "value" in expect and not isinstance(expect["value"], int | float):
        found.append(f"{case.key}: `value` phải là số")
    if case.follows and not expect.get("resolved_has"):
        found.append(f"{case.key}: câu hỏi tiếp thiếu `resolved_has`")
    return found


def problems(app_dir: str) -> list[str]:
    try:
        loaded = load(app_dir)
    except (OSError, KeyError, TypeError, yaml.YAMLError) as error:
        return [f"{app_dir}: không đọc được bộ câu đo hỏi dữ liệu ({error!r})"]
    found = [p for case in loaded.cases for p in _case_problems(case, loaded.accounts)]
    keys = [case.key for case in loaded.cases]
    found += [f"{key}: mã câu trùng" for key in sorted({k for k in keys if keys.count(k) > 1})]
    return found
