// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần không có React của trang "Người dùng" (ADR 0097): lời gọi /v1/workflow/users theo
// contracts/workflow-api.openapi.json (kiểu ở đây chép đúng schema của hợp đồng), nhãn vai trò, truy vấn nhật ký quản
// lý tài khoản qua Hasura bằng vai trò tenant_admin. workflow-api giữ khóa quản trị Keycloak và kiểm quyền; trình duyệt
// chỉ gửi lựa chọn của quản trị đơn vị. UsersPage.tsx và UsersParts.tsx vẽ.

import { callApi } from "./api";
import { rolesOf } from "./menu";

const ADMIN_ROLE = "tenant_admin";
export const USERS_PAGE_SIZE = 50;
export const USER_LOG_CONTEXT = { role: ADMIN_ROLE, requestPolicy: "cache-and-network" as const };

/** Mọi quản trị đơn vị quản lý tài khoản của đơn vị mình, kể cả đơn vị con; không cần là quản trị org. */
export const canManageUsers = (accessToken: string | undefined) => rolesOf(accessToken).includes(ADMIN_ROLE);

export type UserRow = {
  sub: string;
  username: string;
  display_name: string;
  /** Vai trò realm hiệu lực, như realm_access.roles của token */
  roles: string[];
  otp_required: boolean;
  enabled: boolean;
  updated_at?: string | null;
};

export type UserPage = { users: UserRow[]; total: number; me: string; assignable: string[] };
export type TemporaryPassword = { user: UserRow; password: string };
export type NewUser = {
  username: string;
  display_name: string;
  email: string | null;
  roles: string[];
  otp_required: boolean;
};
export type UserFilter = { q: string; role: string; enabled: "" | "true" | "false"; page: number };

export const ROLE_LABELS: Record<string, string> = {
  user: "Cán bộ",
  manager: "Người duyệt",
  tenant_admin: "Quản trị đơn vị",
  rollup_reader: "Đọc số tổng hợp",
};
export const roleLabel = (role: string) => ROLE_LABELS[role] ?? role;
/** Vai trò hiện trên bảng: bỏ vai trò kỹ thuật không có nhãn để danh sách gọn, giữ thứ tự của ROLE_LABELS. */
export const shownRoles = (roles: string[]) => Object.keys(ROLE_LABELS).filter((role) => roles.includes(role));

function query(filter: UserFilter): string {
  const params = new URLSearchParams({
    first: String((filter.page - 1) * USERS_PAGE_SIZE),
    max: String(USERS_PAGE_SIZE),
  });
  if (filter.q.trim()) params.set("q", filter.q.trim());
  if (filter.role) params.set("role", filter.role);
  if (filter.enabled) params.set("enabled", filter.enabled);
  return params.toString();
}

export const fetchUsers = (token: string | undefined, filter: UserFilter) =>
  callApi<UserPage>(`/v1/workflow/users?${query(filter)}`, token);

export const createUser = (token: string | undefined, user: NewUser) =>
  callApi<TemporaryPassword>("/v1/workflow/users", token, { method: "POST", body: JSON.stringify(user) });

const userPath = (sub: string, rest: string) => `/v1/workflow/users/${encodeURIComponent(sub)}/${rest}`;

export const setRoles = (token: string | undefined, sub: string, roles: string[], otpRequired: boolean) =>
  callApi<UserRow>(userPath(sub, "roles"), token, {
    method: "PUT",
    body: JSON.stringify({ roles, otp_required: otpRequired }),
  });

export const setEnabled = (token: string | undefined, sub: string, enabled: boolean) =>
  callApi<UserRow>(userPath(sub, "enabled"), token, { method: "PUT", body: JSON.stringify({ enabled }) });

export const resetPassword = (token: string | undefined, sub: string) =>
  callApi<TemporaryPassword>(userPath(sub, "password"), token, { method: "POST" });

export type UserChange = {
  id: number;
  actor_name: string;
  target_name: string;
  action: "create" | "roles" | "enable" | "disable" | "reset_password";
  changed_at: string;
};
export type UserChangesData = { core_user_admin_changes: UserChange[] };
export const USER_CHANGES_QUERY =
  "query { core_user_admin_changes(order_by: [{ changed_at: desc }, { id: desc }], limit: 20) " +
  "{ id actor_name target_name action changed_at } }";

export const ACTION_LABELS: Record<UserChange["action"], string> = {
  create: "Tạo tài khoản",
  roles: "Đổi vai trò",
  enable: "Mở khóa",
  disable: "Khóa",
  reset_password: "Đặt mật khẩu tạm",
};
