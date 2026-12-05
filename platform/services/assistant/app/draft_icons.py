# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Biểu tượng của gói trong bản nháp (ADR 0115): ô chọn ứng dụng hiện biểu tượng của gói cạnh tên, nên bản nháp
# không lấy biểu tượng mà gói khác của đơn vị đã dùng. Biểu tượng đã dùng đọc qua view platform.app_icons bằng
# token người soạn; prompt nêu các biểu tượng còn trống (draft_prompt.py), và sau mỗi lượt mô hình viết, dòng
# `icon` bị đổi sang biểu tượng còn trống đầu tiên nếu mô hình vẫn chọn biểu tượng đã dùng. make model-gen và
# make app-install kiểm lại khi cài.

import json
import logging
import re

import httpx

from .config import settings
from .draft_contracts import Contracts
from .retrieval import Caller

log = logging.getLogger("assistant.draft")
_client = httpx.Client(timeout=10)

QUERY = "query { platform_app_icons { icon } }"
_ICON = re.compile(r"^icon:[ \t]*(\S*)[ \t]*$", re.M)
_NAME = re.compile(r"^name:.*$", re.M)


def known(contracts: Contracts) -> list[str]:
    """Biểu tượng của gói theo thứ tự trong contracts/model.schema.json."""
    return json.loads(contracts.schema)["properties"]["icon"]["enum"]


def used(caller: Caller) -> set[str]:
    """Biểu tượng của các gói đang bật ở đơn vị. Không đọc được thì coi như chưa gói nào dùng: bản nháp vẫn
    soạn được, và make model-gen, make app-install còn kiểm."""
    try:
        response = _client.post(
            settings.graphql_url,
            json={"query": QUERY},
            headers={"Authorization": f"Bearer {caller.token}", "X-Hasura-Role": "user"},
        )
        rows = response.json()["data"]["platform_app_icons"]
        return {row["icon"] for row in rows if isinstance(row.get("icon"), str)}
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        log.warning("Không đọc được biểu tượng của các gói đã cài: %s", error)
        return set()


def free(contracts: Contracts, taken: set[str]) -> list[str]:
    return [icon for icon in known(contracts) if icon not in taken]


def choose(content: str, available: list[str]) -> str:
    """model.yaml với `icon` là một biểu tượng còn trống: giữ biểu tượng mô hình chọn nếu còn trống, không
    thì lấy biểu tượng trống đầu tiên; hết biểu tượng trống thì bỏ dòng icon. Chỉ sửa dòng icon ở cấp đầu
    của tệp."""
    found = _ICON.search(content)
    if found and found.group(1) in available:
        return content
    if not available:
        return content[: found.start()] + content[found.end() + 1 :] if found else content
    line = f"icon: {available[0]}"
    if found:
        return content[: found.start()] + line + content[found.end() :]
    name = _NAME.search(content)
    if name is None:
        return content
    return content[: name.end()] + "\n" + line + content[name.end() :]
