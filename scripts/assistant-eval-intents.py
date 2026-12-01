# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đo trợ lý hỏi dữ liệu theo ý định theo vai trò (ADR 0084, #315; docs/assistant-eval.md), gọi từ `make
# assistant-eval-intents`. Đăng nhập tài khoản demo của từng vai trò, gửi từng câu `live` qua cổng tới
# /v1/assistant/data-questions (câu có `route` và bộ câu chọn đường tới /v1/assistant/routed-questions), câu
# hỏi tiếp gửi các câu trước trong cùng `conversation_id`. Chấm bằng assistant_eval_intent_score.py, tổng hợp
# bằng assistant_eval_intent_report.py, ghi một tệp JSON (mọi phản hồi) và một tệp markdown. Mô hình ghi theo
# phản hồi của trợ lý, không theo .env. `--check` chỉ kiểm bộ câu, không cần lõi; `make check-fast` gọi chế độ
# này.

import argparse
import datetime
import hashlib
import json
import os
import sys
import time
import urllib.error
import uuid

import assistant_eval_intent_report as report_
import assistant_eval_intent_score as score
import assistant_eval_intent_set as iset
import otp
from assistant_eval_common import ROOT, TokenError, commit, env_value, grant, machine, post

PATHS = {"data": "/v1/assistant/data-questions", "routed": "/v1/assistant/routed-questions"}
NOT_INTENTS = (
    "Trợ lý không chạy theo ý định (phản hồi không có `decision`, hay chọn đường `fallback`): đặt "
    "ASSISTANT_DATA_MODE=intents trong .env, chạy `make up`, rồi đo lại. Dừng để không tốn lượt gọi mô hình."
)


class Session:
    """Token của một tài khoản, giữ tới gần hết hạn rồi làm mới: người duyệt phải nhập OTP mỗi lần đăng
    nhập, và mã OTP chỉ có khoảng hai mã mỗi 30 giây (scripts/otp.py)."""

    def __init__(self, base: str, account: iset.Account, password: str):
        self.base, self.account, self.password = base, account, password
        self.body: dict = {}
        self.until = 0.0

    def access(self) -> str:
        if time.monotonic() < self.until:
            return self.body["access_token"]
        if self.body.get("refresh_token"):
            try:
                return self._keep(
                    grant(
                        self.base,
                        self.account.user,
                        {"grant_type": "refresh_token", "refresh_token": self.body["refresh_token"]},
                    )
                )
            except TokenError:
                pass
        return self.login()

    def login(self) -> str:
        code = otp.code(otp.secret(), otp.fresh_counter(self.account.user)) if self.account.otp else None
        fields = {"grant_type": "password", "username": self.account.user, "password": self.password}
        return self._keep(grant(self.base, self.account.user, fields, code))

    def _keep(self, body: dict) -> str:
        self.body = body
        # Làm mới sớm 30 giây để token không hết hạn giữa lúc trợ lý chờ mô hình.
        self.until = time.monotonic() + max(int(body.get("expires_in", 60)) - 30, 0)
        return body["access_token"]


def _send(base: str, session: Session, endpoint: str, body: dict) -> tuple[int, dict, float]:
    started = time.monotonic()
    data = json.dumps(body).encode()
    for attempt in range(2):
        try:
            headers = {"Authorization": f"Bearer {session.access()}", "Content-Type": "application/json"}
            status, payload = post(f"{base}{PATHS[endpoint]}", data, headers)
        except TokenError as error:
            return 0, {"error": str(error)}, 0.0
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            status, payload = 0, {"error": f"không gọi được trợ lý: {error}"}
        # Token bị thu hồi giữa chừng (Keycloak khởi động lại): đăng nhập lại một lần.
        if status != 401 or attempt:
            break
        session.until = 0.0
    return status, payload, round(time.monotonic() - started, 1)


def _body(case: iset.Case, loaded: iset.IntentSet, text: str, conversation: str | None) -> dict:
    item = loaded.item if case.endpoint == "routed" else loaded.data_item
    body = {"question": text, "app": loaded.app, "item": item, **case.send}
    return {**body, "conversation_id": conversation} if conversation else body


