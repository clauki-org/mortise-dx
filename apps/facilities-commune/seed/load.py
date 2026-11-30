# SPDX-FileCopyrightText: 2026 Mortise DX contributors
# SPDX-License-Identifier: Apache-2.0
#
# Nạp dữ liệu demo của gói (demo.yaml) qua cổng, như quản trị xã nhập tay: lấy token của tài khoản quản trị
# từng xã (vai trò tenant_admin, thấy và ghi toàn xã) rồi ghi bằng GraphQL, sau đó phân công cán bộ phụ trách
# (custodian) và người duyệt (approver) từng cơ sở. Gói không đụng thẳng vào CSDL (AGENTS.md), và nhật ký thay
# đổi ghi đúng người làm của từng xã.
# Dòng đã có (trùng mã, trùng phân công, hay trùng chức danh với biên chế) thì giữ nguyên, nên chạy lại không
# tạo bản trùng; riêng tọa độ của cơ sở đã có thì được ghi theo demo.yaml khi khác.
# Gọi bằng `make seed-demo` sau `make seed` và `make app-install APP=facilities-commune`.

import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from operator import itemgetter
from pathlib import Path

import yaml

BASE = os.environ.get("MORTISE_PUBLIC_URL") or "http://localhost:9080"
PASSWORD = os.environ.get("DEMO_USER_PASSWORD")
DATA = Path(__file__).with_name("demo.yaml")
# Mã OTP của tài khoản demo do scripts/otp.py tính từ .env, như smoke và e2e lấy (ADR 0011).
OTP = Path(__file__).resolve().parents[3] / "scripts" / "otp.py"
# Nhiệm vụ trong bảng phân công và khóa liệt kê tài khoản của nhiệm vụ đó trong demo.yaml.
DUTIES = {"custodian": "custodians", "approver": "approvers"}
TABLE = "app_facilities_commune"
# Cán bộ (vai trò user) chỉ thấy cơ sở mình được phân công, nên nạp và phân công chạy bằng vai trò quản trị
# xã.
ROLE = "tenant_admin"
# (vĩ độ, kinh độ) của một dòng cơ sở hay một mục location trong demo.yaml, không phụ thuộc thứ tự khóa.
point = itemgetter("latitude", "longitude")


def post(path: str, body: bytes, headers: dict[str, str]) -> dict:
    request = urllib.request.Request(f"{BASE}{path}", data=body, headers=headers)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise SystemExit(f"Cổng từ chối {path} ({error.code}): {error.read()[:300]!r}") from error
    except urllib.error.URLError as error:
        raise SystemExit(f"Không gọi được cổng tại {BASE} ({error.reason}); kiểm tra `make ps`.") from error


def otp(username: str) -> str:
    try:
        done = subprocess.run(  # noqa: S603
            [sys.executable, str(OTP), "next", username],
            capture_output=True,
            text=True,
            check=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError) as error:
        reason = f"Không lấy được mã OTP cho {username} ({error}); chạy `make seed` trước."
        raise SystemExit(reason) from error
    return done.stdout.strip()


def token(username: str) -> str:
    """Token qua client kiểm thử do `make seed` tạo. Tài khoản phải nhập OTP (người duyệt, tenant bắt OTP) bị
    Keycloak từ chối lần đầu; khi đó mới xin mã, vì mỗi mã chỉ dùng được một lần."""
    form = {"grant_type": "password", "client_id": "mortise-test", "username": username, "password": PASSWORD}
    path = "/auth/realms/mortise/protocol/openid-connect/token"
    request = urllib.request.Request(f"{BASE}{path}", data=urllib.parse.urlencode(form).encode())  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            return json.load(response)["access_token"]
    except urllib.error.HTTPError as error:
        if error.code not in (400, 401):
            raise SystemExit(f"Cổng từ chối {path} ({error.code}): {error.read()[:300]!r}") from error
    except urllib.error.URLError as error:
        raise SystemExit(f"Không gọi được cổng tại {BASE} ({error.reason}); kiểm tra `make ps`.") from error
    body = urllib.parse.urlencode(form | {"totp": otp(username)}).encode()
    return post(path, body, {})["access_token"]


