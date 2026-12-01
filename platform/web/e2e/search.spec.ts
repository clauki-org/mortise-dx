// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Tìm toàn văn chung (ADR 0093) qua gói cơ sở vật chất xã. Quản trị xã Thanh Đông tạo một cơ sở thử có tên mang dấu và
// giao cho user.a; user.a gõ tên không dấu vào ô tìm trên thanh trên cùng, thấy cơ sở trong nhóm "Cơ sở nhà, đất" và
// bấm mở đúng màn hình chi tiết. Cán bộ xã Thanh Tây gọi cùng hàm tìm bằng token của mình và không nhận dòng nào. Cần
// gói đã cài (`make app-install APP=facilities-commune`); bài tự tạo và tự dọn cơ sở thử.

import { expect, test } from "@playwright/test";
import { graphql, signIn, subOf } from "./support.ts";

const ADMIN = "tenant_admin";
const PREFIX = "app_facilities_commune";

async function found(request: Parameters<typeof graphql>[0], username: string, q: string): Promise<string[]> {
  const data = await graphql<{ rows: { id: string }[] }>(
    request,
    username,
    `query($q: String!) { rows: ${PREFIX}_facilities_search(args: { q: $q }) { id } }`,
    { q },
  );
  return data.rows.map((row) => row.id);
}

test("user.a tìm không dấu thấy cơ sở của xã mình và mở được; xã Thanh Tây không thấy", async ({ page, request }) => {
  // Một từ chỉ có ở cơ sở thử, để kết quả không lẫn dữ liệu demo hay lần chạy trước.
  const marker = `tk${Date.now().toString(36)}`;
  const name = `Trường mầm non Đồng Xuân ${marker}`;
  const typed = `truong mam non dong xuan ${marker}`;
  let facilityId: string | undefined;
  try {
    const created = await graphql<{ row: { id: string } }>(
      request,
      "admin.a",
      `mutation($code: String!, $name: String!) { row: insert_${PREFIX}_facilities_one(object: {code: $code, name: $name, address: "Thôn Đông"}) { id } }`,
      { code: `E2E-${marker}`, name },
      ADMIN,
    );
    facilityId = created.row.id;
    // Vai trò user chỉ đọc cơ sở được phân công: không giao thì user.a cũng không tìm thấy, đúng như danh mục.
    await graphql(
      request,
      "admin.a",
      `mutation($f: uuid!, $u: String!) { insert_${PREFIX}_facility_assignments_one(object: {facility_id: $f, user_id: $u, duty: "custodian"}) { id } }`,
      { f: facilityId, u: await subOf(request, "user.a") },
      ADMIN,
    );

    expect(await found(request, "user.a", typed)).toEqual([facilityId]);
    expect(await found(request, "user.b", typed), "xã Thanh Tây không thấy cơ sở của xã Thanh Đông").toEqual([]);

    await page.goto("/");
    await signIn(page, "user.a");
    const box = page.getByRole("searchbox", { name: "Tìm trong mọi ứng dụng" });
    await box.fill(typed);
    await box.press("Enter");
    await expect(page).toHaveURL(/\/search\?q=/);
    const group = page.getByRole("region", { name: /^Cơ sở nhà, đất/ });
    await group.getByRole("link", { name }).click();
    await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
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
