// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Cài giao diện như ứng dụng (ADR 0090): nginx dựng manifest từ branding.json của bản cài, và service worker đăng ký
// được trên trang thật (CSP thật, cùng origin). Chromium hỗ trợ cả hai.

import { expect, test } from "@playwright/test";
import { effectiveBranding } from "./support.ts";

test.use({ serviceWorkers: "allow" });

test("manifest mang tên của bản cài và mở thẳng Việc của tôi", async ({ request }) => {
  const branding: { name: string; short_name: string } = await effectiveBranding(request);
  const response = await request.get("/manifest.webmanifest");
  expect(response.ok()).toBeTruthy();
  expect(response.headers()["content-type"]).toContain("application/manifest+json");
  const manifest = await response.json();
  expect(manifest).toMatchObject({
    name: branding.name,
    short_name: branding.short_name,
    start_url: "/tasks",
    display: "standalone",
  });
});

test("service worker đăng ký với phạm vi cả trang", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator('link[rel="manifest"]')).toHaveAttribute("href", "/manifest.webmanifest");
  // Chuỗi thay vì hàm: tsconfig của e2e chạy trên Node, không có kiểu DOM.
  const scope = await page.evaluate<string>("navigator.serviceWorker.ready.then((registration) => registration.scope)");
  expect(scope).toBe(new URL("/", page.url()).href);
});
