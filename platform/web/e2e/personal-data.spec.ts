// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Che dữ liệu cá nhân theo vai trò (ADR 0094) qua gói cơ sở vật chất xã: số điện thoại liên hệ của cơ sở. Quản trị xã
// Thanh Đông tạo một cơ sở thử có số liên hệ và giao cho user.a (phụ trách) và manager.a (duyệt). manager.a thấy đủ số
// trên danh sách; user.a thấy bản đã che trên danh sách, màn hình chi tiết và tệp Excel xuất ra, và Hasura từ chối khi
// user.a hỏi thẳng cột gốc. Cần gói đã cài (`make app-install APP=facilities-commune`); bài tự tạo và tự dọn cơ sở thử.

import { type APIRequestContext, expect, type Page, test } from "@playwright/test";
import { readSheet } from "read-excel-file/node";
import { graphql, openMenuItem, signIn, subOf, token } from "./support.ts";

const ADMIN = "tenant_admin";
const PREFIX = "app_facilities_commune";
const PHONE = "0912 345 678";
const MASKED = "09** *** 678";

async function assign(request: APIRequestContext, facility: string, username: string, duty: string) {
  await graphql(
    request,
    "admin.a",
    `mutation($f: uuid!, $u: String!, $d: String!) { insert_${PREFIX}_facility_assignments_one(object: {facility_id: $f, user_id: $u, duty: $d}) { id } }`,
    { f: facility, u: await subOf(request, username), d: duty },
    ADMIN,
  );
}

/** Ô số liên hệ của dòng có mã `code` trên danh sách đã tìm theo mã đó. */
async function listedPhone(page: Page, code: string) {
  await openMenuItem(page, "Cơ sở nhà, đất");
  await page.getByRole("textbox", { name: "Tìm" }).fill(code);
  await page.getByRole("button", { name: "Tìm" }).click();
  const row = page.locator("table tbody tr").filter({ has: page.getByRole("link", { name: code, exact: true }) });
  await expect(row).toHaveCount(1);
  return row;
}

test("manager.a thấy đủ số liên hệ, user.a chỉ thấy bản đã che ở danh sách, chi tiết và tệp Excel", async ({
  browser,
  baseURL,
  locale,
  page,
  request,
}) => {
  const code = `E2E-PII-${Date.now().toString(36)}`;
  let facilityId: string | undefined;
  try {
    const created = await graphql<{ row: { id: string } }>(
      request,
      "admin.a",
      `mutation($code: String!, $phone: String!) { row: insert_${PREFIX}_facilities_one(object: {code: $code, name: $code, contact_phone: $phone}) { id } }`,
      { code, phone: PHONE },
      ADMIN,
    );
    facilityId = created.row.id;
    await assign(request, facilityId, "user.a", "custodian");
    await assign(request, facilityId, "manager.a", "approver");

    // Che nằm ở Hasura: vai trò user không có cột gốc, nên câu hỏi thẳng cột đó bị từ chối, còn bản che đọc được.
    const direct = await request.post("/v1/graphql", {
      headers: { Authorization: `Bearer ${await token(request, "user.a")}` },
      data: { query: `{ ${PREFIX}_facilities(where: {code: {_eq: "${code}"}}) { contact_phone } }` },
    });
    expect((await direct.json()).errors?.[0]?.message ?? "").toContain("contact_phone");
    const masked = await graphql<{ rows: { contact_phone_masked: string }[] }>(
      request,
      "user.a",
      `query($code: String!) { rows: ${PREFIX}_facilities(where: {code: {_eq: $code}}) { contact_phone_masked } }`,
      { code },
    );
    expect(masked.rows).toEqual([{ contact_phone_masked: MASKED }]);

    const manager = await browser.newContext({ baseURL, locale });
    const managerPage = await manager.newPage();
    await managerPage.goto("/");
    await signIn(managerPage, "manager.a");
    await expect(await listedPhone(managerPage, code)).toContainText(PHONE);
    await manager.close();

    await page.goto("/");
    await signIn(page, "user.a");
    const row = await listedPhone(page, code);
    await expect(row).toContainText(MASKED);
    await expect(row).not.toContainText(PHONE);

    await page.getByRole("button", { name: "Xuất", exact: true }).click();
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("menuitem", { name: "Excel (.xlsx)" }).click(),
    ]);
    const chunks: Buffer[] = [];
    for await (const chunk of await download.createReadStream()) chunks.push(chunk as Buffer);
    const cells = (await readSheet(Buffer.concat(chunks))).flat().map((cell) => String(cell ?? ""));
    expect(cells).toContain(MASKED);
    expect(cells).not.toContain(PHONE);

    await row.getByRole("link", { name: code, exact: true }).click();
    await expect(page.getByRole("heading", { level: 1, name: code })).toBeVisible();
    await expect(page.getByText(MASKED, { exact: true })).toBeVisible();
    await expect(page.getByText(PHONE, { exact: true })).toHaveCount(0);
  } finally {
    if (facilityId) {
      const id = facilityId;
      // Xóa cơ sở kéo theo phân công (khóa ngoại CASCADE).
      await graphql(
        request,
        "admin.a",
        `mutation($id: uuid!) { delete_${PREFIX}_facilities_by_pk(id: $id) { id } }`,
        { id },
        ADMIN,
      ).catch((error) => console.warn(`Dọn cơ sở thử chưa xong: ${error}`));
    }
  }
});
