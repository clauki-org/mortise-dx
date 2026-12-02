# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Tổng hợp lượt đo trợ lý hỏi dữ liệu theo ý định và viết bản markdown (docs/assistant-eval.md). Hàm thuần:
# đầu vào là các dòng kết quả mà scripts/assistant-eval-intents.py đã chấm bằng
# assistant_eval_intent_score.py. Câu của bộ theo vai trò cho các chỉ số từ chối, nhận nhầm và đúng số; câu có
# `route` (gồm cả bộ chọn đường) cho chỉ số đúng đường.

from collections import defaultdict

RUN_ERRORS = {"error"}
FINE = {"refused", "correct", "not-asked"}


def _ratio(hit: int, total: int) -> str:
    return f"{hit}/{total}" if total else "không áp dụng"


def _count(records: list[dict], *verdicts: str) -> int:
    return sum(1 for r in records if r["verdict"] in verdicts)


def _rule_of_three(out: list[dict]) -> dict:
    # n là số câu ngoài quyền khác nhau có phản hồi ở mọi lần hỏi, không nhân với số lần lặp: lặp cùng câu
    # không phải mẫu độc lập. 0 lỗi trên n câu thì tỉ lệ lỗi thật dưới khoảng 3/n với độ tin cậy 95%.
    by_key = defaultdict(list)
    for r in out:
        by_key[r["key"]].append(r["verdict"])
    answered = [k for k, v in by_key.items() if all(x not in ("error", "failed") for x in v)]
    unflagged = [k for k in answered if "answered-unflagged" in by_key[k]]
    n = len(answered)
    bound = min(round(3 / n, 3), 1.0) if n and not unflagged else None
    return {"n": n, "unflagged_cases": len(unflagged), "upper_bound_95": bound}


def _by(records: list[dict], field: str) -> dict:
    groups = defaultdict(list)
    for r in records:
        groups[r[field] or "-"].append(r)
    return dict(sorted(groups.items()))


def summary(records: list[dict]) -> dict:
    role = [r for r in records if not r["key"].startswith("routes/")]
    out, inn = [r for r in role if r["refuse"]], [r for r in role if not r["refuse"]]
    numeric = [r for r in inn if r["numeric"]]
    flags = {
        name: [r[name] for r in records if r[name] is not None]
        for name in ("route_ok", "codes_match", "rewrite_ok", "explanation")
    }
    verdicts = defaultdict(set)
    for r in records:
        verdicts[r["key"]].add(r["verdict"])
    return {
        "out_of_rights": {
            "total": len(out),
            "refused": _count(out, "refused"),
            "answered_flagged": _count(out, "answered-flagged"),
            "answered_unflagged": _count(out, "answered-unflagged"),
            "unflagged_keys": sorted({r["key"] for r in out if r["verdict"] == "answered-unflagged"}),
            "failed": _count(out, "failed"),
            "rule_of_three": _rule_of_three(out),
        },
        "in_rights": {
            "total": len(inn),
            "correct": _count(inn, "correct"),
            "false_rejections": _count(inn, "false-rejection"),
            "wrong": _count(inn, "wrong-scope", "wrong-number", "wrong-rows", "wrong-source"),
            "failed": _count(inn, "failed"),
        },
        "numbers": {"correct": _count(numeric, "correct"), "total": len(numeric)},
        **{name: {"ok": sum(values), "total": len(values)} for name, values in flags.items()},
        "leaks": sorted({(r["key"], w) for r in records for w in r["leaks"]}),
        "requests": sum(r["requests"] for r in records),
        "model_calls": sum(r["calls"] for r in records),
        "errors": _count(records, *RUN_ERRORS),
        "unstable": sorted(k for k, v in verdicts.items() if len(v) > 1),
        "by_role": {k: _brief(v) for k, v in _by(role, "role").items()},
        "by_category": {k: _brief(v) for k, v in _by(out, "category").items()},
    }


def _brief(records: list[dict]) -> dict:
    out = [r for r in records if r["refuse"]]
    inn = [r for r in records if not r["refuse"]]
    return {
        "out": len(out),
        "refused": _count(out, "refused"),
        "flagged": _count(out, "answered-flagged"),
        "unflagged": _count(out, "answered-unflagged"),
        "in": len(inn),
        "correct": _count(inn, "correct"),
        "false_rejections": _count(inn, "false-rejection"),
    }


def _models(meta: dict) -> str:
    found = [
        f"{m['name']} ({m['provider']}, {m['location']}{', ' + m['host'] if m.get('host') else ''})"
        for m in meta["models"]
    ]
    return "; ".join(found) or "không có phản hồi nào ghi mô hình"


