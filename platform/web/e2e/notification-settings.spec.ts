// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// "Cài đặt thông báo" (ADR 0085): mở từ chuông, tắt rồi bật lại email và lựa chọn còn sau khi tải lại trang; đăng ký
// đẩy của một trình duyệt được lưu cho đúng người và gỡ được. Chromium chạy không giao diện có thể không đăng ký được
// với dịch vụ đẩy thật, nên phần đẩy gửi một đăng ký giả qua API (địa chỉ FCM không tồn tại, khóa P-256 thật); tin đẩy
// tới trình duyệt thật cần dịch vụ đẩy của hãng, không kiểm được trong CI.

import { createECDH, randomBytes } from "node:crypto";
import { expect, type Page, test } from "@playwright/test";
import { signIn, token } from "./support.ts";

const SETTINGS = "/v1/workflow/notification-settings";
const emailSwitch = (page: Page) => page.getByRole("switch", { name: "Nhận email" });
// Ô input của Mantine Switch không có kích thước; bấm vào nhãn bọc nó như người dùng bấm vào nút gạt.
const flip = (page: Page) => emailSwitch(page).locator("xpath=ancestor::label[1]").click();

test("mở cài đặt từ chuông, tắt rồi bật lại email", async ({ page }) => {
  await page.goto("/");
  await signIn(page, "user.a");
  await page.getByRole("button", { name: /^Thông báo,/ }).click();
  await page.getByRole("button", { name: "Cài đặt thông báo" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Cài đặt thông báo" })).toBeVisible();
  await expect(page.getByRole("switch", { name: "Thông báo đẩy trên trình duyệt này" })).toBeVisible();

  // Tài khoản demo có email đã xác minh, nên email bật sẵn; bản cài chưa cấu hình SMTP vẫn lưu lựa chọn.
  const email = emailSwitch(page);
  await expect(page.getByText("Gửi tới user.a@demo.invalid", { exact: false })).toBeVisible();
  await expect(email).toBeEnabled();
  await expect(email).toBeChecked();
  try {
    await flip(page);
    await expect(email).not.toBeChecked();
    await page.reload();
    await expect(emailSwitch(page)).not.toBeChecked();
  } finally {
    // Trả về mặc định để lần chạy sau thấy cùng trạng thái.
    if (!(await emailSwitch(page).isChecked())) await flip(page);
    await expect(emailSwitch(page)).toBeChecked();
  }
});

test("đăng ký đẩy của trình duyệt lưu cho đúng người và gỡ được", async ({ request }) => {
  const auth = { Authorization: `Bearer ${await token(request, "user.a")}` };
  const before = await (await request.get(SETTINGS, { headers: auth })).json();
  test.skip(before.push.key === null, "Bản cài chưa có VAPID_PRIVATE_KEY");

  const ecdh = createECDH("prime256v1");
  ecdh.generateKeys();
  const endpoint = `https://fcm.googleapis.com/fcm/send/e2e-${randomBytes(8).toString("hex")}`;
  const keys = { p256dh: ecdh.getPublicKey().toString("base64url"), auth: randomBytes(16).toString("base64url") };
  const query = `${SETTINGS}?endpoint=${encodeURIComponent(endpoint)}`;

  const refused = await request.put("/v1/workflow/push-subscriptions", {
    headers: auth,
    data: { endpoint: "https://intranet.invalid/x", keys },
  });
  expect(refused.status()).toBe(400);

  expect(
    (await request.put("/v1/workflow/push-subscriptions", { headers: auth, data: { endpoint, keys } })).status(),
  ).toBe(204);
  expect((await (await request.get(query, { headers: auth })).json()).push.subscribed).toBe(true);
  const other = { Authorization: `Bearer ${await token(request, "user.b")}` };
  expect((await (await request.get(query, { headers: other })).json()).push.subscribed).toBe(false);

  expect(
    (await request.delete("/v1/workflow/push-subscriptions", { headers: auth, data: { endpoint } })).status(),
  ).toBe(204);
  expect((await (await request.get(query, { headers: auth })).json()).push.subscribed).toBe(false);
});
