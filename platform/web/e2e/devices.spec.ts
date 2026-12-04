// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình "Thiết bị" trên trình duyệt (ADR 0105): bộ giả lập gửi một lượt qua MQTT với hai số đo riêng của bài này,
// một cho thiết bị của xã A, một cho thiết bị cùng tên của xã B. Cán bộ xã A mở "Thiết bị" từ menu, thấy đúng các cặp
// thiết bị, số đo mà context-api trả cho chính tài khoản đó, thấy số của xã A, không thấy số của xã B; cán bộ xã B
// ngược lại. Không có vi phạm Content-Security-Policy. Cần lõi đã `make seed` (tài khoản thiết bị); `make simulate`
// đang chạy thì ghi đè số đo của bài trong vòng 5 giây, nên tắt nó trước khi chạy bài.

import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { type APIRequestContext, type Browser, expect, type Page, type TestInfo, test } from "@playwright/test";
import { openMenuItem, signIn, token } from "./support.ts";

const repoRoot = fileURLToPath(new URL("../../..", import.meta.url));
const vi = new Intl.NumberFormat("vi-VN");

type Entity = { id: string } & Record<string, unknown>;

// Số lẻ ngẫu nhiên, khác số đo mà bộ giả lập tự sinh và khác lần chạy trước, để bài chỉ qua khi chính lượt gửi này
// tới màn hình.
const marker = (low: number, span: number) => low + Math.floor(Math.random() * span) + 0.25;
// Thiết bị chỉ xã A có (devices/simulator/devices.yaml): màn hình của xã B không được có dòng nào của nó.
const OURS = { tenant: "xa-a", device: "server-room-01", reading: "temperature", value: marker(100, 900) };
// Cùng tên thiết bị với một thiết bị của xã A (archive-01): màn hình phải tách theo tenant, không theo tên.
const THEIRS = { tenant: "xa-b", device: "archive-01", reading: "humidity", value: marker(10, 80) };

function simulate() {
  execFileSync(
    "scripts/compose.sh",
    [
      "run",
      "simulator",
      "simulator",
      "--once",
      "--set",
      `${OURS.tenant}/${OURS.device}:${OURS.reading}=${OURS.value}`,
      "--set",
      `${THEIRS.tenant}/${THEIRS.device}:${THEIRS.reading}=${THEIRS.value}`,
    ],
    { cwd: repoRoot, stdio: "ignore" },
  );
}

async function entities(request: APIRequestContext, username: string): Promise<Entity[]> {
  const response = await request.get("/v1/context/entities?type=Device&limit=201", {
    headers: { Authorization: `Bearer ${await token(request, username)}` },
  });
  expect(response.ok(), `đọc thiết bị của ${username}`).toBeTruthy();
  return response.json();
}

function readingOf(list: Entity[], device: string, reading: string): unknown {
  const entity = list.find((candidate) => candidate.id === `urn:ngsi-ld:Device:${device}`);
  return (entity?.[reading] as { value?: unknown } | undefined)?.value;
}

// Nhãn màn hình phải hiện cho tên số đo bộ giả lập gửi; viết lại ở đây thay vì đọc từ src/quantities.ts để bài kiểm
// bắt được cả khi bảng nhãn bị sửa sai. Tên lạ hiện nguyên.
const LABELS: Record<string, string> = {
  temperature: "Nhiệt độ",
  humidity: "Độ ẩm",
  energy: "Điện năng",
  power: "Công suất",
  occupied: "Có người",
};
const label = (name: string) => LABELS[name] ?? name;

/** Giá trị như màn hình hiện: số kiểu Việt Nam, `%` viết liền, đơn vị khác cách một dấu cách. */
const shown = (value: number, name: string) =>
  name === "humidity" ? `${vi.format(value)}%` : name === "temperature" ? `${vi.format(value)} °C` : vi.format(value);

