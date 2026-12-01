// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm trang "Người dùng" (users.ts, UsersParts.tsx, ADR 0097): chỉ quản trị đơn vị thấy trang, vai trò ghi bằng chữ,
// dòng của chính người xem không có nút sửa, lời gọi gửi đúng bộ lọc và không gửi tenant. Dựng ra HTML bằng
// react-dom/server.

import { MantineProvider } from "@mantine/core";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ChangeLog, UserTable } from "./UsersParts";
import { canManageUsers, createUser, fetchUsers, shownRoles, type UserRow } from "./users";

const html = (node: ReactNode) =>
  renderToStaticMarkup(<MantineProvider>{node}</MantineProvider>).replace(/<style[^>]*>[^<]*<\/style>/g, "");
const token = (roles: string[]) => `x.${btoa(JSON.stringify({ realm_access: { roles } }))}.y`;

const rows: UserRow[] = [
  {
    sub: "s-admin",
    username: "admin.a",
    display_name: "admin.a Demo",
    roles: ["user", "tenant_admin"],
    otp_required: false,
    enabled: true,
  },
  {
    sub: "s-a2",
    username: "user.a2",
    display_name: "Cán bộ A2",
    roles: ["user", "manager"],
    otp_required: true,
    enabled: false,
  },
];

afterEach(() => vi.unstubAllGlobals());

describe("trang Người dùng", () => {
  it("chỉ tenant_admin quản lý được tài khoản", () => {
    expect(canManageUsers(token(["user", "tenant_admin"]))).toBe(true);
    expect(canManageUsers(token(["user", "manager"]))).toBe(false);
  });

  it("vai trò ghi bằng chữ theo thứ tự cố định, bỏ vai trò kỹ thuật", () => {
    expect(shownRoles(["manager", "default-roles-mortise", "user"])).toEqual(["user", "manager"]);
  });

  it("bảng ghi trạng thái bằng chữ, dòng của mình không có nút", () => {
    const page = html(<UserTable rows={rows} me="s-admin" onAction={() => {}} />);
    expect(page).toContain("Tài khoản của bạn");
    expect(page).not.toContain("Vai trò của admin.a");
    expect(page).toContain("Vai trò của user.a2");
    expect(page).toContain("Mở khóa user.a2");
    expect(page).toContain("Đã khóa");
    expect(page).toContain("Người duyệt");
    expect(page).toContain("Bắt OTP riêng");
  });

  it("nhật ký ghi việc bằng chữ", () => {
    const page = html(
      <ChangeLog
        rows={[
          {
            id: 1,
            actor_name: "admin.a",
            target_name: "user.a2",
            action: "disable",
            changed_at: "2026-12-01T08:00:00Z",
          },
        ]}
      />,
    );
    expect(page).toContain("Khóa");
    expect(page).toContain("user.a2");
  });

  it("gửi bộ lọc và trang qua tham số, tạo tài khoản không có trường tenant", async () => {
    const fetchMock = vi.fn(
      async (_url: string, _init?: RequestInit) =>
        new Response(JSON.stringify({ users: [], total: 0, me: "s", assignable: [] })),
    );
    vi.stubGlobal("fetch", fetchMock);
    await fetchUsers("t", { q: " an ", role: "manager", enabled: "false", page: 3 });
    expect(String(fetchMock.mock.calls[0]?.[0])).toBe(
      "/v1/workflow/users?first=100&max=50&q=an&role=manager&enabled=false",
    );
    await createUser("t", { username: "user.a2", display_name: "A2", email: null, roles: [], otp_required: false });
    const init = fetchMock.mock.calls[1]?.[1];
    const body = JSON.parse(String(init?.body));
    expect(Object.keys(body).sort()).toEqual(["display_name", "email", "otp_required", "roles", "username"]);
  });
});
