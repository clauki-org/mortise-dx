# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Lệnh tính véc-tơ cho đoạn văn bản (ADR 0080), chạy trong container assistant: scripts/app_embeddings.py
# trên máy chủ gọi qua `docker compose exec -T assistant python -m app.embed_cli`, vì Ollama không mở cổng
# ra máy chủ và câu hỏi phải được tính bằng đúng nhà cung cấp đã tính đoạn. Lệnh không đọc hay ghi CSDL; bộ
# cài đọc đoạn và ghi véc-tơ.
#   info       in JSON {provider, model, digest} của mô hình đang cấu hình
#   passages   đọc JSON danh sách chữ ở stdin, in JSON danh sách véc-tơ cùng thứ tự
# Mã thoát 3: chưa có mô hình (bộ cài bỏ qua, đoạn chưa có véc-tơ); 2: đầu vào sai.

import json
import sys

from .embedding import EmbeddingUnavailable, embedder

# Lô nhỏ để một lời gọi không vượt thời gian chờ của Ollama trên CPU.
BATCH = 16


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in ("info", "passages"):
        print("Cách dùng: python -m app.embed_cli info|passages", file=sys.stderr)
        return 2
    try:
        model = embedder()
        if argv[0] == "info":
            info = model.info
            print(json.dumps({"provider": info.provider, "model": info.model, "digest": info.digest}))
            return 0
        try:
            texts = json.load(sys.stdin)
        except ValueError:
            texts = None
        if not isinstance(texts, list) or not all(isinstance(text, str) for text in texts):
            print("stdin phải là JSON danh sách chữ", file=sys.stderr)
            return 2
        vectors = []
        for start in range(0, len(texts), BATCH):
            vectors += model.embed(texts[start : start + BATCH], "passage")
    except EmbeddingUnavailable as problem:
        print(f"Chưa tính được véc-tơ: {problem}", file=sys.stderr)
        return 3
    json.dump(vectors, sys.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
