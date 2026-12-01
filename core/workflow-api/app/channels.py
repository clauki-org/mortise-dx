# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# API của trang "Cài đặt thông báo" (ADR 0085): mỗi người bật, tắt email cho mình và thông báo đẩy cho trình
# duyệt đang dùng. Mọi câu lọc theo tenant và sub của token (channel_store.py). Địa chỉ email chỉ lấy từ claim
# của token đã xác minh, không nhận từ thân request: gửi tới địa chỉ người dùng tự gõ là gửi việc của tenant
# cho người lạ. main.py gắn router này.

from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from . import channel_store, mailer, webpush
from .auth import caller_from_token
from .policy import Caller, Denied, check_person
from .schemas import error_responses

router = APIRouter()
CallerDep = Annotated[Caller, Depends(caller_from_token)]
PATH = "/v1/workflow/notification-settings"
PUSH_PATH = "/v1/workflow/push-subscriptions"


class EmailChannel(BaseModel):
    available: bool = Field(description="Bản cài đã cấu hình SMTP")
    address: str | None = Field(description="Địa chỉ đã xác minh trong tài khoản; null nếu không có")
    enabled: bool = Field(description="Có gửi email; mặc định bật khi có địa chỉ")


class PushChannel(BaseModel):
    key: str | None = Field(
        description="Khóa công khai VAPID cho pushManager.subscribe; null khi bản cài tắt đẩy"
    )
    subscribed: bool = Field(
        description="Trình duyệt có `endpoint` đã gửi đang nhận thông báo đẩy của người gọi"
    )


class ChannelSettings(BaseModel):
    email: EmailChannel
    push: PushChannel


class EmailChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: bool


class PushKeys(BaseModel):
    p256dh: str = Field(min_length=80, max_length=100)
    auth: str = Field(min_length=16, max_length=32)


class PushSubscription(BaseModel):
    """Đúng dạng PushSubscription.toJSON() của trình duyệt (bỏ expirationTime)."""

    endpoint: str = Field(min_length=1, max_length=1000)
    keys: PushKeys


class PushEndpoint(BaseModel):
    endpoint: str = Field(min_length=1, max_length=1000)


@router.get(PATH, response_model=ChannelSettings, responses=error_responses(403, 503))
def get_settings(
    caller: CallerDep,
    endpoint: Annotated[
        str | None, Query(max_length=1000, description="Địa chỉ đẩy của trình duyệt này")
    ] = None,
) -> dict:
    """Lựa chọn kênh của người gọi. Giao diện gọi ngay sau khi đăng nhập, để địa chỉ trong token được ghi và
    email mặc định bật cho người có địa chỉ."""
    check_person(caller)
    address, enabled = channel_store.settings_of(caller.tenant, caller.sub, caller.email)
    subscribed = bool(endpoint) and channel_store.subscribed(caller.tenant, caller.sub, endpoint)
    return {
        "email": {"available": mailer.configured(), "address": address, "enabled": enabled},
        "push": {"key": webpush.public_key(), "subscribed": subscribed},
    }


@router.put(PATH, status_code=204, response_class=Response, responses=error_responses(403, 409, 503))
def choose(caller: CallerDep, body: Annotated[EmailChoice, Body()]) -> Response:
    check_person(caller)
    if body.email and caller.email is None:
        raise Denied(
            409, "Tài khoản chưa có email đã xác minh; nhờ quản trị đơn vị thêm email trong Keycloak."
        )
    channel_store.choose_email(caller.tenant, caller.sub, caller.email, body.email)
    return Response(status_code=204)


@router.put(PUSH_PATH, status_code=204, response_class=Response, responses=error_responses(403, 409, 503))
def subscribe(caller: CallerDep, body: Annotated[PushSubscription, Body()]) -> Response:
    check_person(caller)
    if not webpush.configured():
        raise Denied(409, "Bản cài chưa bật thông báo đẩy; người vận hành chạy `make env` rồi `make up`.")
    webpush.check_endpoint(body.endpoint)
    webpush.check_keys(body.keys.p256dh, body.keys.auth)
    channel_store.subscribe(caller.tenant, caller.sub, body.endpoint, body.keys.p256dh, body.keys.auth)
    return Response(status_code=204)


@router.delete(PUSH_PATH, status_code=204, response_class=Response, responses=error_responses(403, 503))
def unsubscribe(caller: CallerDep, body: Annotated[PushEndpoint, Body()]) -> Response:
    check_person(caller)
    channel_store.unsubscribe(caller.tenant, caller.sub, body.endpoint)
    return Response(status_code=204)
