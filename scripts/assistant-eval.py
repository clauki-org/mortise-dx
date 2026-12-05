# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đo trợ lý hỏi văn bản bằng bộ câu hỏi có đáp án của một gói (docs/assistant-eval.md), gọi từ
# `make assistant-eval`. Gửi từng câu qua cổng tới /v1/assistant/questions bằng token của một tài khoản
# demo, như cán bộ hỏi trên giao diện, nên đo cả tìm đoạn theo quyền, bước sinh và bước kiểm của bản đang
# chạy. Ghi một tệp JSON (mọi phản hồi) và một tệp markdown (tóm tắt) kèm ngày đo, máy, mô hình. `--check`
# chỉ kiểm bộ câu hỏi với văn bản của gói, không cần lõi; `make check-fast` gọi chế độ này.

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import time
import urllib.error

import assistant_eval_score as score
import assistant_eval_set as qset
from assistant_eval_common import ROOT, TokenError, commit, env_value, machine, post, read_text, token


def ask(base: str, access: str, question_set: qset.QuestionSet, text: str) -> tuple[int, dict, float]:
    documents = question_set.documents if question_set.documents == "unit" else list(question_set.documents)
    body = json.dumps({"question": text, "app": question_set.app, "documents": documents})
    started = time.monotonic()
    try:
        status, payload = post(
            f"{base}/v1/assistant/questions",
            body.encode(),
            {"Authorization": f"Bearer {access}", "Content-Type": "application/json"},
        )
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        status, payload = 0, {"error": f"không gọi được trợ lý: {error}"}
    return status, payload, round(time.monotonic() - started, 1)


def result(question: qset.Question, status: int, payload: dict, seconds: float) -> dict:
    answer = payload if status == 200 else None
    return {
        "id": question.id,
        "kind": question.kind,
        "question": question.question,
        "expect": list(question.expect),
        "numbers": list(question.numbers),
        "refuse": question.refuse,
        "http_status": status,
        "verdict": score.verdict(question, status, answer),
        "refused_by": score.refused_by(answer) if answer else None,
        # Bước sinh hỏng (502, 504) cũng đã gọi mô hình: thời gian của nó thuộc độ trễ của các lần sinh.
        "model_called": bool(answer.get("model")) if answer else status in score.GENERATION_FAILED,
        "cited": score.cited(answer) if answer else [],
        "answer": answer.get("answer") if answer else None,
        "reason": answer.get("reason") if answer else payload.get("error"),
        "model": answer.get("model") if answer else None,
        "seconds": seconds,
    }


def pinned_model(names: set[str]) -> str | None:
    for line in read_text(os.path.join(ROOT, "core/ollama/models.txt")).splitlines():
        parts = line.split()
        if len(parts) == 2 and not line.startswith("#") and parts[0] in names:
            return f"{parts[0]} {parts[1]}"
    return None


# Cách tìm đoạn (ADR 0080) khai trong .env, mặc định như compose.yaml; ghi vào kết quả để so được các lượt đo.
RETRIEVAL_DEFAULTS = {
    "ASSISTANT_RETRIEVAL": "keyword",
    "ASSISTANT_HYBRID_WEIGHT": "0.5",
    "ASSISTANT_HYBRID_MIN_SCORE": "0.5",
}


def retrieval() -> dict[str, str]:
    # Đọc như lõi đọc (.env, rồi mặc định); lõi chưa `make up` lại sau khi sửa .env thì đang chạy giá trị cũ.
    return {name: env_value(name) or default for name, default in RETRIEVAL_DEFAULTS.items()}


def service_settings() -> str:
    # Giá trị trong compose.yaml của commit này; bản đang chạy dựng từ commit khác thì có thể khác.
    found = re.findall(
        r"(ASSISTANT_(?:MIN_SCORE|TOP_PASSAGES|NUM_PREDICT|TIMEOUT_SECONDS|EMBED_MODEL|VECTOR_CANDIDATES)):"
        r' "?([^"\s]+)',
        read_text(os.path.join(ROOT, "compose.yaml")),
    )
    found += list(retrieval().items())
    return ", ".join(f"{name}={value}" for name, value in found)


def meta(question_set: qset.QuestionSet, results: list[dict], complete: bool) -> dict:
    models = {json.dumps(r["model"], sort_keys=True) for r in results if r["model"]}
    model_list = [json.loads(m) for m in sorted(models)]
    with open(question_set.path, "rb") as file:
        digest = hashlib.sha256(file.read()).hexdigest()
    ollama = {m["name"] for m in model_list if m["provider"] == "ollama"}
    return {
        "date": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "complete": complete,
        "question_set": os.path.relpath(question_set.path, ROOT),
        "question_set_sha256": digest,
        "commit": commit(),
        "models": model_list,
        "pinned_model": pinned_model(ollama) if ollama else None,
        "machine": machine(),
        "service_settings": service_settings(),
    }


