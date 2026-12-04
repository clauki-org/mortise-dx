# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm thử quy tắc của trang "Đăng nhập" (ADR 0079), hàm thuần: chính sách đọc từ vai trò của group, vai trò
# phải gán hay gỡ, ai là quản trị org, đơn vị nào thuộc org, khi nào chặn hay hỏi lại để người đổi không tự
# khóa mình.

import pytest

from app.login_policy import (
    NOT_IN_ORG,
    NOT_ORG_ADMIN,
    OTP_ROLE,
    PASSKEY_ROLE,
    LoginPolicy,
    SelfState,
    Unit,
    applied,
    check_admin_role,
    check_root,
    check_self_risk,
    policy_of,
    role_changes,
    self_risk,
    unit_in_org,
)
from app.policy import Caller, Denied

ADMIN_TINH = Caller(
    sub="s-tinh", username="admin.tinh", tenant="tinh-mau", roles=frozenset({"user", "tenant_admin"})
)
ORG = [
    Unit("tinh-mau", "Tỉnh Thanh Lam", None),
    Unit("xa-a", "Xã Thanh Đông", "tinh-mau"),
    Unit("xa-b", "Xã Thanh Tây", "tinh-mau"),
]
DEFAULT = LoginPolicy(otp="approvers", passkey=False)
OTP_ALL = LoginPolicy(otp="all", passkey=False)
SAFE = SelfState(has_otp=True, has_password=True, via_passkey=False)


def test_policy_reads_only_the_two_roles():
    assert policy_of([]) == DEFAULT
    assert policy_of([OTP_ROLE, "uma_protection"]) == OTP_ALL
    assert policy_of([OTP_ROLE, PASSKEY_ROLE]) == LoginPolicy(otp="all", passkey=True)


def test_role_changes_touch_only_what_differs():
    assert role_changes(DEFAULT, DEFAULT) == []
    assert role_changes(DEFAULT, OTP_ALL) == [(OTP_ROLE, True)]
    assert role_changes(LoginPolicy("all", True), DEFAULT) == [(OTP_ROLE, False), (PASSKEY_ROLE, False)]


def test_applied_records_what_really_happened():
    # Chỉ vai trò OTP đổi được, vai trò Passkey lỗi: nhật ký ghi OTP mới, Passkey cũ.
    assert applied(DEFAULT, [(OTP_ROLE, True)]) == OTP_ALL
    assert applied(OTP_ALL, []) == OTP_ALL


@pytest.mark.parametrize(
    "caller",
    [
        Caller(sub="u", username="user.a", tenant="xa-a", roles=frozenset({"user"})),
        Caller(sub="m", username="manager.tinh", tenant="tinh-mau", roles=frozenset({"user", "manager"})),
        Caller(sub="svc", username="svc", tenant="tinh-mau", roles=frozenset({"tenant_admin"}), service=True),
    ],
)
def test_only_tenant_admins_pass_the_role_check(caller):
    with pytest.raises(Denied) as refused:
        check_admin_role(caller)
    assert (refused.value.status, refused.value.reason) == (403, NOT_ORG_ADMIN)


def test_root_tenant_admin_is_org_admin():
    check_admin_role(ADMIN_TINH)
    check_root(ADMIN_TINH, ORG)


@pytest.mark.parametrize("org", [[], [Unit("xa-a", "Xã Thanh Đông", "tinh-mau")]])
def test_admin_of_a_child_unit_is_not_org_admin(org):
    admin_a = Caller(sub="a", username="admin.a", tenant="xa-a", roles=frozenset({"tenant_admin"}))
    with pytest.raises(Denied) as refused:
        check_root(admin_a, org)
    assert refused.value.status == 403


def test_units_outside_the_org_get_the_same_refusal():
    assert unit_in_org(ORG, "xa-b").name == "Xã Thanh Tây"
    for tenant in ("don-vi-khac", "khong-co"):
        with pytest.raises(Denied) as refused:
            unit_in_org(ORG, tenant)
        assert (refused.value.status, refused.value.reason) == (403, NOT_IN_ORG)


def test_other_units_never_risk_the_caller():
    me = SelfState(has_otp=False, has_password=False, via_passkey=True)
    assert self_risk(ADMIN_TINH, "xa-a", LoginPolicy("approvers", True), OTP_ALL, me) is None


def test_forcing_otp_on_own_unit_without_otp_asks_to_confirm():
    me = SelfState(has_otp=False, has_password=True, via_passkey=False)
    risk = self_risk(ADMIN_TINH, "tinh-mau", DEFAULT, OTP_ALL, me)
    assert risk is not None and risk.kind == "confirm"
    with pytest.raises(Denied) as refused:
        check_self_risk(risk, confirmed=False)
    assert refused.value.status == 409
    check_self_risk(risk, confirmed=True)
    assert self_risk(ADMIN_TINH, "tinh-mau", DEFAULT, OTP_ALL, SAFE) is None


def test_passkey_off_without_password_is_blocked_even_when_confirmed():
    me = SelfState(has_otp=True, has_password=False, via_passkey=True)
    risk = self_risk(ADMIN_TINH, "tinh-mau", LoginPolicy("approvers", True), DEFAULT, me)
    assert risk is not None and risk.kind == "block"
    with pytest.raises(Denied) as refused:
        check_self_risk(risk, confirmed=True)
    assert refused.value.status == 409


def test_passkey_off_while_signed_in_by_passkey_asks_to_confirm():
    me = SelfState(has_otp=True, has_password=True, via_passkey=True)
    risk = self_risk(ADMIN_TINH, "tinh-mau", LoginPolicy("approvers", True), DEFAULT, me)
    assert risk is not None and risk.kind == "confirm"


def test_lowering_otp_or_allowing_passkey_is_no_self_risk():
    me = SelfState(has_otp=False, has_password=False, via_passkey=False)
    assert self_risk(ADMIN_TINH, "tinh-mau", OTP_ALL, LoginPolicy("approvers", True), me) is None
