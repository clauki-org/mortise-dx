# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Kiểm access token lần nữa sau APISIX (phòng thủ nhiều lớp) và rút ra người gọi: sub, tenant từ claim
# `tenant`, vai trò từ realm_access.roles. Cùng cách kiểm với workflow-api và context-api; mỗi dịch vụ đóng
# gói riêng nên không dùng chung mã.

import jwt
from fastapi import Header

from .api_config import settings
from .api_policy import TENANT, Caller, Denied

_jwks = jwt.PyJWKClient(settings.jwks_url, cache_keys=True, lifespan=300)


def caller_from_token(authorization: str | None = Header(default=None)) -> Caller:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise Denied(401, "Thiếu access token.")
    token = authorization.split(" ", 1)[1]
    try:
        key = _jwks.get_signing_key_from_jwt(token)
        # Client công khai của Keycloak đặt aud là "account", nên không kiểm aud; issuer thì bắt buộc.
        claims = jwt.decode(
            token, key.key, algorithms=["RS256"], issuer=settings.issuer, options={"verify_aud": False}
        )
    except jwt.PyJWTError as error:
        raise Denied(401, f"Access token không hợp lệ: {error}.") from error
    return caller_from_claims(claims)


def caller_from_claims(claims: dict) -> Caller:
    tenants = claims.get("tenant") or []
    if len(tenants) != 1:
        raise Denied(403, "Tài khoản phải thuộc đúng một tenant.")
    # Tenant đi vào câu DuckDB và đường dẫn tệp: chỉ nhận dạng slug như trong
    # contracts/token-claims.schema.json.
    if not TENANT.fullmatch(tenants[0]):
        raise Denied(403, "Mã tenant trong token không đúng dạng (chữ thường, số, gạch nối).")
    return Caller(
        sub=claims["sub"],
        tenant=tenants[0],
        roles=frozenset(claims.get("realm_access", {}).get("roles", [])),
    )
