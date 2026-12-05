# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm và đọc chữ của tệp Word (.docx) mà quản trị đơn vị tải lên làm văn bản của trợ lý (ADR 0118). Kiểm theo
# nội dung, không theo đuôi tệp: phải là gói ZIP của Office Open XML với phần chính là văn bản Word thường;
# tệp có macro, ActiveX, đối tượng nhúng, tệp có mật khẩu (định dạng OLE), tệp .doc cũ và XML có DOCTYPE bị từ
# chối. Đọc bằng zipfile và ElementTree của Python, không thêm thư viện: mỗi đoạn Word một khối chữ, giữ số
# thứ tự tự động (1., a)) vì bộ tách đoạn (unit_split.py) nhận khoản theo số đó, mỗi hàng của bảng một khối, ô
# ngăn bằng " | ". Không gọi mạng hay CSDL, nên kiểm thử được bằng tệp dựng trong bộ nhớ.

import io
import re
import zipfile
from dataclasses import dataclass
from xml.etree import ElementTree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_TYPES = "{http://schemas.openxmlformats.org/package/2006/content-types}"
MAIN_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"
MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
# Tổng cỡ sau giải nén và số phần trong gói: chặn tệp nén nhỏ bung thành hàng GB (zip bomb). Văn bản hành
# chính hàng trăm trang kèm ảnh vẫn dưới các mức này.
MAX_UNPACKED_BYTES = 200 * 1024 * 1024
MAX_XML_BYTES = 30 * 1024 * 1024
MAX_PARTS = 2000
# Phần chạy được hay nhúng chương trình khác: macro VBA, điều khiển ActiveX, đối tượng OLE nhúng.
_ACTIVE_PARTS = re.compile(r"(^|/)(vbaProject\.bin|vbaData\.xml|activeX/|embeddings/.*\.bin$)", re.IGNORECASE)
_OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_HEADING_NAME = re.compile(r"^(heading|tiêu đề)\s*(\d)$", re.IGNORECASE)


class Rejected(Exception):
    """Tệp không nhận được; lý do viết cho người tải lên."""


@dataclass(frozen=True)
class Block:
    text: str
    # Cấp tiêu đề (1 là cao nhất) theo kiểu đoạn của Word; None với đoạn thường và hàng của bảng.
    heading: int | None = None


def read(content: bytes) -> list[Block]:
    """Khối chữ theo thứ tự trong văn bản; tệp không nhận được thì Rejected."""
    if content.startswith(_OLE_MAGIC):
        raise Rejected(
            "Tệp là định dạng Word cũ (.doc) hoặc có đặt mật khẩu. Mở bằng Word, bỏ mật khẩu, lưu thành "
            ".docx rồi tải lại."
        )
    try:
        package = zipfile.ZipFile(io.BytesIO(content))
        parts = package.infolist()
    except (zipfile.BadZipFile, ValueError) as error:
        raise Rejected("Tệp không phải văn bản Word (.docx).") from error
    _check_parts(parts)
    names = {part.filename for part in parts}
    if "[Content_Types].xml" not in names or "word/document.xml" not in names:
        raise Rejected("Tệp không phải văn bản Word (.docx).")
    if _main_type(_xml(package, "[Content_Types].xml")) != MAIN_TYPE:
        raise Rejected(
            "Chỉ nhận văn bản Word thường (.docx); tệp có macro, mẫu hay định dạng khác bị từ chối."
        )
    styles = _styles(_xml(package, "word/styles.xml")) if "word/styles.xml" in names else {}
    numbering = Numbering(_xml(package, "word/numbering.xml") if "word/numbering.xml" in names else None)
    body = _xml(package, "word/document.xml").find(f"{W}body")
    return [] if body is None else list(_blocks(body, styles, numbering))


