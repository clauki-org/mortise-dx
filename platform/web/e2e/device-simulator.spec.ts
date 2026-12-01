// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Giả lập thiết bị" (ADR 0104). Bản cài không bật SIMULATOR_CONTROL: cổng trả 404 cho /v1/simulator, menu không
// có mục, các bài cần bộ giả lập tự bỏ qua. Bản cài bật (`SIMULATOR_CONTROL=on` trong .env rồi `make up`): user.a bị từ
// chối, admin.b không thấy và không điều khiển được thiết bị chỉ xa-a có, admin.a ép độ ẩm và bấm "Mất tín hiệu",
// "Bình thường" trên trang. Mọi thiết bị đã đổi được đặt lại trong finally.

import { type APIRequestContext, expect, test } from "@playwright/test";
import { openMenuItem, sidebar, signIn, token } from "./support.ts";

const DEVICES = "/v1/simulator/devices";

async function call(
  request: APIRequestContext,
  username: string,
  method: "GET" | "POST" | "PUT",
  path: string,
  data?: object,
) {
  return request.fetch(path, {
    method,
    headers: { Authorization: `Bearer ${await token(request, username)}` },
    data,
  });
}

async function enabled(request: APIRequestContext): Promise<boolean> {
  const response = await call(request, "admin.a", "GET", DEVICES);
  return response.status() !== 404;
}

test("bản cài không bật thì không có cổng và không có mục menu", async ({ page, request }) => {
  test.skip(await enabled(request), "bản cài này bật SIMULATOR_CONTROL");
  expect((await call(request, "admin.a", "GET", DEVICES)).status()).toBe(404);
  await page.goto("/");
  // Menu chỉ thêm mục sau khi hỏi bộ giả lập; chờ câu trả lời 404 đó rồi mới kết luận mục không có.
  const probed = page.waitForResponse((response) => response.url().endsWith(DEVICES));
  await signIn(page, "admin.a");
  expect((await probed).status()).toBe(404);
  await expect(sidebar(page)).toHaveAttribute("aria-busy", "false");
  await expect(sidebar(page).getByRole("link", { name: "Giả lập thiết bị" })).toHaveCount(0);
});

test("chỉ quản trị đơn vị, chỉ thiết bị của đơn vị mình", async ({ request }) => {
  test.skip(!(await enabled(request)), "bản cài không bật SIMULATOR_CONTROL");
  expect((await call(request, "user.a", "GET", DEVICES)).status()).toBe(403);
  const own = await (await call(request, "admin.b", "GET", DEVICES)).json();
  expect(own.devices.map((d: { device: string }) => d.device)).not.toContain("server-room-01");
  try {
    const refused = await call(request, "admin.b", "POST", `${DEVICES}/server-room-01/silence`);
    expect(refused.status(), "thiết bị chỉ xa-a có").toBe(404);
    const mine = await (await call(request, "admin.a", "GET", DEVICES)).json();
    const server = mine.devices.find((d: { device: string }) => d.device === "server-room-01");
    expect(server.state).not.toBe("silent");
  } finally {
    await call(request, "admin.a", "POST", `${DEVICES}/server-room-01/reset`);
  }
});

test("quản trị xã ép độ ẩm, ngắt rồi trả thiết bị về bình thường trên trang", async ({ page, request }) => {
  test.skip(!(await enabled(request)), "bản cài không bật SIMULATOR_CONTROL");
  try {
    await page.goto("/");
    await signIn(page, "admin.a");
    // Mục menu chỉ có sau khi Shell hỏi bộ giả lập; cờ aria-busy của thanh bên không chờ câu hỏi đó.
    await expect(sidebar(page).getByRole("link", { name: "Giả lập thiết bị" })).toBeVisible();
    await openMenuItem(page, "Giả lập thiết bị");
    await expect(page.getByRole("heading", { level: 1, name: "Giả lập thiết bị" })).toBeVisible();
    const card = page.locator(".mantine-Card-root").filter({ has: page.getByRole("heading", { name: "archive-01" }) });
    await card.getByRole("button", { name: "Độ ẩm 78%" }).click();
    await expect(card.getByText("Đang gửi giá trị ép")).toBeVisible();
    await expect(card.getByText("78% (ép)")).toBeVisible();
    await card.getByRole("button", { name: "Mất tín hiệu" }).click();
    await expect(card.getByText("Mất tín hiệu (đã bấm)")).toBeVisible();
    await card.getByRole("button", { name: "Bình thường" }).click();
    await expect(card.getByText("Đang gửi bình thường")).toBeVisible();
  } finally {
    await call(request, "admin.a", "POST", `${DEVICES}/archive-01/reset`);
  }
});
