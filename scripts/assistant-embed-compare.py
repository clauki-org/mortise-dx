# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# So mô hình embedding ở riêng bước tìm đoạn (ADR 0080), không gọi LLM nên không lẫn độ chậm của nó.
# Chấm trên các đoạn còn hiệu lực: hit@1, hit@3, MRR, và một ngưỡng tách được bao nhiêu câu ngoài phạm vi.
#   ollama:<mô hình>   gọi Ollama của lõi đang chạy, từ trong container assistant
#   st:<mô hình>       sentence-transformers trên máy chạy lệnh; +pyvi tách từ, +e5 thêm tiền tố query/passage
import argparse
import functools
import json
import math
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
# Chạy trong container assistant: chỉ nó thấy Ollama trong mạng nội bộ của compose.
OLLAMA_EMBED = """
import json, sys, httpx
d = json.load(sys.stdin)
r = httpx.post("http://ollama:11434/api/embed", json={"model": d["model"], "input": d["texts"]}, timeout=600)
r.raise_for_status()
print(json.dumps(r.json()["embeddings"]))
"""


def load(app: str) -> tuple[list[dict], list[dict]]:
    passages = []
    for path in sorted((ROOT / "apps" / app / "knowledge").glob("*.yaml")):
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        for p in doc["passages"]:
            text = " ".join(p["text"].split())
            current = not p.get("superseded_by")
            passages.append({"id": f"{doc['id']}/{p['id']}", "text": text, "current": current})
    questions_file = ROOT / "apps" / app / "tests" / "assistant-questions.yaml"
    raw = yaml.safe_load(questions_file.read_text(encoding="utf-8"))
    questions = [
        {
            "q": " ".join(q["question"].split()),
            "kind": q["kind"],
            "expect": q.get("expect", []),
            "refuse": bool(q.get("refuse")),
        }
        for q in raw["questions"]
    ]
    return passages, questions


def embed_ollama(model: str, texts: list[str]) -> list[list[float]]:
    payload = json.dumps({"model": model, "texts": texts})
    try:
        out = subprocess.run(  # noqa: S603
            ["docker", "compose", "exec", "-T", "assistant", "python", "-c", OLLAMA_EMBED],  # noqa: S607
            input=payload,
            capture_output=True,
            text=True,
            check=True,
            cwd=ROOT,
        )
    except subprocess.CalledProcessError as err:
        sys.exit(
            f"Không tính được véc-tơ bằng {model}: {err.stderr.strip()[-300:]}\n"
            "Cần lõi đang chạy và make ai-up đã tải mô hình."
        )
    return json.loads(out.stdout)


@functools.cache
def st_model(name: str):
    from sentence_transformers import SentenceTransformer  # chỉ cần khi so mô hình st:

    return SentenceTransformer(name, device="cpu")


def embed_st(spec: str, texts: list[str], role: str) -> tuple[list[list[float]], int]:
    name, *opts = spec.split("+")
    model = st_model(name)
    if "pyvi" in opts:
        from pyvi.ViTokenizer import tokenize

        texts = [tokenize(t) for t in texts]
    if "e5" in opts:
        texts = [f"{role}: {t}" for t in texts]
    cut = sum(len(model.tokenizer(t)["input_ids"]) > model.max_seq_length for t in texts)
    return model.encode(texts, normalize_embeddings=True).tolist(), cut


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def score(passages: list[dict], questions: list[dict], pv: list, qv: list) -> dict:
    current = [i for i, p in enumerate(passages) if p["current"]]
    ranks, tops = [], []
    for qi, q in enumerate(questions):
        sims = sorted(((cosine(qv[qi], pv[i]), passages[i]["id"]) for i in current), reverse=True)
        tops.append((sims[0][0], q["refuse"]))
        if not q["refuse"]:
            rank = next((r for r, (_, pid) in enumerate(sims, 1) if pid in q["expect"]), None)
            ranks.append((q["kind"], rank))
    # Ngưỡng tốt nhất: câu có đáp án phải đạt ngưỡng, câu ngoài phạm vi phải dưới ngưỡng.
    split = max(sum((s >= t) != refuse for s, refuse in tops) for t, _ in tops)
    hit = lambda rs, k: sum(r is not None and r <= k for r in rs)  # noqa: E731
    by_kind = {}
    for kind in sorted({k for k, _ in ranks}):
        rs = [r for k, r in ranks if k == kind]
        by_kind[kind] = f"{hit(rs, 1)}/{len(rs)}"
    rs = [r for _, r in ranks]
    return {
        "hit1": f"{hit(rs, 1)}/{len(rs)}",
        "hit3": f"{hit(rs, 3)}/{len(rs)}",
        "mrr": round(sum(1 / r for r in rs if r) / len(rs), 2),
        "hit1_by_kind": by_kind,
        "out_of_scope_split": f"{split}/{len(tops)}",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", nargs="+", help="ollama:<mô hình> hay st:<mô hình>[+pyvi][+e5]")
    parser.add_argument("--app", default="facilities-commune")
    args = parser.parse_args()
    passages, questions = load(args.app)
    print(f"{len(passages)} đoạn ({sum(p['current'] for p in passages)} còn hiệu lực), {len(questions)} câu")
    for spec in args.models:
        kind, _, name = spec.partition(":")
        if kind == "ollama":
            pv = embed_ollama(name, [p["text"] for p in passages])
            qv, cut = embed_ollama(name, [q["q"] for q in questions]), 0
        elif kind == "st":
            pv, cut = embed_st(name, [p["text"] for p in passages], "passage")
            qv, _ = embed_st(name, [q["q"] for q in questions], "query")
        else:
            sys.exit(f"Mô hình phải viết ollama:<tên> hay st:<tên>, nhận {spec}")
        result = score(passages, questions, pv, qv)
        result["truncated_passages"] = cut
        print(json.dumps({"model": spec, **result}, ensure_ascii=False))


if __name__ == "__main__":
    main()
