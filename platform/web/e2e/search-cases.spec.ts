// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Tìm hồ sơ trong ô tìm chung (ADR 0093) qua gói kho vật tư. user.a (xã Thanh Đông) và user.b (xã Thanh Tây) mỗi người
// lập một đề nghị có tên mang dấu cùng một từ đánh dấu; user.a gõ không dấu thì chỉ thấy đề nghị của mình trong nhóm
// "Hồ sơ" và bấm mở đúng màn hình hồ sơ. Nhóm "Văn bản" cần chữ nhận dạng của dịch vụ ocr nên kiểm ở `make smoke` khi
// chạy `make ocr-up`. Cần gói đã cài (`make app-install APP=supplies-commune`); bài tự tạo và tự dọn dữ liệu.

import { type APIRequestContext, expect, test } from "@playwright/test";
import { dropInstance, graphql, signIn, token } from "./support.ts";

const PREFIX = "app_supplies_commune";

async function stock(request: APIRequestContext, admin: string, code: string, remove = false) {
  const mutation = remove
    ? `mutation($c: String!) { delete_${PREFIX}_items(where: {code: {_eq: $c}}) { affected_rows }
        delete_${PREFIX}_stores(where: {code: {_eq: $c}}) { affected_rows } }`
    : `mutation($c: String!) { insert_${PREFIX}_stores_one(object: {code: $c, name: $c}) { id }
        insert_${PREFIX}_items_one(object: {store_code: $c, code: $c, name: $c, unit: "cái", kind: "consumable",
        quantity: 5}) { id } }`;
  await graphql(request, admin, mutation, { c: code }, "tenant_admin");
}

async function file(request: APIRequestContext, username: string, code: string, title: string): Promise<string> {
  const response = await request.post("/v1/workflow/processes/supply-request/instances", {
    headers: { Authorization: `Bearer ${await token(request, username)}` },
    data: { variables: { title, storeCode: code, itemCode: code, quantity: 1, reason: "Kiểm thử tìm hồ sơ" } },
  });
  expect(response.ok(), `${username} lập đề nghị`).toBeTruthy();
  return (await response.json()).id;
}

async function found(request: APIRequestContext, username: string, q: string): Promise<string[]> {
  const query = new URLSearchParams({ process: "supply-request", q, state: "all" });
  const response = await request.get(`/v1/workflow/cases?${query}`, {
    headers: { Authorization: `Bearer ${await token(request, username)}` },
  });
  expect(response.ok(), `${username} tìm hồ sơ`).toBeTruthy();
  return (await response.json()).items.map((item: { id: string }) => item.id);
}

test("user.a tìm không dấu thấy đề nghị mình lập, không thấy đề nghị của user.b", async ({ page, request }) => {
  const marker = `hs${Date.now().toString(36)}`;
  const title = `Đề nghị sửa trường mầm non ${marker}`;
  const typed = `de nghi truong mam ${marker}`;
  const created: string[] = [];
  try {
    await stock(request, "admin.a", marker);
    await stock(request, "admin.b", marker);
    const own = await file(request, "user.a", marker, title);
    created.push(own);
    const other = await file(request, "user.b", marker, title);
    created.push(other);

    expect(await found(request, "user.a", typed)).toEqual([own]);
    expect(await found(request, "user.b", typed), "user.b chỉ thấy đề nghị của mình").toEqual([other]);

    await page.goto("/");
    await signIn(page, "user.a");
    const box = page.getByRole("searchbox", { name: "Tìm trong mọi ứng dụng" });
    await box.fill(typed);
    await box.press("Enter");
    const group = page.getByRole("region", { name: "Hồ sơ", exact: true });
    await expect(group.getByRole("link", { name: title })).toHaveCount(1);
    await group.getByRole("link", { name: title }).click();
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
    expect(page.url()).toContain(encodeURIComponent(own));
  } finally {
    for (const instance of created) {
      await dropInstance(request, instance).catch((error) => console.warn(`Dọn hồ sơ thử chưa xong: ${error}`));
    }
    for (const admin of ["admin.a", "admin.b"]) {
      await stock(request, admin, marker, true).catch((error) => console.warn(`Dọn kho thử chưa xong: ${error}`));
    }
  }
});