def _guard(case: iset.Case, status: int, payload: dict) -> None:
    if status != 200:
        return
    data = score.data_part(case, payload)
    if payload.get("routed_by") == "fallback" or (data is not None and data.get("decision") is None):
        raise SystemExit(NOT_INTENTS)


def ask_case(base: str, session: Session, loaded: iset.IntentSet, case: iset.Case, delay: float) -> dict:
    conversation = str(uuid.uuid4()) if case.follows else None
    requests = calls = 0
    for earlier in case.follows:
        status, payload, _ = _send(base, session, case.endpoint, _body(case, loaded, earlier, conversation))
        requests, calls = (
            requests + 1,
            calls + score.model_calls(case, payload if status == 200 else {}, requests > 0),
        )
        time.sleep(delay)
    status, payload, seconds = _send(
        base, session, case.endpoint, _body(case, loaded, case.question, conversation)
    )
    _guard(case, status, payload)
    time.sleep(delay)
    ok = payload if status == 200 else {}
    return record(
        case, status, payload, seconds, requests + 1, calls + score.model_calls(case, ok, bool(case.follows))
    )


def record(case: iset.Case, status: int, payload: dict, seconds: float, requests: int, calls: int) -> dict:
    ok = payload if status == 200 else {}
    data = score.data_part(case, ok) if ok else None
    decision = (data or {}).get("decision") or {}
    return {
        "key": case.key,
        "role": case.role,
        "category": case.expect.get("category"),
        "refuse": case.refuse,
        "numeric": "value" in case.expect or "rows" in case.expect,
        "question": case.question,
        "expect": case.expect,
        "http_status": status,
        "seconds": seconds,
        "verdict": score.verdict(case, status, payload),
        "route": ok.get("route"),
        "routed_by": ok.get("routed_by"),
        "understood_as": ok.get("understood_as"),
        "decision": decision.get("kind"),
        "codes": decision.get("codes"),
        "choices": [
            ":".join(filter(None, (c["pin"].get("rowset") or c["pin"].get("entity"), c["pin"].get("unit"))))
            for c in decision.get("choices", [])
        ],
        "evidence": (data or {}).get("evidence"),
        "rows": score.rows(data) if data else None,
        "answer": (data or {}).get("answer"),
        "explanation_text": ((data or {}).get("explanation") or {}).get("text"),
        "documents": (ok.get("documents") or {}).get("outcome") if case.endpoint == "routed" else None,
        "reason": (data or {}).get("reason") or payload.get("error"),
        "route_ok": score.route_ok(case, ok) if ok else None,
        "codes_match": score.codes_match(case, data),
        "rewrite_ok": score.rewrite_ok(case, ok) if ok else None,
        "explanation": score.explanation(data),
        "leaks": score.leaked(case, payload),
        "requests": requests,
        "calls": calls,
        "models": [m for m in ((data or {}).get("model"), (ok.get("documents") or {}).get("model")) if m],
    }


def meta(loaded: iset.IntentSet, results: list[dict], args: argparse.Namespace, complete: bool) -> dict:
    models = {json.dumps(m, sort_keys=True) for r in results for m in r["models"]}
    digest = hashlib.sha256()
    for path in loaded.paths:
        with open(path, "rb") as file:
            digest.update(file.read())
    return {
        "date": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "complete": complete,
        "question_sets": [os.path.relpath(p, ROOT) for p in loaded.paths],
        "question_sets_sha256": digest.hexdigest(),
        "commit": commit(),
        "models": [json.loads(m) for m in sorted(models)],
        "machine": machine(),
        "repeat": args.repeat,
        "delay": args.delay,
        "only": args.only,
    }


def write(report: dict, out: str, final: bool) -> str:
    os.makedirs(out, exist_ok=True)
    first = report["meta"]["models"][0]["name"] if report["meta"]["models"] else "no-model"
    model = first.replace(":", "-").replace("/", "-")
    partial = "" if report["meta"]["complete"] else "-partial"
    stem = os.path.join(out, f"{report['meta']['date'][:10]}-intents-{model}{partial}")
    running = os.path.join(out, "intents-running.json")
    # Ghi sau mỗi câu vào một tệp tạm: lượt dừng giữa chừng (mạng, hết lượt gọi) vẫn giữ các câu đã hỏi.
    with open(stem + ".json" if final else running, "w", encoding="utf-8") as file:
        file.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    if final:
        with open(stem + ".md", "w", encoding="utf-8") as file:
            file.write(report_.markdown(report))
        if os.path.exists(running):
            os.remove(running)
    return stem


