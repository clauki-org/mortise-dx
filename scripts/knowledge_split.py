# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Tách chữ của một văn bản pháp luật thành đoạn theo điều, khoản, và viết bản nháp knowledge (ADR 0082) theo
# contracts/knowledge.schema.json. Không gọi mạng hay tệp, nên scripts/test_knowledge.py kiểm được bằng chữ
# mẫu. Mã và nhãn theo cách các tệp đã soát của gói đặt: art-3-cl-1, "Điều 3 khoản 1"; số khoản nằm ở nhãn,
# không lặp ở đầu `text`. Chữ giữ nguyên văn, chỉ gom khoảng trắng.

import re
import unicodedata

import yaml

ARTICLE = re.compile(r"^Điều\s+(\d+)\s*[.:]\s*(.*)$")
CLAUSE = re.compile(r"^(\d+)\.\s+(\S.*)$")
# Chương, mục kết thúc đoạn đang dở; tên chương không thuộc điều nào nên bị bỏ tới điều kế tiếp. Số chương
# nhận mọi chữ ngắn vì OCR hay đọc sai số La Mã (II thành H); phần sau số phải trống hay viết hoa toàn bộ, để
# câu "Mục 2 Chương II của Nghị định này" bị ngắt dòng không bị coi là tiêu đề.
HEADING = re.compile(r"^(Chương|CHƯƠNG|Mục|MỤC)\s+\S{1,6}(\s+(?P<title>.*))?$")
# Phần ký và nơi nhận đứng sau điều cuối; không cắt ở đây thì chữ đó dính vào khoản cuối.
END = re.compile(r"^(Nơi nhận|TM\.|KT\.|PHỤ LỤC|Phụ lục\s+[IVXLC\d]+\s*$)")
# Dòng mở một ý mới trong khoản: điểm a), b), gạch đầu dòng.
POINT = re.compile(r"^([a-zđ]\)|[-+*])\s")
PAGE_NUMBER = re.compile(r"^\d{1,3}$")


def clean_lines(text: str) -> list[str]:
    """Dòng đã gom khoảng trắng. NFC vì chữ Việt từ PDF hay OCR có khi ở dạng tổ hợp, khi đó "Điều"
    không khớp và câu trích không so được với câu người gõ. Dòng chỉ có số trang bị bỏ; dòng trống giữ để
    biết chỗ ngắt đoạn."""
    lines = []
    for raw in unicodedata.normalize("NFC", text).replace("\f", "\n").splitlines():
        line = " ".join(raw.split())
        if PAGE_NUMBER.match(line):
            continue
        lines.append(line)
    return lines


def _join(lines: list[str]) -> str:
    """Nối các dòng bị ngắt do khổ giấy thành câu; xuống dòng chỉ giữ ở chỗ hết ý (dòng trống, dòng
    trước kết thúc bằng . : ;, dòng sau là điểm a), b))."""
    paragraphs: list[str] = []
    current = ""
    for line in lines:
        if not line:
            if current:
                paragraphs.append(current)
            current = ""
            continue
        if current and (current[-1] in ".:;" or POINT.match(line)):
            paragraphs.append(current)
            current = line
        else:
            current = f"{current} {line}".strip()
    if current:
        paragraphs.append(current)
    return "\n".join(paragraphs)


def is_heading(line: str) -> bool:
    found = HEADING.match(line)
    if not found:
        return False
    title = found.group("title") or ""
    return title == title.upper()


def split(text: str) -> list[dict]:
    """Đoạn theo điều, khoản. Điều phải tăng dần và khoản phải đúng số kế tiếp (1, 2, 3...), để dòng
    bắt đầu bằng "2025." do ngắt dòng không bị coi là khoản mới. Phần mở đầu của điều có khoản thành
    đoạn riêng mang nhãn "Điều N"; điều không có khoản là một đoạn. Tên điều ở dòng "Điều N." không giữ,
    trừ khi điều chỉ có dòng đó ("Điều 3. Quyết định này có hiệu lực từ ngày ký.")."""
    passages: list[dict] = []
    article, clause, body, skipping, title = None, 0, [], False, ""

    def close(article_ends: bool = True) -> None:
        nonlocal body
        if article is not None and article_ends and not clause and not any(body) and title:
            body = [title]
        if article is None or not any(body):
            return
        suffix = f"-cl-{clause}" if clause else ""
        label = f"Điều {article}" + (f" khoản {clause}" if clause else "")
        passages.append({"id": f"art-{article}{suffix}", "label": label, "text": _join(body)})

    for line in clean_lines(text):
        found = ARTICLE.match(line)
        if found and (article is None or int(found.group(1)) > article):
            close()
            article, clause, body, skipping = int(found.group(1)), 0, [], False
            title = found.group(2)
            continue
        if article is not None and END.match(line):
            break
        if is_heading(line):
            close()
            body, skipping = [], True
            continue
        if article is None or skipping:
            continue
        found = CLAUSE.match(line)
        if found and int(found.group(1)) == clause + 1:
            close(article_ends=False)
            clause, body = clause + 1, [found.group(2)]
            continue
        body.append(line)
    close()
    return passages


class _Dumper(yaml.SafeDumper):
    pass


def _text(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
    # Chữ dài viết dạng gập (>-) như các tệp đã soát, để người soát đọc được trong trình soạn thảo.
    style = ">" if len(value) > 80 or "\n" in value else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style=style)


_Dumper.add_representer(str, _text)

HEADER = """# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# BẢN NHÁP do `make knowledge-fetch` sinh (ADR 0082). Không được nạp: bộ cài bỏ qua mọi tệp *.draft.yaml.
# {kind}
# Trước khi dùng: đối chiếu từng đoạn với bản gốc ở `source`, sửa `title`, bỏ đoạn không cần, thêm
# `superseded_by` nếu có, rồi đổi tên thành {final} và thêm vào mục `knowledge` của app.yaml.
# Chữ chỉ được gom khoảng trắng; số khoản nằm ở nhãn, không lặp ở đầu `text`; tên điều không giữ. Phụ lục,
# bảng và phần sau chữ ký không được tách.

"""
OCR = "Chữ lấy bằng OCR (tesseract, tiếng Việt) từ bản quét: soát từng dòng với ảnh trang, OCR hay sai dấu."
TEXT_LAYER = "Chữ lấy từ lớp chữ của tệp gốc; vẫn phải soát, nhất là chỗ ngắt dòng và ngắt trang."


def render(document: dict, ocr: bool) -> str:
    """Nội dung tệp nháp: lời dặn ở đầu rồi YAML của văn bản."""
    body = yaml.dump(document, Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=110)
    header = HEADER.format(kind=OCR if ocr else TEXT_LAYER, final=f"{document['id']}.yaml")
    return header + body
