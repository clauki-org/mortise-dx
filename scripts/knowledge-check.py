# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# make knowledge-check (ADR 0082): với mỗi văn bản trong apps/<gói>/knowledge/*.yaml (không tính bản nháp),
# hỏi Gemini có Google Search văn bản nào sửa đổi, thay thế, bãi bỏ nó, rồi in văn bản mô hình nêu và địa chỉ
# thuộc nguồn chính thức kèm lệnh make knowledge-fetch. Chỉ đọc, không sửa tệp nào. Chỉ tên và số hiệu của văn
# bản (`title`, có số hiệu) cùng lời dặn cố định rời máy chủ. Mã thoát: 0 không thấy gì mới, 3 thấy văn bản
# sửa đổi chưa có trong kho, để chạy theo lịch thì biết khi nào báo.

import argparse
import glob
import os
import sys

import knowledge_gemini as gemini
import yaml
from knowledge_sources import suggest_id

FOUND = 3
PROMPT = (
    "Liệt kê các văn bản pháp luật Việt Nam ban hành sau văn bản sau và sửa đổi, bổ sung, thay thế "
    "hay bãi bỏ nó: "
    "{title}. {domains} Không nêu chính văn bản đó. {answer}"
)


def knowledge(app: str) -> list[dict]:
    paths = sorted(p for p in glob.glob(f"apps/{app}/knowledge/*.yaml") if not p.endswith(".draft.yaml"))
    if not paths:
        raise SystemExit(f"apps/{app}/knowledge/ không có văn bản nào.")
    found = []
    for path in paths:
        with open(path, encoding="utf-8") as file:
            found.append(yaml.safe_load(file))
    return found


def report(app: str, document: dict, response: dict, known: set[str]) -> bool:
    """In kết quả của một văn bản; True khi có văn bản sửa đổi chưa có trong kho."""
    print(f"== {document['id']}: {document['title']}")
    listed = gemini.documents(response)
    # Không đọc được câu trả lời thì không được báo "không thấy": lượt chạy theo lịch sẽ tưởng kho còn mới.
    if listed is None:
        raise SystemExit(f"{document['id']}: không đọc được câu trả lời của Gemini; chạy lại sau.")
    named = [item for item in listed if suggest_id(item["number"]) != document["id"]]
    new = [item for item in named if suggest_id(item["number"]) not in known]
    if not named:
        print("   không thấy văn bản sửa đổi")
        return False
    for item in named:
        mark = "đã có trong kho" if item not in new else "chưa có trong kho"
        print(
            f"   Mô hình nêu (chưa kiểm): {item['number']}, ban hành {item.get('issued') or 'không rõ'}, "
            f"{item.get('title', '')} ({mark})"
        )
    for item in gemini.candidates(response, gemini.resolve):
        print(f"   {item['url']} ({item['title']})")
        print(f"     {gemini.fetch_command(app, item['url'], gemini.id_for(item['url'], new or named))}")
    return bool(new)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", required=True)
    args = parser.parse_args()
    if not os.path.isfile(f"apps/{args.app}/app.yaml"):
        raise SystemExit(f"Không có gói apps/{args.app} (thiếu app.yaml).")
    documents = knowledge(args.app)
    known = {document["id"] for document in documents}
    found = False
    for document in documents:
        prompt = PROMPT.format(
            title=document["title"], domains=gemini.domains_hint(), answer=gemini.ANSWER_FORMAT
        )
        found = report(args.app, document, gemini.ask(prompt), known) or found
    return FOUND if found else 0


if __name__ == "__main__":
    sys.exit(main())
