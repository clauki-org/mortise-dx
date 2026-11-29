# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Đọc YAML của bản nháp cấu hình gói (ADR 0071) như check-jsonschema của bộ kiểm gói đọc: khóa trùng là lỗi.
# draft_check.py đọc app.yaml và mọi tệp cấu hình bằng `load`, rồi đổi YAMLError thành lỗi của tệp đó.

import yaml


class _UniqueKeys(yaml.SafeLoader):
    """SafeLoader từ chối khóa trùng như check-jsonschema. SafeLoader thường giữ giá trị sau, bỏ giá trị
    trước, nên tệp có một khóa khai hai lần sẽ qua bước kiểm này mà bị check-fast từ chối."""


def _mapping(loader: _UniqueKeys, node: yaml.MappingNode, deep: bool = False) -> dict:
    seen = set()
    for key_node, _ in node.value:
        # Khóa gộp `<<: *neo` không phải khóa thật; SafeLoader không dựng được nó riêng lẻ và tự gộp ở
        # construct_mapping bên dưới. Không bỏ qua thì YAML hợp lệ mà check-fast nhận bị báo không đọc được.
        if key_node.tag == "tag:yaml.org,2002:merge":
            continue
        key = loader.construct_object(key_node, deep=deep)
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None, None, f"khóa {key!r} bị khai hai lần", key_node.start_mark
            )
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_UniqueKeys.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def load(content: str) -> object:
    """Đọc một tài liệu YAML; ném yaml.YAMLError khi sai cú pháp hay có khóa trùng."""
    return yaml.load(content, Loader=_UniqueKeys)  # noqa: S506 - _UniqueKeys là SafeLoader.