def _check_parts(parts: list[zipfile.ZipInfo]) -> None:
    if len(parts) > MAX_PARTS:
        raise Rejected("Tệp có quá nhiều phần bên trong; không nhận.")
    if sum(part.file_size for part in parts) > MAX_UNPACKED_BYTES:
        raise Rejected("Tệp giải nén ra quá lớn; không nhận.")
    for part in parts:
        if part.flag_bits & 0x1:
            raise Rejected("Tệp có phần bị mã hóa; bỏ mật khẩu rồi tải lại.")
        if _ACTIVE_PARTS.search(part.filename):
            raise Rejected(
                "Tệp có macro, điều khiển ActiveX hay đối tượng nhúng; lưu lại thành .docx thường rồi "
                "tải lại."
            )


def _xml(package: zipfile.ZipFile, name: str) -> ElementTree.Element:
    info = package.getinfo(name)
    if info.file_size > MAX_XML_BYTES:
        raise Rejected("Phần chữ của tệp quá lớn; không nhận.")
    data = package.read(info)
    # Office không bao giờ ghi DOCTYPE; có DOCTYPE là tệp tự dựng, có thể mang thực thể nở to (billion
    # laughs). Từ chối trước khi phân tích thay vì trông vào giới hạn của trình phân tích.
    if b"<!DOCTYPE" in data or b"<!ENTITY" in data:
        raise Rejected("Tệp có cấu trúc XML lạ; không nhận.")
    try:
        # Đã chặn DOCTYPE và ENTITY ở trên, ElementTree không tải tài nguyên ngoài.
        return ElementTree.fromstring(data)  # noqa: S314
    except ElementTree.ParseError as error:
        raise Rejected("Tệp Word bị hỏng; mở bằng Word, lưu lại rồi tải lại.") from error


def _main_type(types: ElementTree.Element) -> str | None:
    for override in types.iter(f"{_TYPES}Override"):
        if override.get("PartName") == "/word/document.xml":
            return override.get("ContentType")
    return None


def _styles(root: ElementTree.Element) -> dict[str, int]:
    """Mã kiểu đoạn → cấp tiêu đề.

    Word Việt hóa đặt mã kiểu khác ("u1"), nên đọc tên hay cấp dàn ý của kiểu."""
    found = {}
    for style in root.iter(f"{W}style"):
        style_id = style.get(f"{W}styleId")
        name = style.find(f"{W}name")
        matched = _HEADING_NAME.match(name.get(f"{W}val", "")) if name is not None else None
        outline = style.find(f"{W}pPr/{W}outlineLvl")
        if matched:
            found[style_id] = int(matched.group(2))
        elif outline is not None and outline.get(f"{W}val", "").isdigit():
            found[style_id] = int(outline.get(f"{W}val")) + 1
        elif name is not None and name.get(f"{W}val", "").lower() == "title":
            found[style_id] = 1
    return found


def _blocks(body: ElementTree.Element, styles: dict[str, int], numbering: "Numbering"):
    for child in body:
        if child.tag == f"{W}p":
            block = _paragraph(child, styles, numbering)
            if block:
                yield block
        elif child.tag == f"{W}tbl":
            yield from _table(child)
        elif child.tag == f"{W}sdt":
            # Khối nội dung có điều khiển (mục lục, trang bìa): chữ nằm trong sdtContent, đọc như thân văn
            # bản.
            content = child.find(f"{W}sdtContent")
            if content is not None:
                yield from _blocks(content, styles, numbering)


def _paragraph(
    paragraph: ElementTree.Element, styles: dict[str, int], numbering: "Numbering"
) -> Block | None:
    text = _text(paragraph).strip()
    if not text:
        return None
    properties = paragraph.find(f"{W}pPr")
    style = properties.find(f"{W}pStyle") if properties is not None else None
    heading = styles.get(style.get(f"{W}val")) if style is not None else None
    number = numbering.label(properties.find(f"{W}numPr")) if properties is not None else ""
    return Block(f"{number} {text}" if number else text, heading)


