// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Người dùng" trên trình duyệt (ADR 0097): quản trị xã Thanh Đông mở trang từ nhóm "Chung", tạo tài khoản (mật
// khẩu tạm hiện một lần), gán vai trò người duyệt, khóa tài khoản; API trả đúng trạng thái sau mỗi bước. Tài khoản thử có
// tên riêng của lần chạy và bị xóa trong `finally` bằng API quản trị Keycloak ở cổng chỉ mở trong máy chủ, như
// dropInstance với Flowable: trang không có nút xóa tài khoản. Khóa qua workflow-api trước khi xóa, để dòng danh bạ còn
// lại tới lần `make users-sync` sau là tài khoản đã khóa, không lọt vào danh sách "chưa đọc" của bài khác.

import { type APIRequestContext, expect, test } from "@playwright/test";
import { openMenuItem, signIn, token } from "./support.ts";

const ADMIN = "admin.a";

type Row = { sub: string; username: string; roles: string[]; enabled: boolean };

async function find(request: APIRequestContext, username: string): Promise<Row | undefined> {
  const response = await request.get(`/v1/workflow/users?q=${encodeURIComponent(username)}`, {
    headers: { Authorization: `Bearer ${await token(request, ADMIN)}` },
  });
  expect(response.ok(), "quản trị xã đọc được danh sách tài khoản").toBeTruthy();
  const { users }: { users: Row[] } = await response.json();
  return users.find((row) => row.username === username);
}

/** Xóa tài khoản thử thẳng ở Keycloak trong máy chủ; workflow-api không có lệnh xóa. */
async function dropUser(request: APIRequestContext, sub: string) {
  const secret = process.env.KEYCLOAK_ADMIN_PASSWORD;
  if (!secret) throw new Error("Thiếu KEYCLOAK_ADMIN_PASSWORD: chạy qua `make e2e`, lệnh này nạp .env");
  const admin = `http://127.0.0.1:${process.env.KEYCLOAK_ADMIN_PORT || "8081"}/auth`;
  const login = await request.post(`${admin}/realms/master/protocol/openid-connect/token`, {
    form: { grant_type: "password", client_id: "admin-cli", username: "admin", password: secret },
  });
  expect(login.ok(), "đăng nhập quản trị Keycloak").toBeTruthy();
  const { access_token: access }: { access_token: string } = await login.json();
  const response = await request.delete(`${admin}/admin/realms/mortise/users/${encodeURIComponent(sub)}`, {
    headers: { Authorization: `Bearer ${access}` },
  });
  expect(response.status(), `xóa tài khoản thử ${sub}`).toBe(204);
}

test("quản trị xã tạo tài khoản, gán người duyệt và khóa trên trang Người dùng", async ({ page, request }) => {
  const username = `e2e.${Date.now().toString(36)}`;
  try {
    await page.goto("/");
    await signIn(page, ADMIN);
    await openMenuItem(page, "Người dùng");
    await expect(page).toHaveURL(/\/users$/);
    await expect(page.getByRole("heading", { level: 1, name: "Người dùng" })).toBeVisible();

    await page.getByRole("button", { name: "Tạo tài khoản" }).click();
    const create = page.getByRole("dialog", { name: "Tạo tài khoản" });
    await create.getByLabel("Tên đăng nhập").fill(username);
    await create.getByLabel("Tên hiển thị").fill("Cán bộ thử e2e");
    await create.getByRole("button", { name: "Tạo" }).click();
    const shown = page.getByRole("dialog", { name: "Mật khẩu tạm" });
    await expect(shown.getByLabel("Mật khẩu tạm")).toHaveValue(/^\S{14}$/);
    await shown.getByRole("button", { name: "Đã chép, đóng" }).click();
    expect((await find(request, username))?.enabled, "tài khoản mới đang mở").toBe(true);

    await page.getByLabel("Tìm", { exact: true }).fill(username);
    await page.getByRole("button", { name: `Vai trò của ${username}` }).click();
    const roles = page.getByRole("dialog", { name: `Vai trò của ${username}` });
    await roles.getByRole("checkbox", { name: "Người duyệt" }).check();
    await roles.getByRole("button", { name: "Lưu vai trò" }).click();
    await expect(page.getByRole("status").getByText(`Đã lưu vai trò của ${username}.`)).toBeVisible();
    expect((await find(request, username))?.roles, "API trả vai trò mới").toContain("manager");

    await page.getByRole("button", { name: `Khóa ${username}` }).click();
    await page
      .getByRole("dialog", { name: `Khóa tài khoản ${username}` })
      .getByRole("button", { name: "Khóa" })
      .click();
    await expect(page.getByRole("button", { name: `Mở khóa ${username}` })).toBeVisible();
    expect((await find(request, username))?.enabled, "API trả tài khoản đã khóa").toBe(false);

    await expect(
      page.getByRole("region", { name: "Nhật ký quản lý tài khoản" }).getByText(username).first(),
    ).toBeVisible();
  } finally {
    const row = await find(request, username);
    if (row) {
      if (row.enabled) {
        await request.put(`/v1/workflow/users/${encodeURIComponent(row.sub)}/enabled`, {
          headers: { Authorization: `Bearer ${await token(request, ADMIN)}` },
          data: { enabled: false },
        });
      }
      await dropUser(request, row.sub);
    }
  }
});

test("quản trị xã không thấy tài khoản của xã khác và không có nút sửa chính mình", async ({ page, request }) => {
  const response = await request.get("/v1/workflow/users?q=user.b", {
    headers: { Authorization: `Bearer ${await token(request, ADMIN)}` },
  });
  expect((await response.json()).users, "danh sách của xa-a không có user.b").toEqual([]);
  await page.goto("/");
  await signIn(page, ADMIN);
  // Mở trang khác ngay sau khi bấm đăng nhập thì cắt ngang bước nhận token; đi qua menu như bài trên.
  await openMenuItem(page, "Người dùng");
  await page.getByLabel("Tìm", { exact: true }).fill(ADMIN);
  await expect(page.getByText("Tài khoản của bạn")).toBeVisible();
  await expect(page.getByRole("button", { name: `Vai trò của ${ADMIN}` })).toHaveCount(0);
});
