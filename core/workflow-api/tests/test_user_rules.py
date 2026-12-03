# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử quy tắc của trang "Người dùng" (ADR 0097): chỉ tenant_admin, chỉ tài khoản của chính đơn vị, không
# tự sửa mình, chỉ vai trò trong danh sách cho phép.

import pytest

from app.policy import Caller, Denied
from app.user_rules import (
    Target,
    allowed_roles,
    check_admin,
    check_new_user,
    check_roles,
    check_target,
    display_name,
    role_diff,
)

ADMIN = Caller(sub="s-admin", username="admin.a", tenant="xa-a", roles=frozenset({"user", "tenant_admin"}))


@pytest.mark.parametrize(
    "caller",
    [
        Caller(sub="u", username="user.a", tenant="xa-a", roles=frozenset({"user"})),
        Caller(sub="m", username="manager.a", tenant="xa-a", roles=frozenset({"user", "manager"})),
        Caller(sub="svc", username="svc", tenant="xa-a", roles=frozenset({"tenant_admin"}), service=True),
    ],
)
def test_only_unit_admins(caller):
    with pytest.raises(Denied) as error:
        check_admin(caller)
    assert error.value.status == 403


def test_admin_passes():
    check_admin(ADMIN)


@pytest.mark.parametrize(
    "target",
    [
        None,
        Target("s-b", frozenset({"xa-b"})),
        Target("s-x", frozenset()),
        # Thuộc thêm tenant khác: sửa vai trò là sửa cả quyền ở đó.
        Target("s-ab", frozenset({"xa-a", "xa-b"})),
    ],
)
def test_other_unit_and_missing_look_the_same(target):
    with pytest.raises(Denied) as error:
        check_target(ADMIN, target)
    assert error.value.status == 404
    assert error.value.reason == "Không tìm thấy tài khoản này trong đơn vị của bạn."


def test_cannot_touch_self():
    with pytest.raises(Denied) as error:
        check_target(ADMIN, Target("s-admin", frozenset({"xa-a"})))
    assert error.value.status == 403


def test_own_unit_member_passes():
    check_target(ADMIN, Target("s-user", frozenset({"xa-a"})))


def test_allow_list():
    assert check_roles(["user", "manager", "tenant_admin"], has_children=False) == {"manager", "tenant_admin"}
    for role in ("realm-admin", "admin", "default-roles-mortise", "offline_access", "otp_required"):
        with pytest.raises(Denied) as error:
            check_roles([role], has_children=True)
        assert error.value.status == 403


def test_rollup_reader_only_with_children():
    assert "rollup_reader" not in allowed_roles(False)
    with pytest.raises(Denied) as error:
        check_roles(["rollup_reader"], has_children=False)
    assert "đơn vị con" in error.value.reason
    assert check_roles(["rollup_reader"], has_children=True) == {"rollup_reader"}


def test_role_diff_leaves_other_roles_alone():
    add, remove = role_diff({"manager", "operator-role", "default-roles-mortise"}, {"tenant_admin"})
    assert add == {"tenant_admin"} and remove == {"manager"}


def test_new_user_normalised():
    assert check_new_user(" Nguyen.An ", "  Nguyễn   Văn An ", " ") == ("nguyen.an", "Nguyễn Văn An", None)


@pytest.mark.parametrize(
    ("username", "name", "email"),
    [
        ("ab", "A", None),
        ("có dấu", "A", None),
        ("ok.name", "", None),
        ("ok.name", "A", "không-phải-email"),
        # Tên miền của tài khoản demo do seed tạo (ADR 0113): tài khoản tạo trên trang không vào danh sách.
        ("ok.name", "A", "ok.name@Demo.INVALID"),
    ],
)
def test_new_user_refused(username, name, email):
    with pytest.raises(Denied) as error:
        check_new_user(username, name, email)
    assert error.value.status == 400


def test_display_name_falls_back_to_username():
    assert display_name("Nguyễn Văn An", "", "nguyen.an") == "Nguyễn Văn An"
    assert display_name(None, None, "user.a") == "user.a"
