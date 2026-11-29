# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# make knowledge-find (ADR 0082): hỏi Gemini có Google Search nơi có bản gốc của một văn bản, in các địa chỉ
# thuộc nguồn chính thức kèm lệnh make knowledge-fetch cho từng địa chỉ. Không tải, không ghi gì vào repo;
# người chọn một địa chỉ rồi chạy lệnh tải. Chỉ câu tìm (QUERY) cùng lời dặn cố định rời máy chủ.

import argparse
import sys

import knowledge_gemini as gemini
from knowledge_sources import suggest_id

PROMPT = (
    "Tìm bản gốc của văn bản pháp luật Việt Nam sau: {query}. {domains} Nêu số hiệu, ngày ban hành "
    "và tình trạng "
    "hiệu lực nếu biết. {answer}"
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--query", required=True)
    parser.add_argument("--app", default="<gói>")
    args = parser.parse_args()
    if not args.query.strip():
        raise SystemExit('Cách dùng: make knowledge-find QUERY="<tên hay số hiệu văn bản>" [APP=<gói>]')
    response = gemini.ask(
        PROMPT.format(query=args.query, domains=gemini.domains_hint(), answer=gemini.ANSWER_FORMAT)
    )
    named = gemini.documents(response)
    if named is None:
        print("Không đọc được phần số hiệu, ngày trong câu trả lời của Gemini; vẫn liệt kê địa chỉ tìm được.")
        named = []
    for item in named:
        print(
            f"Mô hình nêu (chưa kiểm): {item['number']}, {item.get('title', '')}, "
            f"ban hành {item.get('issued') or 'không rõ'}, hiệu lực {item.get('status') or 'không rõ'}"
        )
    found = gemini.candidates(response, gemini.resolve)
    if not found:
        print("Không thấy địa chỉ nào thuộc nguồn chính thức. Thử câu tìm khác, hay tìm trên vbpl.vn.")
        return 0
    if not named and suggest_id(args.query):
        named = [{"number": args.query}]
    for index, item in enumerate(found, 1):
        print(f"{index}. {item['url']} ({item['title']})")
        print(f"   {gemini.fetch_command(args.app, item['url'], gemini.id_for(item['url'], named))}")
    print("Mở địa chỉ để chắc đúng văn bản trước khi tải; sửa ID nếu cần.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