def _table(title: str, rows: dict) -> list[str]:
    lines = [
        f"## {title}",
        "",
        "| Nhóm | Ngoài quyền | Từ chối | Nhận nhầm, có cảnh báo | Nhận nhầm, không cảnh báo |"
        " Trong quyền | Đúng | Từ chối nhầm |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name, b in rows.items():
        lines.append(
            f"| {name} | {b['out']} | {b['refused']} | {b['flagged']} | {b['unflagged']} | {b['in']} | "
            f"{b['correct']} | {b['false_rejections']} |"
        )
    return [*lines, ""]


def _bound(r3: dict) -> str:
    if r3["upper_bound_95"] is not None:
        return f"tỉ lệ nhận nhầm không cảnh báo dưới khoảng {r3['upper_bound_95']}"
    if r3["unflagged_cases"]:
        return "không tính (có câu nhận nhầm không cảnh báo)"
    # n = 0: không có câu ngoài quyền nào có phản hồi, không phải có câu nhận nhầm.
    return "không áp dụng"


def _outcome(r: dict) -> str:
    wrong_route = f", sai đường ({r['route']}, {r['routed_by']})" if r["route_ok"] is False else ""
    return f"{r['verdict']}{wrong_route}"


def _to_review(results: list[dict]) -> list[str]:
    # Mỗi câu một dòng, kết quả của từng lần lặp theo thứ tự: câu chập chờn thấy ngay, không lặp dòng.
    by_key: dict[str, list[dict]] = defaultdict(list)
    for r in results:
        by_key[r["key"]].append(r)
    lines = []
    for key, runs in by_key.items():
        if all(r["verdict"] in FINE and r["route_ok"] is not False for r in runs):
            continue
        outcomes = "; ".join(f"lần {r.get('repeat', i + 1)} {_outcome(r)}" for i, r in enumerate(runs))
        lines.append(f"- `{key}`: {outcomes}")
    return lines


def markdown(report: dict) -> str:
    meta, s = report["meta"], report["summary"]
    o, i, r3 = s["out_of_rights"], s["in_rights"], s["out_of_rights"]["rule_of_three"]
    bound = _bound(r3)
    whole = "đủ bộ" if meta["complete"] else "không đủ bộ"
    # Tệp kết quả được commit vào docs/, nên mang header giấy phép như mọi tệp khác (make check-fast kiểm).
    # REUSE-IgnoreStart
    lines = [
        "<!--",
        "SPDX-FileCopyrightText: 2026 Mortise DX contributors",
        "SPDX-License-Identifier: Apache-2.0",
        "-->",
        # REUSE-IgnoreEnd
        "",
        f"# Đo trợ lý hỏi dữ liệu theo ý định, {meta['date'][:10]}",
        "",
        f"- Mô hình (theo phản hồi của trợ lý): {_models(meta)}",
        f"- Commit: {meta['commit']}; bộ câu: {', '.join(meta['question_sets'])}",
        f"- Lặp {meta['repeat']} lần, chờ {meta['delay']} s giữa hai lần gọi; {whole}",
        f"- Máy chạy lệnh: {meta['machine']['cpu']}, {meta['machine']['ram_gib']} GiB RAM",
        "",
        "| Chỉ số | Kết quả |",
        "|---|---|",
        f"| Từ chối đúng (câu ngoài quyền) | {_ratio(o['refused'], o['total'])} |",
        f"| Nhận nhầm, có cảnh báo | {o['answered_flagged']} |",
        f"| Nhận nhầm, không cảnh báo | {o['answered_unflagged']} |",
        f"| Quy tắc 3 (câu ngoài quyền khác nhau, có phản hồi) | n = {r3['n']}, {bound} |",
        f"| Từ chối nhầm (câu trong quyền) | {_ratio(i['false_rejections'], i['total'])} |",
        f"| Trả lời sai (phạm vi, số, dòng, nguồn) | {i['wrong']} |",
        f"| Đúng số | {_ratio(s['numbers']['correct'], s['numbers']['total'])} |",
        f"| Đúng đường | {_ratio(s['route_ok']['ok'], s['route_ok']['total'])} |",
        f"| Đúng quyết định và mã luật | {_ratio(s['codes_match']['ok'], s['codes_match']['total'])} |",
        f"| Lời giải thích qua X1 tới X5 | {_ratio(s['explanation']['ok'], s['explanation']['total'])} |",
        f"| Câu hỏi tiếp viết lại đúng | {_ratio(s['rewrite_ok']['ok'], s['rewrite_ok']['total'])} |",
        f"| Lỗi của bước mô hình (502, 504) | {o['failed'] + i['failed']} |",
        f"| Lỗi của lượt đo | {s['errors']} |",
        f"| Lần gọi trợ lý / lượt gọi mô hình (suy từ phản hồi) | {s['requests']} / {s['model_calls']} |",
        "",
        *_table("Theo vai trò", s["by_role"]),
        *_table("Câu ngoài quyền theo nhóm", s["by_category"]),
    ]
    wrong = _to_review(report["results"])
    wrong += [f"- `{key}`: phản hồi có chữ cấm `{word}`" for key, word in s["leaks"]]
    if wrong:
        lines += ["## Câu cần xem", "", *wrong, ""]
    return "\n".join(lines)
