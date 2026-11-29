# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# make knowledge-fetch (ADR 0082): tải một văn bản pháp luật từ nguồn chính thức
# (scripts/knowledge_sources.py), lấy chữ (knowledge_extract.py), tách điều, khoản (knowledge_split.py) và ghi
# bản nháp apps/<gói>/knowledge/<mã>.draft.yaml. Bản nháp không được nạp cho tới khi người soát đổi tên nó;
# lệnh này không đụng app.yaml hay CSDL.

import argparse
import datetime
import hashlib
import os
import sys

import knowledge_extract
import knowledge_split
from knowledge_sources import SLUG, download, refusal


def arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--id", required=True)
    parser.add_argument("--title", default="")
    parser.add_argument(
        "--out", default="", help="ghi bản nháp ra tệp này thay cho thư mục knowledge của gói"
    )
    parser.add_argument("--force", action="store_true", help="ghi đè bản nháp đã có")
    return parser.parse_args()


def target(args: argparse.Namespace) -> str:
    # Mã gói và mã văn bản thành đường dẫn tệp, nên phải đúng dạng slug trước khi ghép.
    for name, value in (("APP", args.app), ("ID", args.id)):
        if not SLUG.match(value):
            raise SystemExit(f"{name}={value!r}: chỉ dùng chữ thường, số và gạch nối, ví dụ nd-155-2025.")
    if not os.path.isfile(f"apps/{args.app}/app.yaml"):
        raise SystemExit(f"Không có gói apps/{args.app} (thiếu app.yaml).")
    path = args.out or f"apps/{args.app}/knowledge/{args.id}.draft.yaml"
    # Bản nháp đã có có thể đang được soát; ghi đè mất phần đã sửa.
    if os.path.exists(path) and not args.force:
        raise SystemExit(f"{path} đã có. Xóa tệp đó hay chạy lại với FORCE=yes để ghi đè.")
    return path


def text_of(content: bytes, kind: str, charset: str | None) -> tuple[str, bool]:
    # Nhận PDF theo mấy byte đầu: cổng hay trả PDF với Content-Type chung chung.
    if content.startswith(b"%PDF-"):
        return knowledge_extract.from_pdf(content)
    if kind in ("text/html", "application/xhtml+xml"):
        return knowledge_extract.from_html(content, charset), False
    raise SystemExit(f"Bản gốc không phải PDF hay HTML (Content-Type {kind}); chưa lấy được chữ từ loại này.")


def main() -> int:
    args = arguments()
    reason = refusal(args.url)
    if reason:
        raise SystemExit(f"Từ chối: {reason}. Chỉ tải từ nguồn chính thức (scripts/knowledge_sources.py).")
    path = target(args)
    content, kind, charset, final = download(args.url)
    text, ocr = text_of(content, kind, charset)
    passages = knowledge_split.split(text)
    if not passages:
        raise SystemExit('Không tách được điều nào (không thấy dòng bắt đầu bằng "Điều 1."); kiểm bản gốc.')
    document = {
        "id": args.id,
        "title": args.title or f"{args.id} (sửa tên văn bản khi soát)",
        "source": {
            "url": final,
            "sha256": hashlib.sha256(content).hexdigest(),
            "retrieved": datetime.date.today().isoformat(),
        },
        "passages": passages,
    }
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        file.write(knowledge_split.render(document, ocr))
    print(f"{path}: {len(passages)} đoạn, {'OCR, phải soát từng dòng' if ocr else 'từ lớp chữ'}.")
    print(
        f"Soát xong thì đổi tên thành {args.id}.yaml và thêm vào mục knowledge của apps/{args.app}/app.yaml."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