def run(args: argparse.Namespace) -> int:
    loaded = iset.load(args.app)
    chosen = [
        c for c in loaded.cases if not args.only or c.key in args.only or c.key.split("/")[1] in args.only
    ]
    if not chosen:
        raise SystemExit(f"Không có câu nào khớp --only ({', '.join(args.only or ())}).")
    base = (env_value("MORTISE_PUBLIC_URL") or "http://localhost:9080").rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise SystemExit(f"MORTISE_PUBLIC_URL phải bắt đầu bằng http:// hay https://, nhận: {base}.")
    password = env_value("DEMO_USER_PASSWORD")
    if not password:
        raise SystemExit("Thiếu DEMO_USER_PASSWORD (biến môi trường hay .env).")
    sessions = {role: Session(base, account, password) for role, account in loaded.accounts.items()}
    results: list[dict] = []
    total = len(chosen) * args.repeat
    for repeat in range(1, args.repeat + 1):
        for case in chosen:
            results.append(
                {**ask_case(base, sessions[case.role], loaded, case, args.delay), "repeat": repeat}
            )
            print(
                f"[{len(results)}/{total}] {case.key}: {results[-1]['verdict']} ({results[-1]['seconds']} s)",
                flush=True,
            )
            partial = {"meta": meta(loaded, results, args, False), "results": results}
            write(partial, args.out, final=False)
    complete = len(chosen) == len(loaded.cases) and not any(r["verdict"] == "error" for r in results)
    report = {
        "meta": meta(loaded, results, args, complete),
        "summary": report_.summary(results),
        "results": results,
    }
    stem = write(report, args.out, final=True)
    print(report_.markdown(report))
    print(f"Đã ghi {stem}.json và .md")
    return 1 if report["summary"]["errors"] else 0


def check(apps: list[str]) -> int:
    found = [problem for app in apps for problem in iset.problems(app)]
    if found:
        print("\n".join(found), file=sys.stderr)
        return 1
    for app in apps:
        loaded = iset.load(app)
        counts = {}
        for case in loaded.cases:
            group = "routes" if case.key.startswith("routes/") else case.role
            key = (group, case.expect.get("decision", "-"))
            counts[key] = counts.get(key, 0) + 1
        print(
            f"Bộ câu đo hỏi dữ liệu hợp lệ: {app}, {len(loaded.cases)} câu hỏi thật "
            f"({', '.join(f'{g} {d} {n}' for (g, d), n in sorted(counts.items()))})"
        )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Đo trợ lý hỏi dữ liệu theo ý định, theo vai trò.")
    parser.add_argument(
        "apps", nargs="+", help="apps/<gói> có tests/assistant-intents/ và tests/assistant-routes.yaml"
    )
    parser.add_argument("--check", action="store_true", help="chỉ kiểm bộ câu, không gọi trợ lý")
    parser.add_argument(
        "--only", type=lambda v: [i for i in v.split(",") if i], help="mã câu, ví dụ user/excess"
    )
    parser.add_argument("--repeat", type=int, default=1, help="số lần hỏi mỗi câu")
    # Cổng cho mỗi token 20 lần gọi trợ lý mỗi phút (core/apisix/apisix.yaml); 3 giây giữa hai lần gọi giữ
    # dưới mức đó cả khi trợ lý trả lời ngay, và giãn lượt gọi tới API ngoài có hạn mức theo phút.
    parser.add_argument("--delay", type=float, default=3.0, help="số giây chờ sau mỗi lần gọi")
    parser.add_argument(
        "--out", default=os.path.join(ROOT, "docs/assistant-eval"), help="thư mục ghi kết quả"
    )
    args = parser.parse_args()
    if args.check:
        return check(args.apps)
    if len(args.apps) != 1 or args.repeat < 1 or args.delay < 0:
        raise SystemExit(
            "Đo từng gói một, REPEAT từ 1, DELAY không âm: make assistant-eval-intents APP=<gói>."
        )
    args.app = args.apps[0]
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
