// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Thương hiệu" trên trình duyệt (ADR 0108): quản trị org mở trang từ nhóm "Chung", đổi tên, khẩu hiệu, màu, tải
// logo PNG rồi lưu. Sau đó khách chưa đăng nhập thấy tên và khẩu hiệu mới trên trang chào, trang đăng nhập Keycloak
// nạp màu và khẩu hiệu mới, logo mở được không token mà /v1/graphql vẫn đòi token. Tên trên trang đăng nhập đổi ở lần
// make seed sau (smoke kiểm), nên bài này không xét. Thương hiệu được trả về như lúc
// đầu (bản ghi cũ, hay không có bản ghi) kể cả khi bài hỏng giữa chừng, vì welcome.spec.ts, login-page.spec.ts và
// pwa.spec.ts đọc thương hiệu đang dùng.
//
// Org của bản cài là MORTISE_ORG_TENANT; bài dùng admin.tinh nên bỏ qua trên bản cài có org khác (mẫu dien-mat-troi).

import { type APIRequestContext, expect, test } from "@playwright/test";
import { openMenuItem, signIn, token, uniqueTitle } from "./support.ts";

const ADMIN = "admin.tinh";
// Ảnh PNG 1x1 hợp lệ: files-api quét rồi lưu, đường công khai kiểm chữ ký PNG trước khi trả.
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==",
  "base64",
);
// Sắc 8 của violet trong Mantine 9.8.0, như PALETTES của core/workflow-api/app/brand_css.py.
const VIOLET_8 = "#6741d9";

type Admin = { record: { branding: Record<string, unknown> } | null };

async function admin(request: APIRequestContext, method: "GET" | "PUT" | "DELETE", data?: object) {
  return request.fetch("/v1/workflow/branding", {
    method,
    headers: { Authorization: `Bearer ${await token(request, ADMIN)}` },
    data,
  });
}

test("quản trị org đổi tên, khẩu hiệu, màu, logo; trang chào và trang đăng nhập đổi theo, rồi trả lại", async ({
  page,
  browser,
  request,
}) => {
  const state = await admin(request, "GET");
  test.skip(state.status() === 403, `${ADMIN} không phải quản trị org của bản cài này (MORTISE_ORG_TENANT)`);
  expect(state.ok(), "quản trị org đọc được thương hiệu").toBeTruthy();
  const initial: Admin = await state.json();
  const name = uniqueTitle("Công ty Điện lạnh Bắc Hà");
  const tagline = "Lạnh nhanh, bền lâu";
  try {
    await page.goto("/");
    await signIn(page, ADMIN);
    await openMenuItem(page, "Thương hiệu");
    await expect(page).toHaveURL(/\/branding$/);
    await expect(page.getByRole("heading", { level: 1, name: "Thương hiệu" })).toBeVisible();

    await page.getByLabel("Tên đầy đủ").fill(name);
    await page.getByLabel("Tên ngắn").fill("Bắc Hà");
    await page.getByLabel("Khẩu hiệu").fill(tagline);
    await page.getByRole("combobox", { name: "Màu chính" }).click();
    await page.getByRole("option", { name: "Tím", exact: true }).click();
    await page.locator('input[type="file"]').setInputFiles({ name: "logo.png", mimeType: "image/png", buffer: PNG });
    const preview = page.getByLabel("Xem trước thương hiệu");
    await expect(preview.getByText(name)).toBeVisible();
    await expect(preview.getByRole("img", { name: "Logo" })).toHaveAttribute("src", /^data:image\/png/);
    await expect(page.getByText("Đạt độ tương phản AA")).toBeVisible();
    await page.getByRole("button", { name: "Lưu", exact: true }).click();
    await expect(page.getByText(/Thương hiệu mới đã lưu\./)).toBeVisible();

    const published = await request.get("/v1/branding");
    expect(published.ok(), "thương hiệu mới đọc được không token").toBeTruthy();
    const branding: { name: string; color: string; logo: string; welcome: { tagline: string } } =
      await published.json();
    expect(branding).toMatchObject({ name, color: "violet", welcome: { tagline } });
    expect(branding.logo).toMatch(/^\/brand\/org-logo-[0-9a-f-]{36}\.png$/);
    const logo = await request.get(branding.logo);
    expect(`${logo.status()} ${logo.headers()["content-type"]}`, "logo mở được không token").toBe("200 image/png");
    const loginCss = await (await request.get("/v1/branding/login.css")).text();
    expect(loginCss).toContain(`--mortise-primary: ${VIOLET_8};`);
    expect(loginCss).toContain(`--mortise-tagline: "${tagline}";`);
    const graphql = await request.post("/v1/graphql", { data: { query: "{ core_tenants { id } }" } });
    expect(graphql.status(), "API dữ liệu vẫn đòi token").toBe(401);

    // Khách mới, chưa đăng nhập: trang chào mang tên và khẩu hiệu mới, trang đăng nhập nạp CSS lúc chạy.
    const guest = await browser.newContext();
    try {
      const visitor = await guest.newPage();
      await visitor.goto("/");
      await expect(visitor.getByRole("heading", { level: 1 })).toHaveText(tagline);
      await expect(visitor).toHaveTitle(name);
      await visitor.getByRole("button", { name: "Đăng nhập" }).first().click();
      await expect(visitor.locator("#kc-login")).toBeVisible();
      const primary = await visitor.evaluate<string>(
        'getComputedStyle(document.documentElement).getPropertyValue("--mortise-primary").trim()',
      );
      expect(primary, "trang đăng nhập dùng màu của bản ghi").toBe(VIOLET_8);
    } finally {
      await guest.close();
    }
  } finally {
    const restored = initial.record
      ? await admin(request, "PUT", initial.record.branding)
      : await admin(request, "DELETE");
    expect(restored.ok(), "trả thương hiệu về như lúc đầu").toBeTruthy();
  }
});

test("quản trị xã gọi API thương hiệu nhận 403", async ({ request }) => {
  const response = await request.put("/v1/workflow/branding", {
    headers: { Authorization: `Bearer ${await token(request, "admin.b")}` },
    data: { name: "Xã khác", short_name: "Xã", color: "blue" },
  });
  expect(response.status()).toBe(403);
});
