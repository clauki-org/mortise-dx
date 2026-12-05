// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Số trỏ về bản ghi nguồn trên trình duyệt (ADR 0072): quản trị xã Thanh Đông thêm một cơ sở thiếu mọi thứ; lãnh đạo xã
// Thanh Đông (thấy mọi cơ sở của xã) bấm số "Chưa có người duyệt" của khối phân công và số "Chưa có tọa độ" của khối
// chất lượng dữ liệu, danh sách mở ra có đúng bằng ấy dòng, gồm cơ sở vừa thêm, có nhãn của điều kiện; lãnh đạo xã
// Thanh Tây bấm cùng số thì thấy số và danh sách của xã Thanh Tây, không có cơ sở của xã Thanh Đông; cán bộ xã Thanh
// Đông mở thẳng đường dẫn của điều kiện thì được báo không mở được thay vì thấy danh sách thiếu dòng. Cần gói đã cài
// (`make app-install APP=facilities-commune`); bài tự tạo và tự xóa cơ sở thử.

import { type APIRequestContext, type Browser, expect, type Page, type TestInfo, test } from "@playwright/test";
import { graphql, openMenuItem, signIn, uniqueTitle } from "./support.ts";

const PREFIX = "app_facilities_commune";
const LIST = "/apps/facilities-commune/facilities";

// Thẻ, điều kiện mà nó mở và view, cột của con số; cùng cặp với dashboards/overview.yaml và catalog/facilities.yaml.
const CARDS = [
  {
    region: "Phân công cơ sở",
    label: "Chưa có người duyệt",
    preset: "Cơ sở chưa có người duyệt",
    view: "facility_coverage",
    column: "without_approver",
  },
  {
    region: "Dữ liệu cơ sở còn thiếu",
    label: "Chưa có tọa độ",
    preset: "Cơ sở chưa có tọa độ",
    view: "data_quality",
    column: "missing_location",
  },
] as const;

/** Con số mà Hasura trả cho tài khoản với vai trò manager, như khối của trang. */
async function numberOf(request: APIRequestContext, username: string, view: string, column: string) {
  const data = await graphql<{ rows: Record<string, number>[] }>(
    request,
    username,
    `{ rows: ${PREFIX}_${view} { ${column} } }`,
    {},
    "manager",
  );
  expect(data.rows, `${view} của ${username}`).toHaveLength(1);
  return Number(data.rows[0]?.[column]);
}

// Mở đường dẫn trước rồi mới đăng nhập: phiên đăng nhập chỉ nằm trong trang, tải lại trang sau khi đăng nhập là về
// màn hình đăng nhập.
async function open(browser: Browser, testInfo: TestInfo, username: string, path = "/") {
  const { baseURL, locale } = testInfo.project.use;
  const context = await browser.newContext({ baseURL, locale });
  const page = await context.newPage();
  await page.goto(path);
  await signIn(page, username);
  return { context, page };
}

/** Bấm con số của thẻ trên bảng điều hành; trả các dòng của bảng danh sách vừa mở. */
async function drill(page: Page, card: (typeof CARDS)[number], value: number) {
  await openMenuItem(page, "Bảng điều hành");
  const region = page.getByRole("region", { name: card.region, exact: true });
  await region.getByRole("link", { name: `${card.label}: ${value}, xem danh sách`, exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`${LIST}\\?preset=`));
  await expect(page.getByRole("group", { name: "Điều kiện đang áp" })).toContainText(`Đang xem: ${card.preset}`);
  // Một trang có 20 dòng; số lớn hơn thì so số dòng của một trang không còn nói gì.
  expect(value, "số nhỏ hơn cỡ một trang của danh sách").toBeLessThanOrEqual(20);
  const rows = page.getByRole("table").locator("tbody tr");
  await expect(rows).toHaveCount(value);
  return rows;
}

test("số trên bảng điều hành mở đúng các cơ sở tạo nên nó; xã Thanh Tây chỉ thấy cơ sở của xã Thanh Tây", async ({
  browser,
  request,
}, testInfo) => {
  // Ba lần đăng nhập, hai của người duyệt cần OTP: scripts/otp.py có thể phải chờ khung 30 giây mới.
  test.slow();
  const code = uniqueTitle("e2e-dq").replaceAll(" ", "-");
  const pages: { close: () => Promise<void> }[] = [];
  let facilityId: string | undefined;
  try {
    const created = await graphql<{ row: { id: string } }>(
      request,
      "admin.a",
      `mutation($code: String!) { row: insert_${PREFIX}_facilities_one(object: {code: $code, name: $code}) { id } }`,
      { code },
      "tenant_admin",
    );
    facilityId = created.row.id;

    const head = await open(browser, testInfo, "manager.a");
    pages.push(head.context);
    for (const card of CARDS) {
      const value = await numberOf(request, "manager.a", card.view, card.column);
      expect(value, `${card.column} của xã Thanh Đông tính cả cơ sở vừa thêm`).toBeGreaterThan(0);
      const rows = await drill(head.page, card, value);
      await expect(rows.filter({ hasText: code })).toHaveCount(1);
      // Danh mục cơ sở đọc bằng manager khi người xem có vai trò đó (role của catalog/facilities.yaml), cùng vai trò
      // với điều kiện, nên dòng dẫn tới chi tiết.
      await expect(rows.filter({ hasText: code }).getByRole("link", { name: code, exact: true })).toHaveCount(1);
    }

    const other = await open(browser, testInfo, "manager.b");
    pages.push(other.context);
    for (const card of CARDS) {
      const value = await numberOf(request, "manager.b", card.view, card.column);
      if (value === 0) continue;
      const rows = await drill(other.page, card, value);
      await expect(rows.filter({ hasText: code })).toHaveCount(0);
    }

    const clerk = await open(browser, testInfo, "user.a", `${LIST}?preset=without-approver`);
    pages.push(clerk.context);
    await expect(clerk.page.getByText('Không mở được danh sách "Cơ sở chưa có người duyệt"')).toBeVisible();
    await expect(clerk.page.getByRole("table")).toHaveCount(0);
  } finally {
    for (const page of pages) await page.close();
    if (facilityId) {
      await graphql(
        request,
        "admin.a",
        `mutation($id: uuid!) { delete_${PREFIX}_facilities_by_pk(id: $id) { id } }`,
        { id: facilityId },
        "tenant_admin",
      );
    }
  }
});
