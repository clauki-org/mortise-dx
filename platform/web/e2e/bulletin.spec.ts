// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Gói bảng tin nội bộ trên trình duyệt: lãnh đạo xã Thanh Đông đăng tin phải đọc bằng biểu mẫu "Đăng tin", cán bộ xã
// Thanh Đông thấy tin ở "Tin cần đọc", xác nhận đã đọc bằng nút thêm dòng con, tin rời danh sách của cán bộ; kiểu Lịch
// của "Bảng tin" hiện tin ở ô hôm nay theo ngày diễn ra. Gói chưa cài (`make app-install APP=bulletin`) thì bài bỏ qua.
// Bài tự tạo và tự dọn dữ liệu nên không cần dữ liệu demo.

import { type APIRequestContext, expect, type Page, test } from "@playwright/test";
import { graphql, openMenuItem, signIn, uniqueTitle } from "./support.ts";

const PREFIX = "app_bulletin";

async function installed(request: APIRequestContext): Promise<boolean> {
  const data = await graphql<{ rows: { item: string }[] }>(
    request,
    "user.a",
    `{ rows: platform_menu_items(where: {app: {_eq: "bulletin"}}, limit: 1) { item } }`,
  );
  return data.rows.length > 0;
}

/** Ngày hôm nay theo giờ máy chạy bài, cùng giờ với trình duyệt mà lịch dùng để đánh dấu ô hôm nay. */
function today(): string {
  const now = new Date();
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

async function search(page: Page, text: string) {
  await page.getByRole("textbox", { name: "Tìm" }).fill(text);
  await page.getByRole("button", { name: "Tìm" }).click();
}

test("lãnh đạo đăng tin phải đọc, cán bộ xác nhận và tin rời Tin cần đọc, lịch hiện tin đúng ngày", async ({
  browser,
  page,
  request,
}) => {
  test.skip(!(await installed(request)), "gói bulletin chưa cài trên bản cài này");
  const title = uniqueTitle("Họp giao ban e2e");
  const day = today();
  try {
    // Lãnh đạo đăng tin trong phiên trình duyệt riêng; phiên của cán bộ dùng trang mặc định.
    const { baseURL, locale } = test.info().project.use;
    const manager = await (await browser.newContext({ baseURL, locale })).newPage();
    await manager.goto("/");
    await signIn(manager, "manager.a");
    // Biểu mẫu đăng tin không còn trên menu (ADR 0078): mở bằng nút trên danh sách bảng tin.
    await openMenuItem(manager, "Bảng tin");
    await manager.getByRole("link", { name: "Đăng tin", exact: true }).click();
    await manager.getByLabel(/Tiêu đề/).fill(title);
    await manager.getByRole("combobox", { name: "Loại tin" }).click();
    await manager.getByRole("option", { name: "Lịch công tác" }).click();
    await manager.getByLabel(/Nội dung/).fill("Họp giao ban đầu tuần.\nCác bộ phận chuẩn bị báo cáo ngắn.");
    // Ô ngày hiện và nhận ngày theo kiểu Việt Nam (formConfig.ts); giá trị gửi đi vẫn là ngày ISO.
    const [year, month, date] = day.split("-");
    await manager.getByLabel(/Ngày diễn ra/).fill(`${date}/${month}/${year}`);
    await manager.getByLabel(/Ngày diễn ra/).press("Tab");
    await manager.getByRole("checkbox", { name: /Mỗi người phải xác nhận đã đọc/ }).check();
    await manager.getByRole("button", { name: "Đăng tin", exact: true }).click();
    await expect(manager.getByText("Đã đăng tin.")).toBeVisible();
    await manager.context().close();
    const posted = await graphql<{ rows: { event_on: string; must_ack: boolean; author_name: string }[] }>(
      request,
      "user.a",
      `query($t: String!) { rows: ${PREFIX}_posts(where: {title: {_eq: $t}}) { event_on must_ack author_name } }`,
      { t: title },
    );
    expect(posted.rows).toEqual([{ event_on: day, must_ack: true, author_name: "manager.a" }]);

    await page.goto("/");
    await signIn(page, "user.a");
    await openMenuItem(page, "Tin cần đọc");
    await search(page, title);
    await page.getByRole("link", { name: title }).click();
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await expect(page.getByText("Các bộ phận chuẩn bị báo cáo ngắn.")).toBeVisible();
    await page.getByRole("button", { name: "Xác nhận đã đọc" }).click();
    const dialog = page.getByRole("dialog", { name: "Xác nhận đã đọc" });
    await dialog.getByRole("checkbox", { name: /Tôi đã đọc và nắm nội dung tin này/ }).check();
    await dialog.getByRole("button", { name: "Xác nhận", exact: true }).click();
    await expect(page.getByText("Đã ghi xác nhận của bạn.")).toBeVisible();
    await expect(page.getByRole("cell", { name: "user.a", exact: true })).toBeVisible();

    await openMenuItem(page, "Tin cần đọc");
    await search(page, title);
    await expect(page.getByRole("link", { name: title })).toHaveCount(0);

    await openMenuItem(page, "Bảng tin");
    await page.getByRole("radiogroup", { name: "Kiểu hiển thị" }).getByText("Lịch", { exact: true }).click();
    await expect(page).toHaveURL(/view=calendar/);
    await expect(page.locator('[aria-current="date"]').getByRole("link", { name: title })).toBeVisible();
  } finally {
    // Xóa tin kéo theo lượt xác nhận (ON DELETE CASCADE).
    await graphql(
      request,
      "manager.a",
      `mutation($t: String!) { delete_${PREFIX}_posts(where: {title: {_eq: $t}}) { affected_rows } }`,
      { t: title },
      "manager",
    ).catch((error) => console.warn(`Dọn tin thử chưa xong: ${error}`));
  }
});
