# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Luật giữa các mục menu và khối của bản nháp cấu hình gói (ADR 0071): gọi luật trang (draft_pages.py) và luật
# nối (draft_links.py) rồi trả lỗi theo đường dẫn tệp cấu hình. draft_check.py dựng bảng id tới thành phần
# bằng `components_by_id`, chỉ đưa vào `configs` cấu hình đã qua schema, và đổi kết quả thành lỗi của bản
# nháp.

from . import draft_links, draft_pages
from .draft_contracts import Contracts

Entries = list[tuple[str, dict]]


def entry_id(item: dict) -> str | None:
    return item["id"] if isinstance(item.get("id"), str) else None


def components_by_id(entries: Entries) -> dict[str, str]:
    # id tới thành phần của mọi mục. id hay thành phần không phải chuỗi thì app.schema.json đã báo; dùng giá
    # trị đó làm khóa tra cứu thì cả yêu cầu lỗi 500 (list không băm được) và mất lượt sửa.
    return {
        item["id"]: item["component"]
        for _, item in entries
        if entry_id(item) and isinstance(item.get("component"), str)
    }


# Luật nối giữa các mục chỉ chạy trên cấu hình đã qua schema, như check-fast chạy các script sau schema: cấu
# hình sai dạng đã có lỗi để lượt sửa đọc, và đọc nó theo dạng đúng thì dịch vụ lỗi 500.
def cross_problems(
    entries: Entries, items: dict[str, str], configs: dict, contracts: Contracts
) -> list[tuple[str, str]]:
    """Lỗi (đường dẫn tệp cấu hình, lời báo): lỗi của luật trang trước, của luật nối sau."""
    found = []
    for _, item in entries:
        page = configs.get(entry_id(item))
        if items.get(entry_id(item)) == "page" and page is not None:
            problems = draft_pages.page_problems(page, items, configs, contracts)
            found += [(item["config"], problem) for problem in problems]
    paths = {item["id"]: item["config"] for _, item in entries if entry_id(item) in configs}
    for name, problem in draft_links.link_problems(items, configs, contracts):
        found.append((paths[name], problem))
    return found