def graphql(access: str, query: str, variables: dict) -> dict:
    body = json.dumps({"query": query, "variables": variables}).encode()
    headers = {"Authorization": f"Bearer {access}", "Content-Type": "application/json", "X-Hasura-Role": ROLE}
    reply = post("/v1/graphql", body, headers)
    if "errors" in reply:
        message = reply["errors"][0].get("message", "")
        # Chỉ khi chính bảng của gói không có trong lược đồ GraphQL; lỗi sai cột hay thiếu quyền báo
        # nguyên văn.
        if f"field '{TABLE}_" in message and "not found in type" in message and "_root" in message:
            raise SystemExit("Gói chưa được cài: chạy `make app-install APP=facilities-commune` trước.")
        raise SystemExit(f"GraphQL báo lỗi: {message}")
    return reply["data"]


def insert(access: str, table: str, row: dict) -> str:
    name = f"{TABLE}_{table}"
    mutation = f"mutation($row: {name}_insert_input!) {{ insert_{name}_one(object: $row) {{ id }} }}"
    return graphql(access, mutation, {"row": row})[f"insert_{name}_one"]["id"]


def codes(access: str, table: str, where: dict) -> dict[str, str]:
    """Mã → id của các dòng đã có trong bảng, theo điều kiện `where` (ví dụ tòa của một cơ sở)."""
    name = f"{TABLE}_{table}"
    query = f"query($w: {name}_bool_exp!) {{ {name}(where: $w) {{ id code }} }}"
    return {row["code"]: row["id"] for row in graphql(access, query, {"w": where})[name]}


def locations(access: str) -> dict[str, tuple]:
    """Mã → (vĩ độ, kinh độ) của các cơ sở đã có; cơ sở chưa có tọa độ cho (None, None)."""
    name = f"{TABLE}_facilities"
    rows = graphql(access, f"{{ {name} {{ code latitude longitude }} }}", {})[name]
    return {row["code"]: point(row) for row in rows}


def place(access: str, facility_id: str, location: dict) -> None:
    name = f"{TABLE}_facilities"
    mutation = (
        f"mutation($id: uuid!, $set: {name}_set_input!) {{"
        f" update_{name}_by_pk(pk_columns: {{id: $id}}, _set: $set) {{ id }} }}"
    )
    if graphql(access, mutation, {"id": facility_id, "set": location})[f"update_{name}_by_pk"] is None:
        raise SystemExit(f"Không ghi được tọa độ cho cơ sở {facility_id}: quản trị xã không thấy dòng này.")


def rooms_of(access: str, building_id: str) -> dict[str, dict]:
    """Mã → {id, device} của các phòng đã có trong một tòa."""
    name = f"{TABLE}_rooms"
    query = f"query($b: uuid!) {{ {name}(where: {{building_id: {{_eq: $b}}}}) {{ id code device }} }}"
    return {row["code"]: row for row in graphql(access, query, {"b": building_id})[name]}


def attach_device(access: str, room_id: str, device: str) -> None:
    name = f"{TABLE}_rooms"
    mutation = (
        f"mutation($id: uuid!, $device: String!) {{"
        f" update_{name}_by_pk(pk_columns: {{id: $id}}, _set: {{device: $device}}) {{ id }} }}"
    )
    if graphql(access, mutation, {"id": room_id, "device": device})[f"update_{name}_by_pk"] is None:
        raise SystemExit(f"Không ghi được mã cảm biến cho phòng {room_id}: quản trị xã không thấy dòng này.")


def claims(access: str) -> dict:
    payload = access.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))


def tenant_of(access: str) -> str:
    return claims(access)["tenant"][0]


def staff_sub(tenant: str, username: str) -> str:
    """sub của tài khoản được phân công, giá trị mà quyền Hasura so với X-Hasura-User-Id."""
    access = token(username)
    if tenant_of(access) != tenant:
        raise SystemExit(f"demo.yaml: cán bộ {username} thuộc {tenant_of(access)}, không phải {tenant}.")
    return claims(access)["sub"]


