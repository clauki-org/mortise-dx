// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Kho dữ liệu" (ADR 0095). Không dựa vào dữ liệu đã lưu trữ sau seed: bài tự ghi một lần đo của một thiết bị
// riêng cho xa-a vào Scorpio (cổng của máy chủ, như make smoke), rồi chạy một lần kho lạnh chỉ cho số đo
// (`cold-archive run`, cùng lệnh với make cold-run; nhật ký và dữ liệu đã đóng để 36500 ngày nên không chuyển gì khác,
// nhật ký nóng mà bài khác đọc vẫn nguyên). lake-api chỉ có đường đọc, nên lần chạy này gọi lệnh trên máy như otp() của
// support.ts. Tệp kho lạnh chỉ thêm, không xóa được; bài chỉ xóa thiết bị khỏi Scorpio ở cuối.

import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { type APIRequestContext, expect, test } from "@playwright/test";
import { openMenuItem, signIn, token } from "./support.ts";

const repoRoot = fileURLToPath(new URL("../../..", import.meta.url));
const scorpio = `http://127.0.0.1:${process.env.SCORPIO_PORT || "9090"}/ngsi-ld/v1`;
const device = `urn:ngsi-ld:Device:e2e-lake-${Date.now().toString(36)}`;
type Rows = { rows: { tenant_id: string; entity_id?: string; key?: string; row_ok?: boolean }[] };

const day = (offset: number) => new Date(Date.now() + offset * 86_400_000).toISOString().slice(0, 10);
const span = `from=${day(-2)}&to=${day(2)}`;

async function lake(request: APIRequestContext, username: string, path: string) {
  const response = await request.get(`/v1/lake/${path}`, {
    headers: { Authorization: `Bearer ${await token(request, username)}` },
  });
  return { status: response.status(), body: (await response.json()) as Rows };
}

async function historyCount(request: APIRequestContext): Promise<number> {
  const response = await request.get(`${scorpio}/temporal/entities/${device}?attrs=humidity&lastN=10`, {
    headers: { "NGSILD-Tenant": "xa-a", Accept: "application/json" },
  });
  if (!response.ok()) return 0;
  const humidity = (await response.json()).humidity;
  return humidity ? [humidity].flat().length : 0;
}

test.describe.configure({ mode: "serial" });

test.beforeAll(async ({ request }, testInfo) => {
  testInfo.setTimeout(240_000);
  // Lùi 70 giây: lần chạy kho lạnh xuất tới một phút trước lúc chạy (ADR 0087), và một lần chạy ngay trước bài (smoke,
  // lần thử lại) đã đặt mốc ở đó; lùi xa hơn mốc thì lần đo không vào tệp nào.
  const observedAt = new Date(Date.now() - 70_000).toISOString().replace(/\.\d+Z$/, "Z");
  const written = await request.post(`${scorpio}/entityOperations/upsert`, {
    headers: { "NGSILD-Tenant": "xa-a", "Content-Type": "application/json" },
    data: [{ id: device, type: "Device", humidity: { type: "Property", value: 77, observedAt } }],
  });
  expect(written.ok(), await written.text()).toBeTruthy();
  // Scorpio ghi lịch sử sau lệnh ghi vài giây (ADR 0087): chờ lần đo vào lịch sử rồi mới xuất.
  await expect.poll(() => historyCount(request), { timeout: 20_000 }).toBeGreaterThan(0);
  execFileSync(
    "scripts/compose.sh",
    ["run", "tools", "cold-archive", "run", "--audit-days", "36500", "--closed-days", "36500", "--readings-days", "0"],
    // stdout bỏ đi (log dựng image, báo cáo JSON); stderr giữ để lần chạy lỗi cho biết vì sao.
    { cwd: repoRoot, stdio: ["ignore", "ignore", "inherit"], timeout: 200_000 },
  );
});

test.afterAll(async ({ request }) => {
  await request.delete(`${scorpio}/entities/${device}`, { headers: { "NGSILD-Tenant": "xa-a" } });
});

test("mỗi người chỉ đọc số tổng hợp trong phạm vi của mình", async ({ request }) => {
  const own = await lake(request, "user.a", `aggregates/readings_daily?${span}`);
  expect(own.status).toBe(200);
  expect(new Set(own.body.rows.map((row) => row.tenant_id))).toEqual(new Set(["xa-a"]));
  expect(own.body.rows.some((row) => row.entity_id === device)).toBe(true);

  const children = await lake(request, "leader.tinh", `aggregates/readings_daily?scope=children&${span}`);
  expect(children.body.rows.filter((row) => row.entity_id === device).map((row) => row.tenant_id)).toEqual(["xa-a"]);

  // Đối chứng: số của thiết bị có thật (user.a vừa đọc được), user.b không thấy, nên không thấy là do quyền.
  const other = await lake(request, "user.b", `aggregates/readings_daily?${span}`);
  expect(other.body.rows.filter((row) => row.tenant_id !== "xa-b")).toEqual([]);
  expect((await lake(request, "user.b", "aggregates/readings_daily?scope=children")).status).toBe(403);
  expect((await lake(request, "user.a", "archive/rows?source=readings")).status).toBe(403);
});

test("quản trị xã xem bảng tổng hợp và dòng gốc đã lưu trữ có kiểm băm", async ({ page, request }) => {
  const raw = await lake(request, "admin.a", "archive/rows?source=readings&size=100");
  expect(raw.body.rows.filter((row) => row.key?.startsWith(device)).map((row) => row.row_ok)).toEqual([true]);

  await page.goto("/");
  await signIn(page, "admin.a");
  await openMenuItem(page, "Kho dữ liệu");
  await expect(page).toHaveURL(/\/lake$/);
  await expect(page.getByRole("heading", { level: 1, name: "Kho dữ liệu" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Dòng của bảng tổng hợp" }).getByText(device)).toBeVisible();

  const archived = page.getByRole("region", { name: "Dòng gốc đã lưu trữ" });
  await expect(archived.getByRole("row").nth(1)).toBeVisible();
  await expect(archived.getByText("Không khớp")).toHaveCount(0);
  const files = page.getByRole("region", { name: "Tệp trong kho lạnh" });
  await files.getByRole("button", { name: "Kiểm tệp" }).first().click();
  await expect(files.getByRole("status").first()).toHaveText("Khớp");
});

test("cán bộ thấy bảng tổng hợp nhưng không thấy dòng gốc", async ({ page }) => {
  await page.goto("/");
  await signIn(page, "user.a");
  await openMenuItem(page, "Kho dữ liệu");
  await expect(page.getByRole("heading", { level: 2, name: "Bảng tổng hợp" })).toBeVisible();
  await expect(page.getByRole("heading", { level: 2, name: "Dữ liệu gốc đã lưu trữ" })).toHaveCount(0);
});
