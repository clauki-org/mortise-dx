// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang đăng nhập Keycloak mang thương hiệu của bản cài (ADR 0076): tiếng Việt kể cả khi trình duyệt xin tiếng Anh,
// tên org của thương hiệu đang dùng (bản ghi của trang "Thương hiệu" hay /branding.json, ADR 0108), và vừa màn hình
// điện thoại.
// Đăng nhập thật qua trang này (mật khẩu, OTP, Passkey) do signIn trong các bài khác đi qua. Bản cài chỉ chạy trên
// máy này điền sẵn mật khẩu demo (ADR 0113); một bài giữ việc điền đó không chen vào ô người dùng đang gõ, hai bài cuối
// kiểm trang OTP của người duyệt demo điền sẵn mã OTP demo: ở bản cài có mã PIN sau khi nhập đúng mã, ở bản cài cục bộ
// không cần mã, và lời gọi kèm tên tài khoản.

import { expect, test } from "@playwright/test";
import { effectiveBranding, password } from "./support.ts";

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

test("mật khẩu demo không điền vào ô người dùng đã bấm vào", async ({ page }) => {
  const state: { enabled: boolean; pin?: boolean } = await (await page.request.get("/v1/demo-accounts")).json();
  test.skip(!state.enabled || state.pin !== false, "bản cài này không điền sẵn mật khẩu demo");
  // Giữ danh sách demo lại tới khi ô mật khẩu đã được bấm vào: trước khi sửa, script gán mật khẩu demo vào ô đang
  // trống, phần gõ tiếp nối vào sau và Keycloak nhận hai lần mật khẩu.
  let release: () => void = () => undefined;
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/v1/demo-accounts", async (route) => {
    if (route.request().method() === "POST") await held;
    await route.continue();
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  const box = page.locator("#password");
  await box.click();
  const listed = page.waitForResponse((r) => r.url().endsWith("/v1/demo-accounts") && r.request().method() === "POST");
  release();
  await listed;
  // Danh sách đã vẽ thì script đã chạy qua bước điền sẵn.
  await expect(page.getByText("Bấm một tài khoản để đăng nhập.")).toBeVisible();
  await box.pressSequentially(password());
  // So khớp thay vì toBe: bài trượt thì log CI không in mật khẩu demo.
  expect((await box.inputValue()) === password(), "ô mật khẩu giữ đúng phần đã gõ").toBe(true);
});

test("bản cài có mã PIN: nhập đúng mã thì trang OTP điền sẵn mã OTP demo", async ({ page }) => {
  const state: { enabled: boolean; pin?: boolean } = await (await page.request.get("/v1/demo-accounts")).json();
  const pin = process.env.MORTISE_DEMO_PIN || "";
  test.skip(!state.enabled || state.pin !== true || !pin, "bản cài này không hỏi mã PIN, hay .env không có mã");
  await page.goto("/");
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await page.getByRole("button", { name: "Tài khoản demo" }).click();
  await page.locator("#mortise-demo-pin").fill(pin);
  await page.getByRole("button", { name: "Mở danh sách" }).click();
  // Người duyệt demo có khóa OTP do make seed gắn (ADR 0011); người duyệt đầu tiên của org chạy bản cài là đủ.
  const approver = page
    .locator(".mortise-demo__account")
    .filter({ has: page.locator(".mortise-demo__name", { hasText: /^manager\./ }) })
    .filter({ hasText: "Cần mã OTP" })
    .first();
  await approver.click();
  // Không bấm "Đăng nhập": gửi mã thì Keycloak không nhận lại mã đó nữa, mà scripts/otp.py không biết, nên bài signIn
  // sau có thể nhận đúng mã đó và bị từ chối.
  await expect(page.locator("#otp")).toHaveValue(/^[0-9]{6}$/);
});

test("bản cài cục bộ: trang OTP của người duyệt demo điền sẵn mã, lời gọi kèm tên tài khoản", async ({ page }) => {
  const state: { enabled: boolean; pin?: boolean } = await (await page.request.get("/v1/demo-accounts")).json();
  test.skip(!state.enabled || state.pin !== false, "bản cài này không mở danh sách demo không cần mã");
  await page.goto("/");
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  const approver = page
    .locator(".mortise-demo__account")
    .filter({ has: page.locator(".mortise-demo__name", { hasText: /^manager\./ }) })
    .filter({ hasText: "Cần mã OTP" })
    .first();
  const username = (await approver.locator(".mortise-demo__name").textContent()) ?? "";
  const asked = page.waitForRequest((r) => r.url().endsWith("/v1/demo-accounts/otp"));
  await approver.click();
  // Máy chủ chỉ trả mã cho tài khoản demo còn khóa OTP chung, nên trang OTP phải gửi tên đang đăng nhập; tài khoản
  // khác (người duyệt tạo trên trang "Người dùng") nhận 404 và ô để trống, kiểm ở test_demo_accounts.py.
  expect((await asked).postDataJSON()).toMatchObject({ username });
  // Không bấm "Đăng nhập", cùng lý do bài trên.
  await expect(page.locator("#otp")).toHaveValue(/^[0-9]{6}$/);
});
