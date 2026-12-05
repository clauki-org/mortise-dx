// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Văn bản của trợ lý" (ADR 0118): admin.a tải một tệp Word lên, văn bản hiện trong danh sách với nguồn "Đơn vị
// tải lên", bấm tên thì thấy nội dung tệp vẽ ngay trên trang và tải được bản gốc; admin.b không thấy văn bản đó qua
// API; xóa có hộp xác nhận và văn bản mất khỏi danh sách. Cán bộ không có mục này trên menu. Bài tự xóa văn bản đã tải;
// bản gốc ở lại kho tệp vì API tệp chưa có đường xóa.

import { expect, test } from "@playwright/test";
import { docx } from "./docx.ts";
import { openMenuItem, sidebar, signIn, token, uniqueTitle } from "./support.ts";

type Listing = { documents: { document_id: string; title: string }[] };

test("quản trị xã tải văn bản Word lên, xem bản gốc rồi xóa", async ({ page, request }) => {
  const title = uniqueTitle("Quy chế làm việc thử");
  const content = docx([
    "QUY CHẾ LÀM VIỆC",
    "Điều 1. Phạm vi",
    "Quy chế này áp dụng cho cán bộ của xã.",
    "Điều 2. Họp giao ban",
    "Họp giao ban vào sáng thứ Hai hằng tuần tại phòng họp tầng 2.",
  ]);
  await page.goto("/");
  await signIn(page, "admin.a");
  await openMenuItem(page, "Văn bản của trợ lý");
  await expect(page).toHaveURL(/\/assistant-documents$/);
  await expect(page.getByRole("heading", { level: 1, name: "Văn bản của trợ lý" })).toBeVisible();

  await page.locator('input[type="file"]').setInputFiles({
    name: "quy-che-thu.docx",
    mimeType: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    buffer: content,
  });
  await page.getByRole("textbox", { name: "Tên văn bản" }).fill(title);
  await page.getByRole("button", { name: "Tải lên" }).click();
  await expect(page.getByRole("status").filter({ hasText: `Đã tải lên "${title}"` })).toBeVisible();
  const row = page.getByRole("row").filter({ hasText: title });
  await expect(row).toContainText("Đơn vị tải lên");

  // Xã khác không thấy văn bản vừa tải, kể cả khi gọi thẳng API.
  const other = await request.post("/v1/assistant/documents/list", {
    headers: { Authorization: `Bearer ${await token(request, "admin.b")}` },
  });
  expect(other.status()).toBe(200);
  expect(((await other.json()) as Listing).documents.map((d) => d.title)).not.toContain(title);

  await row.getByRole("button", { name: title }).click();
  const dialog = page.getByRole("dialog", { name: title });
  await expect(dialog.getByTestId("docx-preview")).toContainText("Họp giao ban vào sáng thứ Hai hằng tuần");
  const download = page.waitForEvent("download");
  await dialog.getByRole("button", { name: "Tải bản gốc" }).click();
  expect((await download).suggestedFilename()).toMatch(/\.docx$/);
  await dialog.getByRole("button", { name: "Đóng" }).click();

  await row.getByRole("button", { name: "Xóa" }).click();
  await page.getByRole("dialog", { name: "Xóa văn bản" }).getByRole("button", { name: "Xóa văn bản" }).click();
  await expect(page.getByRole("status").filter({ hasText: `Đã xóa "${title}"` })).toBeVisible();
  await expect(page.getByRole("row").filter({ hasText: title })).toHaveCount(0);
});

test("cán bộ không có mục văn bản của trợ lý trên menu", async ({ page }) => {
  await page.goto("/");
  await signIn(page, "user.a");
  await page.getByRole("heading", { level: 1 }).first().waitFor();
  const burger = page.getByRole("button", { name: "Mở menu" });
  if (await burger.isVisible()) await burger.click();
  await expect(sidebar(page)).toHaveAttribute("aria-busy", "false");
  await expect(sidebar(page).getByRole("link", { name: "Văn bản của trợ lý", exact: true })).toHaveCount(0);
});
