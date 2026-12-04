// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Số đo của cảm biến trên trang chi tiết phòng (#90, ADR 0105): gói xã khai detail.device ở cấp phòng, dữ liệu demo
// gắn kho lưu trữ K01 của xã Thanh Đông với archive-01 và phòng P101 với room-101. Bộ giả lập gửi một số độ ẩm riêng
// của bài cho archive-01 của xã A và một số khác cho archive-01 cùng tên của xã B: trang K01 của xã A phải hiện số của
// xã A, không hiện số của xã B; trang P101 hiện số đo có người trong phòng của room-101. Một phòng của xã B ghi mã
// server-room-01, thiết bị chỉ xã A có: trang đó báo chưa có số đo, không lộ số của xã A. Phòng không ghi mã cảm biến thì
// không có khối. Cần gói facilities-commune và dữ liệu demo (make seed-demo); `make simulate` đang chạy thì ghi đè số
// đo của bài, nên tắt nó trước.

import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { type APIRequestContext, expect, type Page, test } from "@playwright/test";
import { graphql, openMenuItem, signIn, token } from "./support.ts";

const repoRoot = fileURLToPath(new URL("../../..", import.meta.url));
const vi = new Intl.NumberFormat("vi-VN");
const ROOMS = "app_facilities_commune_rooms";
const BLOCK = "Số đo cảm biến";

// Số lẻ ngẫu nhiên, khác số bộ giả lập tự sinh và khác lần chạy trước, để bài chỉ qua khi chính lượt gửi này tới trang.
const marker = (low: number) => low + Math.floor(Math.random() * 20) + 0.25;
const OURS = marker(10);
const THEIRS = marker(50);
// Số của server-room-01, thiết bị chỉ xã A có; trang phòng của xã B ghi mã này không được hiện số đó.
const ONLY_A = marker(70);

function simulate() {
  execFileSync(
    "scripts/compose.sh",
    [
      "run",
      "simulator",
      "simulator",
      "--once",
      "--set",
      `xa-a/archive-01:humidity=${OURS}`,
      "--set",
      `xa-b/archive-01:humidity=${THEIRS}`,
      "--set",
      `xa-a/server-room-01:temperature=${ONLY_A}`,
    ],
    { cwd: repoRoot, stdio: "ignore" },
  );
}

async function reading(request: APIRequestContext, username: string, device: string, name: string): Promise<unknown> {
  const response = await request.get(`/v1/context/entities/${encodeURIComponent(`urn:ngsi-ld:Device:${device}`)}`, {
    headers: { Authorization: `Bearer ${await token(request, username)}` },
  });
  expect(response.ok(), `đọc ${device} của ${username}`).toBeTruthy();
  const entity: Record<string, { value?: unknown } | undefined> = await response.json();
  return entity[name]?.value;
}

/** Mở một phòng từ danh mục cơ sở: cơ sở → tòa → phòng, như cán bộ bấm. */
async function openRoom(page: Page, facility: string, building: string, room: string, name: string) {
  await openMenuItem(page, "Cơ sở nhà, đất");
  await page.getByRole("textbox", { name: "Tìm" }).fill(facility);
  await page.getByRole("button", { name: "Tìm" }).click();
  await page.getByRole("link", { name: facility, exact: true }).click();
  await page.getByRole("link", { name: building, exact: true }).click();
  await page.getByRole("link", { name: room, exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
}

const block = (page: Page) => page.getByRole("region", { name: BLOCK, exact: true });

/** id của một phòng theo mã cơ sở, mã tòa, mã phòng, đọc bằng quản trị xã. */
async function roomId(
  request: APIRequestContext,
  admin: string,
  facility: string,
  building: string,
  room: string,
): Promise<string> {
  const data = await graphql<{ rows: { id: string }[] }>(
    request,
    admin,
    `query($f: String!, $b: String!, $r: String!) { rows: ${ROOMS}(where: {code: {_eq: $r},
      building: {code: {_eq: $b}, facility: {code: {_eq: $f}}}}) { id } }`,
    { f: facility, b: building, r: room },
    "tenant_admin",
  );
  expect(data.rows, `phòng ${facility}/${building}/${room}`).toHaveLength(1);
  return data.rows[0]?.id ?? "";
}

async function setDevice(request: APIRequestContext, admin: string, id: string, device: string | null) {
  await graphql(
    request,
    admin,
    `mutation($id: uuid!, $d: String) { update_${ROOMS}_by_pk(pk_columns: {id: $id}, _set: {device: $d}) { id } }`,
    { id, d: device },
    "tenant_admin",
  );
}

test("trang phòng hiện số đo cảm biến của đúng xã; phòng không gắn cảm biến không có khối", async ({
  page,
  request,
}) => {
  simulate();
  // iot-bridge ghi vào Scorpio sau khi nhận tin: chờ context-api trả đúng số của lượt gửi rồi mới mở trang.
  await expect.poll(() => reading(request, "user.a", "archive-01", "humidity"), { timeout: 30_000 }).toBe(OURS);
  await expect.poll(() => reading(request, "user.b", "archive-01", "humidity"), { timeout: 30_000 }).toBe(THEIRS);

  await page.goto("/");
  await signIn(page, "user.a");
  await openRoom(page, "TS-A1", "NPT", "K01", "Kho lưu trữ");
  const readings = block(page).getByRole("row").filter({ hasText: "humidity" });
  await expect(readings).toContainText(vi.format(OURS));
  await expect(block(page)).not.toContainText(vi.format(THEIRS));

  await page.goBack();
  await page.goBack();
  await page.getByRole("link", { name: "NLV", exact: true }).click();
  // Phòng 101 gắn room-101, cảm biến có người trong phòng: số đo đúng sai hiện thành Có, Không.
  await page.getByRole("link", { name: "P101", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Phòng làm việc 101" })).toBeVisible();
  // Nhãn "Có người" đã chứa chữ "Có", nên kiểm riêng ô giá trị (cột thứ ba).
  const occupied = block(page).getByRole("row").filter({ hasText: "Có người" });
  await expect(occupied.getByRole("cell").nth(2)).toHaveText(/^(Có|Không)$/);

  await page.goBack();
  await page.getByRole("link", { name: "P102", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Phòng làm việc 102" })).toBeVisible();
  await expect(block(page)).toHaveCount(0);
});

test("phòng của xã B ghi mã cảm biến chỉ xã A có thì trang báo chưa có số đo, không lộ số của xã A", async ({
  page,
  request,
}) => {
  const id = await roomId(request, "admin.b", "TS-B1", "NLV", "P103");
  simulate();
  await expect
    .poll(() => reading(request, "user.a", "server-room-01", "temperature"), { timeout: 30_000 })
    .toBe(ONLY_A);
  await setDevice(request, "admin.b", id, "server-room-01");
  try {
    await page.goto("/");
    await signIn(page, "user.b");
    await openRoom(page, "TS-B1", "NLV", "P103", "Phòng làm việc 103");
    await expect(block(page)).toContainText("Cảm biến của phòng chưa gửi số đo nào về hệ thống.");
    await expect(block(page)).not.toContainText(vi.format(ONLY_A));
    await expect(block(page).getByRole("table")).toHaveCount(0);
  } finally {
    await setDevice(request, "admin.b", id, null);
  }
});
