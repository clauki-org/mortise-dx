// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang đăng nhập Keycloak mang thương hiệu của bản cài (ADR 0076): tiếng Việt kể cả khi trình duyệt xin tiếng Anh,
// tên org của thương hiệu đang dùng (bản ghi của trang "Thương hiệu" hay /branding.json, ADR 0108), và vừa màn hình
// điện thoại.
// Đăng nhập thật qua trang này (mật khẩu, OTP, Passkey) do signIn trong các bài khác đi qua.

import { expect, test } from "@playwright/test";
import { effectiveBranding } from "./support.ts";

// Trình duyệt tiếng Anh ở bề ngang điện thoại nhỏ: realm chỉ có tiếng Việt nên Accept-Language không đổi trang, và
// trang đăng nhập không được tràn ngang ở 360px.
test.use({ locale: "en-US", viewport: { width: 360, height: 740 } });

test("trang đăng nhập tiếng Việt mang tên org của bản cài, không tràn ngang", async ({ page }) => {
  const branding: { name: string } = await effectiveBranding(page.request);
  await page.goto("/");
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "vi");
  await expect(page.locator("#kc-header-wrapper")).toHaveText(branding.name);
  await expect(page.locator("label[for=password]")).toContainText("Mật khẩu");
  // Chuỗi thay vì hàm: tsconfig của e2e chạy trên Node, không có kiểu DOM.
  const overflow = await page.evaluate<number>("document.documentElement.scrollWidth - window.innerWidth");
  expect(overflow, "trang đăng nhập không tràn ngang ở 360px").toBeLessThanOrEqual(0);
});
