// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Nguồn dữ liệu của con số trên trình duyệt (ADR 0081): cán bộ xã Thanh Đông mở "Nguồn dữ liệu" của khối diện tích
// trên bảng điều hành bằng bàn phím và thấy view tính số, các quan hệ nó đọc mà Hasura trả cho chính tài khoản đó, bảng
// gốc mang nhãn của danh mục (cơ sở, tòa nhà, phòng) và bảng không có trong danh mục mang tên kỹ thuật (staffing). Ở cỡ
// điện thoại cây không làm trang cuộn ngang. Cần gói đã cài (`make app-install APP=facilities-commune`); chỉ đọc.

import { expect, test } from "@playwright/test";
import { graphql, openMenuItem, signIn } from "./support.ts";

const PREFIX = "app_facilities_commune";
const AREA = "Diện tích nhà làm việc của xã";

type Row = { source: string; reads: string[] };

test("mở Nguồn dữ liệu của số diện tích thấy view và các bảng gốc", async ({ page, request }) => {
  const data = await graphql<{ rows: Row[] }>(
    request,
    "user.a",
    `{ rows: platform_relation_lineage(where: { app: { _eq: "facilities-commune" } }) { source reads } }`,
  );
  const summary = data.rows.find((row) => row.source === `${PREFIX}_area_summary`);
  expect(summary, "area_summary trong nguồn dữ liệu của user.a").toBeDefined();
  expect(summary?.reads).toContain(`${PREFIX}_staffing_allowances`);

  await page.goto("/");
  await signIn(page, "user.a");
  await openMenuItem(page, "Bảng điều hành");
  const area = page.getByRole("region", { name: AREA });
  const toggle = area.locator("summary", { hasText: "Nguồn dữ liệu" });
  await toggle.focus();
  await page.keyboard.press("Enter");

  const tree = area.getByRole("list", { name: `Nguồn dữ liệu của ${PREFIX}.area_summary` });
  await expect(tree).toBeVisible();
  await expect(tree.getByText(`${PREFIX}.area_summary`, { exact: true })).toBeVisible();
  // Mỗi quan hệ mà view đọc trực tiếp có mặt, bằng nhãn của danh mục hay bằng tên kỹ thuật.
  for (const source of summary?.reads ?? []) {
    const technical = source.replace(/^(app_facilities_commune|core)_/, "$1.");
    await expect(tree.getByText(technical, { exact: true }).first()).toBeAttached();
  }
  for (const label of ["Cơ sở nhà, đất", "Tòa nhà", "Phòng"]) {
    await expect(tree.getByText(label, { exact: true }).first()).toBeVisible();
  }
  await expect(tree.getByText(`${PREFIX}.staffing`, { exact: true }).first()).toBeVisible();
  await expect(tree.getByText("(bảng gốc)").first()).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  // Thanh bên thu vào bằng hiệu ứng sau khi đổi cỡ; đo ngay lúc đó thì trang còn rộng hơn màn hình một nhịp. Chờ bố
  // cục ổn định thay vì đo một lần.
  await expect
    .poll(() => page.evaluate<number>("document.documentElement.scrollWidth - window.innerWidth"), {
      message: "trang không cuộn ngang ở 390px",
    })
    .toBeLessThanOrEqual(0);
});