/** Cặp "thiết bị / số đo" của mọi số đo mà context-api trả, như các dòng màn hình phải có. */
const pairsOf = (list: Entity[]) =>
  list
    .flatMap((entity) =>
      Object.entries(entity)
        .filter(([, property]) => typeof property === "object" && property !== null && "value" in property)
        .map(([name]) => `${entity.id.replace(/^urn:ngsi-ld:Device:/, "")} / ${label(name)}`),
    )
    .sort();

async function open(browser: Browser, testInfo: TestInfo, username: string) {
  const { baseURL, locale } = testInfo.project.use;
  const context = await browser.newContext({ baseURL, locale });
  const page = await context.newPage();
  const violations: string[] = [];
  page.on("console", (message) => {
    if (/Content Security Policy|Refused to/i.test(message.text())) violations.push(message.text());
  });
  await page.goto("/");
  await signIn(page, username);
  await openMenuItem(page, "Số đo thiết bị");
  await expect(page.getByRole("heading", { level: 1, name: "Số đo thiết bị" })).toBeVisible();
  return { context, page, violations };
}

// TableScroll đặt tên cho vùng cuộn bao bảng, không cho chính bảng.
const table = (page: Page) => page.getByRole("region", { name: "Thiết bị", exact: true }).getByRole("table");

/** Cặp "thiết bị / số đo" của từng dòng trong bảng, theo hai ô đầu. */
async function rowPairs(page: Page): Promise<string[]> {
  const rows = table(page).locator("tbody tr");
  await rows.first().waitFor();
  const pairs = await rows.evaluateAll((all) =>
    all.map((row) => [...row.querySelectorAll("td")].slice(0, 2).map((cell) => cell.textContent?.trim() ?? "")),
  );
  return pairs.map(([device, reading]) => `${device} / ${reading}`).sort();
}

const row = (page: Page, device: string, reading: string) =>
  table(page)
    .getByRole("row")
    .filter({ has: page.getByRole("cell", { name: device, exact: true }) })
    .filter({ has: page.getByRole("cell", { name: label(reading), exact: true }) });

test("mỗi đơn vị thấy số đo bộ giả lập gửi cho thiết bị của mình, không thấy của đơn vị khác", async ({
  browser,
  request,
}, testInfo) => {
  simulate();
  // iot-bridge ghi vào Scorpio sau khi nhận tin: chờ context-api trả đúng số của lượt gửi rồi mới mở trang.
  await expect
    .poll(async () => readingOf(await entities(request, "user.a"), OURS.device, OURS.reading), { timeout: 30_000 })
    .toBe(OURS.value);
  await expect
    .poll(async () => readingOf(await entities(request, "user.b"), THEIRS.device, THEIRS.reading), { timeout: 30_000 })
    .toBe(THEIRS.value);

  const pages = [];
  try {
    const commune = await open(browser, testInfo, "user.a");
    pages.push(commune.context);
    await expect(row(commune.page, OURS.device, OURS.reading)).toContainText(shown(OURS.value, OURS.reading));
    expect(await rowPairs(commune.page)).toEqual(pairsOf(await entities(request, "user.a")));
    await expect(
      commune.page.getByRole("cell", { name: shown(THEIRS.value, THEIRS.reading), exact: true }),
    ).toHaveCount(0);
    expect(commune.violations).toEqual([]);

    const other = await open(browser, testInfo, "user.b");
    pages.push(other.context);
    await expect(row(other.page, THEIRS.device, THEIRS.reading)).toContainText(shown(THEIRS.value, THEIRS.reading));
    expect(await rowPairs(other.page)).toEqual(pairsOf(await entities(request, "user.b")));
    await expect(other.page.getByRole("cell", { name: OURS.device, exact: true })).toHaveCount(0);
    await expect(other.page.getByRole("cell", { name: shown(OURS.value, OURS.reading), exact: true })).toHaveCount(0);
    expect(other.violations).toEqual([]);
  } finally {
    await Promise.all(pages.map((context) => context.close()));
  }
});