def _text(element: ElementTree.Element) -> str:
    # Chữ bị xóa khi bật theo dõi thay đổi nằm ở w:delText nên không được đọc; chữ thêm (w:ins) vẫn đọc.
    parts = []
    for node in element.iter():
        if node.tag == f"{W}t" and node.text:
            parts.append(node.text)
        elif node.tag == f"{W}tab":
            parts.append(" ")
        elif node.tag in (f"{W}br", f"{W}cr"):
            parts.append("\n")
    return "".join(parts)


def _table(table: ElementTree.Element):
    for row in table.findall(f"{W}tr"):
        cells = [" ".join(_text(cell).split()) for cell in row.findall(f"{W}tc")]
        line = " | ".join(cell for cell in cells if cell)
        if line:
            yield Block(line)


class Numbering:
    """Số thứ tự tự động của Word (numbering.xml): Word không ghi số vào chữ của đoạn, nên phải đếm lại.

    Hỗ trợ số, chữ cái, số La Mã và gạch đầu dòng; kiểu khác hiện như số. Số bắt đầu lại (lvlOverride)
    chưa đọc."""

    def __init__(self, root: ElementTree.Element | None):
        self._levels: dict[str, dict[int, tuple[str, str, int]]] = {}
        self._counters: dict[str, dict[int, int]] = {}
        if root is None:
            return
        abstract = {}
        for item in root.iter(f"{W}abstractNum"):
            levels = {}
            for level in item.findall(f"{W}lvl"):
                fmt = level.find(f"{W}numFmt")
                text = level.find(f"{W}lvlText")
                start = level.find(f"{W}start")
                levels[int(level.get(f"{W}ilvl", "0"))] = (
                    fmt.get(f"{W}val", "decimal") if fmt is not None else "decimal",
                    text.get(f"{W}val", "") if text is not None else "",
                    int(start.get(f"{W}val", "1")) if start is not None else 1,
                )
            abstract[item.get(f"{W}abstractNumId")] = levels
        for num in root.iter(f"{W}num"):
            ref = num.find(f"{W}abstractNumId")
            if ref is not None:
                self._levels[num.get(f"{W}numId")] = abstract.get(ref.get(f"{W}val"), {})

    def label(self, properties: ElementTree.Element | None) -> str:
        if properties is None:
            return ""
        num = properties.find(f"{W}numId")
        ilvl = properties.find(f"{W}ilvl")
        num_id = num.get(f"{W}val") if num is not None else None
        level = int(ilvl.get(f"{W}val", "0")) if ilvl is not None else 0
        levels = self._levels.get(num_id)
        if not levels or level not in levels:
            return ""
        counters = self._counters.setdefault(num_id, {})
        fmt, text, start = levels[level]
        counters[level] = counters.get(level, start - 1) + 1
        # Cấp trên tăng thì cấp dưới đếm lại từ đầu.
        for deeper in [key for key in counters if key > level]:
            del counters[deeper]
        if fmt == "none":
            return ""
        if fmt == "bullet":
            return "-"

        def value(match: re.Match) -> str:
            index = int(match.group(1)) - 1
            if index not in levels:
                return ""
            return _format(levels[index][0], counters.get(index, levels[index][2]))

        return re.sub(r"%(\d)", value, text).strip()


def _format(fmt: str, number: int) -> str:
    if fmt in ("lowerLetter", "upperLetter"):
        letters = ""
        while number > 0:
            number, rest = divmod(number - 1, 26)
            letters = chr(ord("a") + rest) + letters
        return letters if fmt == "lowerLetter" else letters.upper()
    if fmt in ("lowerRoman", "upperRoman"):
        roman = _roman(number)
        return roman.lower() if fmt == "lowerRoman" else roman
    return str(number)


def _roman(number: int) -> str:
    found = ""
    for value, letters in (
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
        (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    ):  # fmt: skip
        while number >= value:
            found += letters
            number -= value
    return found
