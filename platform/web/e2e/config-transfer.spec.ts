// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Xuất, nhập cấu hình giao diện của org trên trang "Ứng dụng" (ADR 0075), qua gói cơ sở vật chất xã. Quản trị tỉnh
// (tenant gốc tinh-mau) xuất cấu hình rồi nhập lại chính tệp đó: trang báo "Không có thay đổi" và không dòng nào của
// ba bảng đổi, kể cả giờ sửa. Tệp của tenant khác (dmt) có một dòng CSDL từ chối giữa hai dòng đúng: trang báo đúng
// dòng đó kèm lời của CSDL, dòng trước đã ghi, dòng sau không. Phần chỉnh do bài thêm được xóa qua API kể cả khi bài
// hỏng giữa chừng, vì edit-mode.spec.ts đọc nhãn cột của danh mục này. Bài không ghi trạng thái gói: dòng của
// platform.app_states không xóa được. Cần gói đã cài (`make app-install APP=facilities-commune`).

import { readFile } from "node:fs/promises";
import { expect, type Page, test } from "@playwright/test";
import { graphql, openMenuItem, signIn } from "./support.ts";

const ADMIN = "admin.tinh";
const APP = "facilities-commune";
const ITEM = "facilities";
const TARGETS = ["address", "no_such_field", "code"];

const ROWS = `{
  platform_config_overrides(order_by: [{ app: asc }, { item: asc }, { kind: asc }, { target: asc }]) {
    app item kind target value updated_at
  }
  platform_custom_fields(order_by: [{ source: asc }, { code: asc }]) { source code label updated_at }
  platform_app_states(order_by: { app: asc }) { app enabled updated_at }
}`;
const SET = `mutation($target: String!, $value: jsonb!) { insert_platform_config_overrides_one(
  object: { app: "${APP}", item: "${ITEM}", kind: "label", target: $target, value: $value }) { target } }`;
const UNSET = `mutation($targets: [String!]!) { delete_platform_config_overrides(where: {
  app: { _eq: "${APP}" }, item: { _eq: "${ITEM}" }, kind: { _eq: "label" }, target: { _in: $targets } }) { affected_rows } }`;

type Rows = { platform_config_overrides: { target: string; app: string; item: string; kind: string }[] };

const rows = (request: Parameters<typeof graphql>[0]) => graphql<Rows>(request, ADMIN, ROWS, {}, "tenant_admin");
const labelsOf = (all: Rows) =>
  all.platform_config_overrides
    .filter((row) => row.app === APP && row.item === ITEM && row.kind === "label")
    .map((row) => row.target);

async function openApps(page: Page) {
  await page.goto("/");
  await signIn(page, ADMIN);
  await openMenuItem(page, "Ứng dụng");
  await expect(page.getByRole("heading", { level: 1, name: "Ứng dụng" })).toBeVisible();
}

async function importFile(page: Page, name: string, text: string) {
  const chooser = page.waitForEvent("filechooser");
  await page.getByRole("button", { name: "Nhập cấu hình" }).click();
  await (await chooser).setFiles({ name, mimeType: "application/yaml", buffer: Buffer.from(text, "utf8") });
  return page.getByRole("dialog", { name: "Nhập cấu hình" });
}

test.beforeEach(async ({ request }) => {
  const taken = labelsOf(await rows(request)).filter((target) => TARGETS.includes(target));
  expect(taken, "bài cần các cột này chưa có phần chỉnh nhãn; xóa bằng Về mặc định").toEqual([]);
});

test.afterEach(async ({ request }) => {
  await graphql(request, ADMIN, UNSET, { targets: TARGETS }, "tenant_admin");
});

test("xuất rồi nhập lại cùng tệp trên cùng bản cài thì không có thay đổi và không dòng nào đổi", async ({
  page,
  request,
}) => {
  // Một dòng của chính bài, để tệp xuất không rỗng dù org chưa chỉnh gì.
  await graphql(request, ADMIN, SET, { target: "address", value: "Địa chỉ xuất thử" }, "tenant_admin");
  const before = await rows(request);
  await openApps(page);

  const downloading = page.waitForEvent("download");
  await page.getByRole("button", { name: "Xuất cấu hình" }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toBe("cau-hinh-tinh-mau.yaml");
  const text = await readFile((await download.path()) as string, "utf8");
  expect(text).toContain("overrides:\n  tinh-mau:\n");
  expect(text).toContain("value: Địa chỉ xuất thử");

  const dialog = await importFile(page, "cau-hinh-tinh-mau.yaml", text);
  await expect(dialog.getByText("Không có thay đổi")).toBeVisible();
  await expect(dialog.getByRole("button", { name: "Áp dụng" })).toBeDisabled();
  expect(await rows(request), "ba bảng giữ nguyên từng dòng, kể cả giờ sửa").toEqual(before);
});

test("tệp có một dòng sai thì báo đúng dòng đó, dòng trước đã ghi, không ghi dòng nào sau nó", async ({
  page,
  request,
}) => {
  const [good, bad, after] = TARGETS;
  const text = `overrides:
  dmt:
    - { app: ${APP}, item: ${ITEM}, kind: label, target: ${good}, value: Địa chỉ nhập thử }
    - { app: ${APP}, item: ${ITEM}, kind: label, target: ${bad}, value: Không có cột này }
    - { app: ${APP}, item: ${ITEM}, kind: label, target: ${after}, value: Mã nhập thử }
`;
  await openApps(page);
  const dialog = await importFile(page, "cau-hinh-dmt.yaml", text);
  await expect(dialog.getByText("Tệp của dmt")).toBeVisible();
  await expect(dialog.getByRole("heading", { name: "Sẽ ghi (3)" })).toBeVisible();
  await dialog.getByRole("button", { name: "Áp dụng" }).click();

  const alert = dialog.getByRole("alert").filter({ hasText: "Dừng ở một dòng bị từ chối" });
  await expect(alert).toBeVisible();
  await expect(alert).toContainText("Dòng 4 (overrides.dmt[1])");
  await expect(alert).toContainText(`"${bad}" không phải trường, cột hay khối`);
  await expect(alert).toContainText("Đã ghi 1 dòng trước dòng này");
  expect(labelsOf(await rows(request)).filter((target) => TARGETS.includes(target))).toEqual([good]);
});
