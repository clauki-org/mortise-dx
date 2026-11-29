// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// API của trang "Đăng nhập" (ADR 0079): /v1/workflow/login-policies theo contracts/workflow-api.openapi.json. Kiểu ở
// đây chép đúng schema của hợp đồng; đổi hợp đồng thì sửa kiểu ở đây. Máy chủ (workflow-api) giữ khóa quản trị
// Keycloak và kiểm quyền; trình duyệt chỉ gửi lựa chọn của quản trị org.

import { callApi } from "./api";

export type Policy = {
  /** all: mọi tài khoản của đơn vị nhập OTP; approvers: chỉ người duyệt và người được gán OTP riêng */
  otp: "all" | "approvers";
  passkey: boolean;
};

export type LoginUnit = {
  tenant: string;
  name: string;
  parent: string | null;
  /** Đơn vị của chính người đăng nhập */
  own: boolean;
  policy: Policy;
  /** Số người duyệt đang bật; null khi máy chủ chưa đọc được từ Keycloak */
  approvers: number | null;
  children: number;
};

export type Me = { otp_configured: boolean; password_configured: boolean; via_passkey: boolean };

export type PolicyChangeRow = { tenant: string; actor: string; before: Policy; after: Policy; at: string };

export type LoginPolicies = { units: LoginUnit[]; me: Me; changes: PolicyChangeRow[] };

export type PolicyApplied = { tenant: string; before: Policy; after: Policy; changed: boolean };

export const fetchLoginPolicies = (token: string | undefined) =>
  callApi<LoginPolicies>("/v1/workflow/login-policies", token);

/** Đặt cách đăng nhập của một đơn vị; `confirmSelf` là người đổi đã đọc cảnh báo về cách chính họ đăng nhập lần sau. */
export const applyLoginPolicy = (token: string | undefined, tenant: string, policy: Policy, confirmSelf: boolean) =>
  callApi<PolicyApplied>(`/v1/workflow/login-policies/${encodeURIComponent(tenant)}`, token, {
    method: "POST",
    body: JSON.stringify({ ...policy, confirm_self: confirmSelf }),
  });

/** Gói đang bật của org khai giữ dữ liệu cần bảo vệ (`protected_data` trong app.yaml); chỉ quản trị org đọc được. */
export const PROTECTED_APPS_QUERY =
  "query { platform_apps_by_tenant(where: { enabled: { _eq: true }, protected_data: { _eq: true } }) { app name } }";
export type ProtectedAppsData = { platform_apps_by_tenant: { app: string; name: string }[] };

export const OTP_LABEL: Record<Policy["otp"], string> = { all: "OTP: mọi người", approvers: "OTP: chỉ người duyệt" };
export const PASSKEY_LABEL = (on: boolean) => (on ? "Passkey: cho phép" : "Passkey: không");
