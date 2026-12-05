# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Dựng tệp .docx nhỏ trong bộ nhớ cho kiểm thử văn bản đơn vị (ADR 0119), để repo không phải chứa tệp nhị
# phân. Chỉ có các phần mà docx_text.py đọc: danh mục kiểu nội dung, thân văn bản, kiểu đoạn và số thứ tự tự
# động.

import io
import zipfile
from xml.sax.saxutils import escape

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MAIN = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
MACRO = "application/vnd.ms-word.document.macroEnabled.main+xml"

STYLES = f"""<?xml version="1.0" encoding="UTF-8"?>
<w:styles xmlns:w="{W_NS}">
  <w:style w:type="paragraph" w:styleId="u1"><w:name w:val="heading 1"/></w:style>
  <w:style w:type="paragraph" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
</w:styles>"""

NUMBERING = f"""<?xml version="1.0" encoding="UTF-8"?>
<w:numbering xmlns:w="{W_NS}">
  <w:abstractNum w:abstractNumId="0">
    <w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="decimal"/><w:lvlText w:val="%1."/></w:lvl>
    <w:lvl w:ilvl="1"><w:start w:val="1"/><w:numFmt w:val="lowerLetter"/><w:lvlText w:val="%2)"/></w:lvl>
  </w:abstractNum>
  <w:num w:numId="7"><w:abstractNumId w:val="0"/></w:num>
</w:numbering>"""


def paragraph(text: str, style: str | None = None, level: int | None = None) -> str:
    props = ""
    if style:
        props += f'<w:pStyle w:val="{style}"/>'
    if level is not None:
        props += f'<w:numPr><w:ilvl w:val="{level}"/><w:numId w:val="7"/></w:numPr>'
    props = f"<w:pPr>{props}</w:pPr>" if props else ""
    return f'<w:p>{props}<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'


def table(rows: list[list[str]]) -> str:
    cells = "".join(
        "<w:tr>" + "".join(f"<w:tc>{paragraph(cell)}</w:tc>" for cell in row) + "</w:tr>" for row in rows
    )
    return f"<w:tbl>{cells}</w:tbl>"


def docx(body: str, main_type: str = MAIN, extra: dict[str, bytes] | None = None) -> bytes:
    types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        f'<Override PartName="/word/document.xml" ContentType="{main_type}"/></Types>'
    )
    document = (
        f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="{W_NS}">'
        f"<w:body>{body}</w:body></w:document>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as package:
        package.writestr("[Content_Types].xml", types)
        package.writestr("word/document.xml", document)
        package.writestr("word/styles.xml", STYLES)
        package.writestr("word/numbering.xml", NUMBERING)
        for name, content in (extra or {}).items():
            package.writestr(name, content)
    return buffer.getvalue()


def legal() -> bytes:
    """Quy chế theo điều, khoản; khoản 1, 2 của Điều 2 là số tự động của Word."""
    return docx(
        paragraph("QUY CHẾ LÀM VIỆC")
        + paragraph("Điều 1. Phạm vi")
        + paragraph("Quy chế này áp dụng cho cán bộ của xã.")
        + paragraph("Điều 2. Giờ làm việc")
        + paragraph("Buổi sáng bắt đầu lúc 7 giờ 30.", level=0)
        + paragraph("Buổi chiều bắt đầu lúc 13 giờ 30.", level=0)
        + paragraph("Điều 3. Họp giao ban")
        + paragraph("Họp giao ban vào sáng thứ Hai hằng tuần tại phòng họp tầng 2.")
    )


def plan() -> bytes:
    """Kế hoạch không theo điều, khoản: tiêu đề kiểu "heading 1" với mã kiểu Việt hóa, kèm một bảng."""
    return docx(
        paragraph("Mục tiêu", style="u1")
        + paragraph("Phủ sóng dịch vụ công trực tuyến cho mọi thôn.")
        + paragraph("Lịch triển khai", style="u1")
        + table([["Thôn", "Tháng"], ["Thôn Đông", "Tháng 3"]])
    )