def assign(access: str, facility_id: str, user_id: str, duty: str) -> int:
    """Phân công một nhiệm vụ (custodian, approver) nếu chưa có; trả số dòng thêm."""
    where = {"facility_id": {"_eq": facility_id}, "user_id": {"_eq": user_id}, "duty": {"_eq": duty}}
    name = f"{TABLE}_facility_assignments"
    if graphql(access, f"query($w: {name}_bool_exp!) {{ {name}(where: $w) {{ id }} }}", {"w": where})[name]:
        return 0
    row = {"facility_id": facility_id, "user_id": user_id, "duty": duty}
    insert(access, "facility_assignments", row)
    return 1


def load_tenant(tenant: str, spec: dict) -> int:
    access = token(spec["admin"])
    # Tenant thật lấy từ token; tài khoản ghi nhầm xã trong demo.yaml thì dừng thay vì nạp vào xã khác.
    actual = tenant_of(access)
    if actual != tenant:
        raise SystemExit(f"demo.yaml: tài khoản {spec['admin']} thuộc {actual}, không phải {tenant}.")
    # Kiểm từng tầng (cơ sở, tòa, phòng) thay vì chỉ cơ sở: lần chạy trước dừng giữa chừng (mất mạng) thì lần
    # sau thêm nốt phần còn thiếu, không để lại cây dở dang.
    added = placed = 0
    facilities = codes(access, "facilities", {})
    stored = locations(access)
    for facility in spec["facilities"]:
        facility_id = facilities.get(facility["code"])
        if facility_id is None:
            fields = {k: facility[k] for k in ("code", "name", "address", "status")}
            fields |= facility.get("location", {})
            # Số liên hệ là dữ liệu cá nhân (ADR 0094); chỉ ghi khi thêm cơ sở mới, cơ sở đã có giữ nguyên.
            fields |= {k: facility[k] for k in ("contact_phone",) if k in facility}
            facility_id, added = insert(access, "facilities", fields), added + 1
        elif "location" in facility and stored[facility["code"]] != point(facility["location"]):
            # Cơ sở nạp trước khi gói có cột tọa độ: ghi thêm vị trí, không đụng cột khác. Hasura và YAML
            # cùng đọc 20.444500 thành một số thực, nên chạy lại không ghi lại vị trí không đổi.
            place(access, facility_id, facility["location"])
            placed += 1
        # Phân công cả cho cơ sở đã có từ lần nạp trước, khi gói chưa có bảng phân công.
        for duty, key in DUTIES.items():
            for username in facility.get(key, []):
                added += assign(access, facility_id, staff_sub(tenant, username), duty)
        buildings = codes(access, "buildings", {"facility_id": {"_eq": facility_id}})
        for building in facility["buildings"]:
            building_id = buildings.get(building["code"])
            if building_id is None:
                fields = {k: building[k] for k in ("code", "name", "floors")} | {"facility_id": facility_id}
                building_id, added = insert(access, "buildings", fields), added + 1
            rooms = rooms_of(access, building_id)
            for room in building["rooms"]:
                stored_room = rooms.get(room["code"])
                if stored_room is None:
                    insert(access, "rooms", room | {"building_id": building_id})
                    added += 1
                elif room.get("device") and stored_room["device"] != room["device"]:
                    # Phòng nạp trước khi gói có cột mã cảm biến (#90): ghi thêm mã, không đụng cột khác.
                    attach_device(access, stored_room["id"], room["device"])
                    placed += 1
    name = f"{TABLE}_staffing"
    existing = {row["position"] for row in graphql(access, f"{{ {name} {{ position }} }}", {})[name]}
    for row in spec.get("staffing", []):
        if row["position"] not in existing:
            insert(access, "staffing", row)
            added += 1
    print(
        f"{tenant}: thêm {added} dòng (cơ sở, tòa, phòng, phân công, biên chế), ghi tọa độ hay mã cảm biến"
        f" cho {placed} dòng đã có; phần đã có giữ nguyên"
    )
    return added


def main() -> int:
    if not PASSWORD:
        raise SystemExit("Thiếu DEMO_USER_PASSWORD; chạy qua `make seed-demo`, lệnh này đọc .env.")
    data = yaml.safe_load(DATA.read_text(encoding="utf-8"))
    for tenant, spec in data.items():
        load_tenant(tenant, spec)
    return 0


if __name__ == "__main__":
    sys.exit(main())
