// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình "Nhật ký thay đổi" (ADR 0089): admin.a (quản trị xã Thanh Đông) chỉ đọc được dòng nhật ký của xa-a, không
// đọc được dòng của xa-b dù hỏi thẳng; trên trang thấy các dòng và bấm "Kiểm chuỗi băm" thì báo nguyên vẹn. Bài chỉ
// đọc, không ghi hay sửa dữ liệu chung; các lần sửa lén nằm ở smoke (core/postgres/tests/audit_reader.sql, trong giao
// dịch rồi ROLLBACK) và kiểm thử đơn vị của workflow-api.

import { expect, test } from "@playwright/test";
import { graphql, openMenuItem, signIn, token } from "./support.ts";

const ADMIN = "admin.a";
type Rows = { core_audit_entries: { tenant_id: string }[] };
const ROWS = `query ($tenant: String) {
  core_audit_entries(where: { tenant_id: { _eq: $tenant } }, limit: 50) { tenant_id }
}`;
const ALL = "query { core_audit_entries(limit: 200, order_by: { id: desc }) { tenant_id } }";

test("quản trị xã chỉ đọc nhật ký của xã mình", async ({ request }) => {
  const own = await graphql<Rows>(request, ADMIN, ROWS, { tenant: "xa-a" }, "tenant_admin");
  expect(own.core_audit_entries.length, "xa-a có dòng nhật ký sau seed").toBeGreaterThan(0);
  const other = await graphql<Rows>(request, ADMIN, ROWS, { tenant: "xa-b" }, "tenant_admin");
  expect(other.core_audit_entries, "không có dòng nào của xa-b").toEqual([]);
  const all = await graphql<Rows>(request, ADMIN, ALL, {}, "tenant_admin");
  expect(new Set(all.core_audit_entries.map((row) => row.tenant_id))).toEqual(new Set(["xa-a"]));
  // Đối chứng theo chiều ngược: dòng của xa-a có thật (admin.a vừa đọc được), nhưng admin.b hỏi thẳng thì rỗng, nên
  // danh sách rỗng là do quyền. Không dựa vào dòng của xa-b: sau seed xã Thanh Tây có thể chưa có dòng nhật ký nào.
  const control = await graphql<Rows>(request, "admin.b", ROWS, { tenant: "xa-a" }, "tenant_admin");
  expect(control.core_audit_entries, "admin.b không đọc được dòng của xa-a").toEqual([]);
  const mine = await graphql<Rows>(request, "admin.b", ALL, {}, "tenant_admin");
  for (const row of mine.core_audit_entries) expect(row.tenant_id).toBe("xa-b");
});

test("người không phải quản trị không kiểm được chuỗi băm", async ({ request }) => {
  const response = await request.get("/v1/workflow/audit/verify", {
    headers: { Authorization: `Bearer ${await token(request, "user.a")}` },
  });
  expect(response.status()).toBe(403);
});

test("quản trị xã xem nhật ký và kiểm chuỗi băm trên trang", async ({ page }) => {
  await page.goto("/");
  await signIn(page, ADMIN);
  await openMenuItem(page, "Nhật ký thay đổi");
  await expect(page).toHaveURL(/\/audit$/);
  await expect(page.getByRole("heading", { level: 1, name: "Nhật ký thay đổi" })).toBeVisible();
  const table = page.getByRole("region", { name: "Các dòng nhật ký" });
  await expect(table.getByRole("row").nth(1)).toBeVisible();
  await table.getByRole("button", { name: "Xem trước, sau" }).first().click();
  await expect(table.getByRole("button", { name: "Ẩn" })).toHaveAttribute("aria-expanded", "true");

  await page.getByRole("button", { name: "Kiểm chuỗi băm" }).click();
  await expect(page.getByRole("status").getByText(/^Nguyên vẹn, [\d.]+ dòng$/)).toBeVisible({ timeout: 30_000 });
});