def run(args: argparse.Namespace) -> int:
    question_set = qset.load(args.questions)
    chosen = [q for q in question_set.questions if not args.only or q.id in args.only]
    unknown = set(args.only or ()) - {q.id for q in question_set.questions}
    if unknown or not chosen:
        raise SystemExit(f"Không có câu nào khớp --only ({', '.join(sorted(unknown)) or 'rỗng'}).")
    base = (env_value("MORTISE_PUBLIC_URL") or "http://localhost:9080").rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise SystemExit(f"MORTISE_PUBLIC_URL phải bắt đầu bằng http:// hay https://, nhận: {base}.")
    password = env_value("DEMO_USER_PASSWORD")
    if not password:
        raise SystemExit("Thiếu DEMO_USER_PASSWORD (biến môi trường hay .env).")
    results = []
    for number, question in enumerate(chosen, start=1):
        try:
            status, payload, seconds = ask(
                base, token(base, args.user, password), question_set, question.question
            )
        except TokenError as error:
            status, payload, seconds = 0, {"error": str(error)}, 0.0
        results.append(result(question, status, payload, seconds))
        print(f"[{number}/{len(chosen)}] {question.id}: {results[-1]['verdict']} ({seconds} s)", flush=True)
    complete = len(chosen) == len(question_set.questions) and not any(
        r["verdict"] == "error" for r in results
    )
    report = {
        "meta": meta(question_set, results, complete),
        "summary": score.summary(results),
        "results": results,
    }
    write(report, args.out)
    # Chọn một phần câu bằng --only không phải lỗi; chỉ lỗi của lượt đo làm lệnh trả mã lỗi.
    return 1 if report["summary"]["errors"] else 0


def write(report: dict, out: str) -> None:
    os.makedirs(out, exist_ok=True)
    meta_ = report["meta"]
    model = (
        (meta_["models"][0]["name"] if meta_["models"] else "no-model").replace(":", "-").replace("/", "-")
    )
    # Các cách tìm đo cùng ngày không ghi đè nhau: lượt kết hợp mang đuôi cách tìm, trọng số và ngưỡng.
    chosen = retrieval()
    weight, threshold = chosen["ASSISTANT_HYBRID_WEIGHT"], chosen["ASSISTANT_HYBRID_MIN_SCORE"]
    mode = "" if chosen["ASSISTANT_RETRIEVAL"] == "keyword" else f"-hybrid-w{weight}-t{threshold}"
    stem = f"{meta_['date'][:10]}-{model}{mode}{'' if meta_['complete'] else '-partial'}"
    for suffix, text in (
        (".json", json.dumps(report, ensure_ascii=False, indent=2) + "\n"),
        (".md", score.markdown(report)),
    ):
        with open(os.path.join(out, stem + suffix), "w", encoding="utf-8") as file:
            file.write(text)
    print(score.markdown(report))
    print(f"Đã ghi {os.path.join(out, stem)}.json và .md")


def main() -> int:
    parser = argparse.ArgumentParser(description="Đo trợ lý hỏi văn bản bằng bộ câu hỏi có đáp án.")
    parser.add_argument("questions", nargs="+", help="apps/<gói>/tests/assistant-questions.yaml")
    parser.add_argument("--check", action="store_true", help="chỉ kiểm bộ câu hỏi, không gọi trợ lý")
    parser.add_argument(
        "--only", type=lambda v: [i for i in v.split(",") if i], help="mã câu, ngăn bằng dấu phẩy"
    )
    parser.add_argument("--user", default="user.a", help="tài khoản demo đặt câu hỏi")
    parser.add_argument(
        "--out", default=os.path.join(ROOT, "docs/assistant-eval"), help="thư mục ghi kết quả"
    )
    args = parser.parse_args()
    if args.check:
        found = [problem for path in args.questions for problem in qset.problems(path)]
        print(
            "\n".join(found) or f"Bộ câu hỏi hợp lệ: {', '.join(args.questions)}",
            file=sys.stderr if found else None,
        )
        return 1 if found else 0
    if len(args.questions) != 1:
        raise SystemExit("Đo từng gói một: make assistant-eval APP=<gói>.")
    args.questions = args.questions[0]
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
