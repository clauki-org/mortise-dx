# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# `make users-sync` (ADR 0097): đọc lại mọi tài khoản thuộc group của tenant trên Keycloak và đặt danh bạ
# core.users đúng bằng đó. Chạy trong container workflow-api (`python -m app.users_sync`) để dùng đúng client
# mortise-user-admin và vai trò CSDL workflow_api; `make seed` gọi sau khi tạo tài khoản demo. Tài khoản sửa
# thẳng trên trang quản trị Keycloak chỉ vào danh bạ khi lệnh này chạy.

import sys

from . import user_keycloak, user_store
from .policy import Denied


def accounts() -> list[user_keycloak.Account]:
    found: dict[str, user_keycloak.Account] = {}
    for group, tenant in user_keycloak.tenant_groups():
        for sub in user_keycloak.member_ids(group):
            if sub in found:
                continue
            # Tài khoản thuộc nhiều tenant thì không biết ghi vào đơn vị nào; bỏ qua và báo, như trang từ chối
            # sửa nó.
            groups = user_keycloak.groups_of(sub)
            if len(groups) != 1:
                print(
                    f"users-sync: bỏ qua {sub}, thuộc {len(groups)} group: {', '.join(sorted(groups))}",
                    file=sys.stderr,
                )
                continue
            found[sub] = user_keycloak.account(sub, tenant)
    return list(found.values())


def main() -> int:
    try:
        found = accounts()
        # Không đọc được tài khoản nào thường là tài khoản dịch vụ thiếu quyền; ghi vào thì xóa sạch danh bạ.
        if not found:
            print("users-sync: Keycloak không trả tài khoản nào; không đổi danh bạ.", file=sys.stderr)
            return 1
        user_store.sync(found)
    except Denied as error:
        print(f"users-sync: {error.reason}", file=sys.stderr)
        return 1
    tenants = sorted({a.tenant for a in found})
    print(f"users-sync: {len(found)} tài khoản của {len(tenants)} đơn vị vào core.users")
    return 0


if __name__ == "__main__":
    sys.exit(main())
