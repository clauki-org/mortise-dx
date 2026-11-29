# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Nguồn chính thức của văn bản pháp luật cho trợ lý (ADR 0082): danh sách tên miền được tải, lệnh tải có giới
# hạn, và mã văn bản gợi ý từ số hiệu. Dùng chung cho scripts/knowledge-fetch.py (tải), knowledge-find.py và
# knowledge-check.py (lọc địa chỉ mà mô hình tìm được), để một địa chỉ bị từ chối ở bước tải thì cũng không
# được gợi ý.

import re
import unicodedata
import urllib.error
import urllib.request
from urllib.parse import urlsplit

# Máy chủ văn bản của Cổng Thông tin điện tử Chính phủ, Công báo và cơ sở dữ liệu quốc gia về văn bản pháp
# luật. Thêm ở đây và chỉ ở đây. So đúng tên máy, không nhận tên miền con: các trang tin khác dưới chinhphu.vn
# không phải nơi đăng bản gốc.
OFFICIAL_DOMAINS = (
    "datafiles.chinhphu.vn",
    "congbao.chinhphu.vn",
    "vanban.chinhphu.vn",
    "vbpl.vn",
    "www.vbpl.vn",
)

TIMEOUT_SECONDS = 60
# Văn bản quét dài nhất từng gặp vài chục MB; giới hạn để một địa chỉ lạ không làm đầy đĩa.
MAX_BYTES = 80 * 1024 * 1024
USER_AGENT = "mortise-knowledge-fetch/1"
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def refusal(url: str) -> str | None:
    """Lý do từ chối địa chỉ, None khi địa chỉ thuộc danh sách."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return f"{url}: không đọc được địa chỉ"
    if parts.scheme != "https":
        return f"{url}: chỉ nhận https, để bản tải về đúng là của cổng đó"
    # Có tên người dùng hay cổng lạ thì phần trước @ hay sau : dễ làm người đọc tưởng là tên miền khác.
    if parts.username or parts.password or port not in (None, 443):
        return f"{url}: địa chỉ có tên người dùng hay cổng riêng"
    host = (parts.hostname or "").rstrip(".")
    if host not in OFFICIAL_DOMAINS:
        listed = ", ".join(OFFICIAL_DOMAINS)
        return f"{url}: {host or 'không có tên máy'} không thuộc nguồn chính thức ({listed})"
    return None


class _CheckRedirect(urllib.request.HTTPRedirectHandler):
    # Cổng chính thức chuyển hướng sang máy khác thì máy đó cũng phải thuộc danh sách, nếu không thì bản tải
    # về không còn là của nguồn đã ghi.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        reason = refusal(newurl)
        if reason:
            raise urllib.error.URLError(f"chuyển hướng ra ngoài danh sách: {reason}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url: str) -> tuple[bytes, str, str | None, str]:
    """(nội dung, Content-Type, bộ mã chữ, địa chỉ cuối). Lỗi mạng thành SystemExit kèm cách xử lý."""
    opener = urllib.request.build_opener(_CheckRedirect)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            body = response.read(MAX_BYTES + 1)
            kind = response.headers.get_content_type()
            charset = response.headers.get_content_charset()
            final = response.geturl()
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise SystemExit(
            f"Không tải được {url}: {error}. Kiểm mạng, hay mở địa chỉ trên trình duyệt."
        ) from error
    if len(body) > MAX_BYTES:
        raise SystemExit(f"{url}: tệp lớn hơn {MAX_BYTES // 1024 // 1024} MB, không tải.")
    return body, kind, charset, final


def suggest_id(number: str) -> str | None:
    """Mã văn bản theo cách đặt của các tệp đã có: "155/2025/NĐ-CP" thành "nd-155-2025"."""
    match = re.search(r"(\d+)/(\d{4})/([A-Za-zĐđ]+)", number)
    if not match:
        return None
    kind = unicodedata.normalize("NFD", match.group(3).replace("Đ", "D").replace("đ", "d"))
    kind = "".join(c for c in kind if c.isascii()).lower()
    return f"{kind}-{match.group(1)}-{match.group(2)}"
