// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang chào cho khách chưa đăng nhập (ADR 0077): tên org và khẩu hiệu của thương hiệu đang dùng, mọi ứng dụng trong
// /welcome/apps.json mà bản cài phục vụ, vừa màn hình 360px, không lỗi trợ năng WCAG A, AA mức nặng; bấm Đăng nhập
// thì vào được như trước.

import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { effectiveBranding, signIn } from "./support.ts";

test.use({ viewport: { width: 360, height: 740 } });

test("khách thấy tên org và ứng dụng của bản cài, rồi đăng nhập được", async ({ page }) => {
  const branding: { name: string; short_name: string; welcome?: { tagline?: string } } = await effectiveBranding(
    page.request,
  );
  const listed: { apps: { name: string }[] } = await (await page.request.get("/welcome/apps.json")).json();
  await page.goto("/");
  // Tiêu đề cấp 1 là khẩu hiệu của bản cài, không khai thì là lời chào kèm tên ngắn; tên đầy đủ là tiêu đề tab.
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    branding.welcome?.tagline ?? `Chào mừng đến với ${branding.short_name}`,
  );
  await expect(page).toHaveTitle(branding.name);
  // make e2e cài hai gói (Makefile), nên danh sách phải có ứng dụng.
  expect(listed.apps.length, "danh sách ứng dụng công khai có gói đã cài").toBeGreaterThan(0);
  const cards = page.getByRole("region", { name: "Ứng dụng đang mở" });
  for (const app of listed.apps) await expect(cards.getByText(app.name, { exact: true })).toBeVisible();

  const overflow = await page.evaluate<number>("document.documentElement.scrollWidth - window.innerWidth");
  expect(overflow, "trang chào không tràn ngang ở 360px").toBeLessThanOrEqual(0);
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  const blocking = result.violations.filter((violation) => ["critical", "serious"].includes(violation.impact ?? ""));
  expect(blocking.map((violation) => violation.id)).toEqual([]);

  await signIn(page, "user.a");
  await expect(page.getByRole("navigation", { name: "Menu chính" })).toBeAttached();
});
