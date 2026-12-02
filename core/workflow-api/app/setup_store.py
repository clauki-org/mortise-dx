# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Phần CSDL của trang thiết lập lần đầu (ADR 0109). Vai trò workflow_api không có quyền trên core.setup_state
# hay platform.app_states, chỉ gọi hàm của migration 20261210100000_core_setup.sql (lõi) và
# 20261210101000_setup_apps.sql (Tầng 2); các hàm đó tự kiểm mã và trạng thái trước khi ghi.
#
# Kiểm mã (check) chạy riêng và tự commit, để lần nhập sai được tính dù yêu cầu sau đó lỗi. Hoàn tất
# (complete) là một giao dịch: core.setup_begin giữ dòng trạng thái (NOWAIT: lần gửi thứ hai cùng lúc nhận 409
# ngay), rồi tạo tài khoản trên Keycloak, rồi ghi gói, tên org, danh bạ, nhật ký và khóa /setup, rồi COMMIT.
# Giữ dòng trong lúc gọi Keycloak không giữ khóa toàn cục của nhật ký thay đổi (ADR 0009): khóa đó chỉ lấy ở
# câu ghi đầu tiên, sau Keycloak. Lỗi sau khi đã tạo tài khoản thì xóa tài khoản đó, để không có quản trị nào
# mà /setup vẫn mở.

import json
import logging
from collections.abc import Callable

from pg8000.exceptions import DatabaseError, InterfaceError

from . import db
from .policy import Denied
from .setup_rules import ACTOR, ACTOR_NAME, BUSY, App, refuse
from .user_keycloak import Account
from .user_store import INSERT_CHANGE, UPSERT

log = logging.getLogger("workflow-api.setup")
WHAT = "trạng thái thiết lập"
# Mã lỗi của PostgreSQL khi FOR UPDATE NOWAIT gặp dòng đang bị giữ.
LOCK_NOT_AVAILABLE = "55P03"


def status() -> str:
    """none, open hay done."""
    return db._read(lambda c: c.run("SELECT core.setup_status()")[0][0], WHAT)


def check(code_hash: str) -> tuple[str, int]:
    """(kết quả, số lần sai còn lại) của một mã; lần sai được CSDL tính ngay."""
    rows = _run(lambda c: c.run("SELECT * FROM core.setup_check(:hash)", hash=code_hash))
    return rows[0][0], rows[0][1]


def apps() -> list[App]:
    """Gói đã cài cùng trạng thái ở tenant gốc; rỗng khi bản cài không còn chờ thiết lập."""
    rows = db._read(lambda c: c.run("SELECT * FROM platform.setup_apps()"), WHAT)
    return [App(a, name, about, tuple(req or ()), on) for a, name, about, req, on in rows]


def complete(
    code_hash: str,
    org_name: str,
    plan: Callable[[list[App]], list[tuple[str, bool]]],
    create_admin: Callable[[str], Account],
    drop_admin: Callable[[str], None],
) -> Account:
    """Hoàn tất trong một giao dịch; trả tài khoản quản trị vừa tạo. `plan` nhận gói đã cài và trả thứ tự bật
    tắt (ném Denied khi lựa chọn sai, trước Keycloak); `create_admin` tạo tài khoản ở tenant gốc; `drop_admin`
    xóa nó khi ghi CSDL lỗi."""
    connection = db.connect("ghi", WHAT)
    try:
        connection.run("BEGIN")
        outcome, root = _begin(connection, code_hash)
        refuse(outcome)
        installed = [
            App(a, name, about, tuple(req or ()), on)
            for a, name, about, req, on in connection.run("SELECT * FROM platform.setup_apps()")
        ]
        steps = plan(installed)
        account = create_admin(root)
        try:
            _finish(connection, code_hash, org_name, steps, account)
        except BaseException:
            _drop(drop_admin, account)
            raise
        return account
    except (InterfaceError, DatabaseError) as error:
        log.error("CSDL từ chối lần hoàn tất thiết lập: %s", error)
        raise Denied(
            503, "Không ghi được lần thiết lập; chưa có gì thay đổi, thử lại sau hay báo người vận hành."
        ) from error
    finally:
        # Chưa COMMIT thì đóng kết nối là hủy giao dịch và nhả dòng trạng thái.
        db.close(connection)


def _begin(connection, code_hash: str) -> tuple[str, str | None]:
    try:
        rows = connection.run("SELECT * FROM core.setup_begin(:hash)", hash=code_hash)
    except DatabaseError as error:
        if _code(error) == LOCK_NOT_AVAILABLE:
            raise Denied(409, BUSY) from error
        raise
    return rows[0][0], rows[0][1]


def _finish(
    connection, code_hash: str, org_name: str, steps: list[tuple[str, bool]], account: Account
) -> None:
    connection.run("SELECT set_config('mortise.actor', :actor, true)", actor=ACTOR)
    for app, on in steps:
        connection.run("SELECT platform.setup_app_state(:app, :on)", app=app, on=on)
    connection.run(
        "SELECT core.setup_finish(:hash, :name, :username)",
        hash=code_hash,
        name=org_name,
        username=account.username,
    )
    state = {"roles": list(account.roles), "otp_required": account.otp_required, "enabled": account.enabled}
    connection.run(
        UPSERT,
        sub=account.sub,
        tenant=account.tenant,
        username=account.username,
        display_name=account.display_name,
        roles=list(account.roles),
        otp_required=account.otp_required,
        enabled=account.enabled,
    )
    connection.run(
        INSERT_CHANGE,
        tenant=account.tenant,
        actor=ACTOR,
        actor_name=ACTOR_NAME,
        target=account.sub,
        target_name=account.username,
        action="create",
        before=None,
        after=json.dumps(state),
    )
    connection.run("COMMIT")


def _drop(drop_admin: Callable[[str], None], account: Account) -> None:
    try:
        drop_admin(account.sub)
    except Denied as error:
        # Tài khoản còn trên Keycloak mà /setup vẫn mở: người vận hành xóa tay trước khi thiết lập lại.
        log.error("Không xóa được tài khoản %s sau khi thiết lập lỗi: %s", account.username, error.reason)


def _run(query):
    connection = db.connect("đọc", WHAT)
    try:
        return query(connection)
    except DatabaseError as error:
        if _code(error) == LOCK_NOT_AVAILABLE:
            raise Denied(409, BUSY) from error
        log.error("CSDL từ chối khi kiểm mã thiết lập: %s", error)
        raise Denied(503, "Không kiểm được mã thiết lập; báo người vận hành chạy `make up`.") from error
    except InterfaceError as error:
        log.error("Mất kết nối CSDL khi kiểm mã thiết lập: %s", error)
        raise Denied(503, "Không kiểm được mã thiết lập; báo người vận hành kiểm tra `make ps`.") from error
    finally:
        db.close(connection)


def _code(error: DatabaseError) -> str | None:
    detail = error.args[0] if error.args else None
    return detail.get("C") if isinstance(detail, dict) else None
