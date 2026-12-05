// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Vòng đời cơ sở trên trình duyệt (ADR 0118): quản trị xã Thanh Đông bấm "Thêm cơ sở" trên danh mục, cơ sở mới thuộc
// xã mình và hiện trên bản đồ trụ sở; sửa cơ sở không ai phân công cho mình, chọn "Đã thanh lý" thì cơ sở rời bản đồ
// nhưng vẫn tìm và mở được trong danh mục, còn cơ sở đối chứng đang dùng vẫn ở đó. Cán bộ không có nút "Thêm cơ sở".
// Cần gói đã cài (`make app-install APP=facilities-commune`); bài tự dọn cơ sở thử.

import { type APIRequestContext, expect, type Page, test } from "@playwright/test";
import { dropFacilities, graphql, openMenuItem, signIn, uniqueTitle } from "./support.ts";

const PREFIX = "app_facilities_commune";
const CATALOG = "Cơ sở nhà, đất";
const MAP = "Bản đồ trụ sở";

type Row = { id: string; tenant_id: string; status: string; latitude: number | null };

async function byCode(request: APIRequestContext, code: string): Promise<Row | undefined> {
  const data = await graphql<{ rows: Row[] }>(
    request,
    "admin.a",
    `query($c: String!) { rows: ${PREFIX}_facilities(where: {code: {_eq: $c}}) { id tenant_id status latitude } }`,
    { c: code },
    "tenant_admin",
  );
  return data.rows[0];
}

async function openFacility(page: Page, code: string, name: string) {
  await openMenuItem(page, CATALOG);
  await page.getByRole("textbox", { name: "Tìm" }).fill(code);
  await page.getByRole("button", { name: "Tìm" }).click();
  await page.getByRole("link", { name: code, exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
}

test("quản trị xã thêm cơ sở trên danh mục, thanh lý thì cơ sở rời bản đồ mà vẫn còn trong danh mục", async ({
  browser,
  page,
  request,
}) => {
  test.setTimeout(120_000);
  const { baseURL, locale } = test.info().project.use;
  const code = uniqueTitle("e2e-vong-doi").replaceAll(" ", "-");
  const name = `Trụ sở thử ${code}`;
  // Cơ sở đối chứng đang dùng: lớp đã hiện nó thì lớp đã tải xong, nên "không có cơ sở đã thanh lý" là kết luận thật.
  const control = `Trụ sở đối chứng ${code}`;
  try {
    await graphql(
      request,
      "admin.a",
      `mutation($c: String!, $n: String!) { insert_${PREFIX}_facilities_one(object: {code: $c, name: $n, latitude: 20.45, longitude: 106.385}) { id } }`,
      { c: `${code}-dc`, n: control },
      "tenant_admin",
    );
    await page.goto("/");
    await signIn(page, "admin.a");
    await openMenuItem(page, CATALOG);
    await page.getByRole("link", { name: "Thêm cơ sở" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Thêm cơ sở" })).toBeVisible();
    await page.getByRole("textbox", { name: "Mã", exact: true }).fill(code);
    await page.getByRole("textbox", { name: "Tên cơ sở" }).fill(name);
    await page.getByRole("textbox", { name: "Địa chỉ" }).fill("Thôn 3, xã Thanh Đông");
    // Lựa chọn đầu điền sẵn; bấm lại lựa chọn đang chọn thì ô bị bỏ trống, nên chỉ kiểm giá trị.
    await expect(page.getByRole("combobox", { name: "Tình trạng" })).toHaveValue("Đang sử dụng");
    // Tọa độ trong ranh giới tự vẽ của xã Thanh Đông (map-layers/facilities.yaml).
    await page.getByRole("textbox", { name: "Vĩ độ" }).fill("20.44");
    await page.getByRole("textbox", { name: "Kinh độ" }).fill("106.39");
    await page.getByRole("button", { name: "Thêm", exact: true }).click();
    await expect(page.getByText("Đã thêm cơ sở.")).toBeVisible();
    expect(await byCode(request, code)).toMatchObject({ tenant_id: "xa-a", status: "in_use", latitude: 20.44 });

    await openMenuItem(page, MAP);
    const inUse = page.getByRole("region", { name: "Trụ sở đang dùng", exact: true });
    await expect(inUse.getByRole("row", { name })).toBeVisible();

    // Không ai được phân công cơ sở mới, quản trị xã vẫn sửa được (biểu mẫu chạy bằng vai trò tenant_admin).
    await openFacility(page, code, name);
    await page.getByRole("button", { name: "Sửa", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "Sửa cơ sở" });
    await dialog.getByRole("combobox", { name: "Tình trạng" }).click();
    await page.getByRole("option", { name: "Đã thanh lý" }).click();
    await dialog.getByRole("button", { name: "Lưu" }).click();
    await expect(page.getByText("Đã lưu cơ sở.")).toBeVisible();
    await expect(page.getByRole("definition").getByText("Đã thanh lý")).toBeVisible();
    expect((await byCode(request, code))?.status).toBe("disposed");

    await openMenuItem(page, MAP);
    await expect(page.getByRole("heading", { level: 1, name: MAP })).toBeVisible();
    await expect(
      page.getByRole("region", { name: "Trụ sở đang dùng", exact: true }).getByRole("row", { name: control }),
    ).toBeVisible();
    await expect(page.getByText(name)).toHaveCount(0);
    // Vẫn tìm và mở được trong danh mục, kèm tình trạng đã thanh lý.
    await openFacility(page, code, name);

    // Cán bộ (vai trò user) không có nút thêm cơ sở.
    const context = await browser.newContext({ baseURL, locale });
    try {
      const clerk = await context.newPage();
      await clerk.goto("/");
      await signIn(clerk, "user.a");
      await openMenuItem(clerk, CATALOG);
      await expect(clerk.getByRole("heading", { level: 1, name: CATALOG })).toBeVisible();
      await expect(clerk.getByRole("table")).toBeVisible();
      await expect(clerk.getByRole("link", { name: "Thêm cơ sở" })).toHaveCount(0);
    } finally {
      await context.close();
    }
  } finally {
    const rows = await Promise.all([code, `${code}-dc`].map((c) => byCode(request, c).catch(() => undefined)));
    await dropFacilities(...rows.map((row) => row?.id)).catch((error) =>
      console.warn(`Dọn cơ sở thử chưa xong: ${error}`),
    );
  }
});
