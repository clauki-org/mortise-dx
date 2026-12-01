// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Mẫu báo cáo của gói cơ sở vật chất xã trên trình duyệt (ADR 0103): cán bộ xã Thanh Đông mở "Báo cáo rà soát diện
// tích", bản xem trước có đúng số diện tích đang dùng và phần vượt mà Hasura trả cho chính tài khoản đó, viết kiểu
// Việt Nam, bảng có đúng cơ sở đang dùng mà tài khoản đó đọc được, số văn bản gõ vào hiện ngay; bấm "Tải PDF" thì
// trình duyệt tải về một tệp PDF không rỗng. Cán bộ xã Thanh Tây mở cùng mẫu chỉ thấy số của xã Thanh Tây. Không có vi
// phạm Content-Security-Policy (phông của PDF tải cùng origin). Cần gói đã cài; bài tự thêm một phòng có diện tích lẻ
// ở xã Thanh Tây để số của hai xã khác nhau, và tự dọn, nên không cần `make seed-demo`. Với dữ liệu demo, xã Thanh Đông
// thấy 1.000 m² đang dùng, vượt 420 m².

import { readFile } from "node:fs/promises";
import { type APIRequestContext, type Browser, expect, type TestInfo, test } from "@playwright/test";
import { graphql, openMenuItem, signIn, uniqueTitle } from "./support.ts";

const PREFIX = "app_facilities_commune";
const MENU = "Báo cáo rà soát diện tích";
const TITLE = "Báo cáo rà soát diện tích nhà làm việc";
const ADMIN = "tenant_admin";

type Summary = { allowed_m2: number; in_use_m2: number; excess_m2: number };
const vi = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 3 });
const number = (value: unknown) => vi.format(Number(value));

async function summary(request: APIRequestContext, username: string): Promise<Summary> {
  const data = await graphql<{ rows: Summary[] }>(
    request,
    username,
    `{ rows: ${PREFIX}_area_summary { allowed_m2 in_use_m2 excess_m2 } }`,
  );
  expect(data.rows, `area_summary của ${username}`).toHaveLength(1);
  return data.rows[0] as Summary;
}

/** Mã cơ sở đang dùng mà tài khoản đọc được với vai trò user: đúng các dòng bảng của mẫu phải có. */
async function facilityCodes(request: APIRequestContext, username: string): Promise<string[]> {
  const data = await graphql<{ rows: { code: string }[] }>(
    request,
    username,
    `{ rows: ${PREFIX}_facilities(where: {status: {_eq: "in_use"}}, order_by: {code: asc}) { code } }`,
  );
  return data.rows.map((row) => row.code);
}

async function open(browser: Browser, testInfo: TestInfo, username: string) {
  const { baseURL, locale } = testInfo.project.use;
  const context = await browser.newContext({ baseURL, locale, acceptDownloads: true });
  const page = await context.newPage();
  const violations: string[] = [];
  page.on("console", (message) => {
    if (/Content Security Policy|Refused to/i.test(message.text())) violations.push(message.text());
  });
  await page.goto("/");
  await signIn(page, username);
  await openMenuItem(page, MENU);
  await expect(page.getByRole("heading", { level: 1, name: TITLE })).toBeVisible();
  return { context, page, violations, preview: page.getByRole("region", { name: "Bản xem trước" }) };
}

const sentence = (numbers: Summary) =>
  `Tổng diện tích đang sử dụng là ${number(numbers.in_use_m2)} m², vượt định mức ${number(numbers.excess_m2)} m².`;

test("bản xem trước có đúng số của xã người xuất, PDF tải về được; xã Thanh Tây không thấy số của xã Thanh Đông", async ({
  browser,
  request,
}, testInfo) => {
  test.slow();
  const code = uniqueTitle("e2e").replaceAll(" ", "-");
  const contexts: { close: () => Promise<void> }[] = [];
  let facilityId: string | undefined;
  let buildingId: string | undefined;
  let passed = false;
  try {
    // Một phòng có diện tích lẻ ở xã Thanh Tây: số đang dùng của hai xã chắc chắn khác nhau, kể cả trên lõi chưa nạp
    // dữ liệu demo.
    const created = await graphql<{ row: { id: string } }>(
      request,
      "admin.b",
      `mutation($code: String!) { row: insert_${PREFIX}_facilities_one(object: {code: $code, name: $code}) { id } }`,
      { code },
      ADMIN,
    );
    facilityId = created.row.id;
    const building = await graphql<{ row: { id: string } }>(
      request,
      "admin.b",
      `mutation($f: uuid!) { row: insert_${PREFIX}_buildings_one(object: {facility_id: $f, code: "T1", name: "Tòa"}) { id } }`,
      { f: facilityId },
      ADMIN,
    );
    buildingId = building.row.id;
    await graphql(
      request,
      "admin.b",
      `mutation($b: uuid!) { insert_${PREFIX}_rooms_one(object: {building_id: $b, code: "P1", name: "Phòng",
        area_type: "working", clear_area_m2: 12.34}) { id } }`,
      { b: buildingId },
      ADMIN,
    );

    const numbersA = await summary(request, "user.a");
    const numbersB = await summary(request, "user.b");
    expect(number(numbersA.in_use_m2), "số đang dùng của hai xã khác nhau").not.toBe(number(numbersB.in_use_m2));

    const commune = await open(browser, testInfo, "user.a");
    contexts.push(commune.context);
    await expect(commune.preview).toContainText(sentence(numbersA));
    await expect(commune.preview).toContainText(`${number(numbersA.allowed_m2)} m²`);
    await expect(commune.preview).toContainText("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM");
    for (const facility of await facilityCodes(request, "user.a")) {
      await expect(commune.preview.getByRole("cell", { name: facility, exact: true })).toBeVisible();
    }
    await commune.page.getByLabel("Số văn bản").fill("12");
    await expect(commune.preview).toContainText("Số: 12/BC-UBND");

    const downloading = commune.page.waitForEvent("download");
    await commune.page.getByRole("button", { name: "Tải PDF" }).click();
    const download = await downloading;
    expect(download.suggestedFilename()).toMatch(/^bao-cao-ra-soat-dien-tich-\d{4}-\d{2}-\d{2}\.pdf$/);
    const file = await readFile((await download.path()) as string);
    expect(file.length, "PDF không rỗng").toBeGreaterThan(1000);
    expect(file.subarray(0, 5).toString("latin1")).toBe("%PDF-");
    expect(commune.violations, "vi phạm CSP").toEqual([]);

    const other = await open(browser, testInfo, "user.b");
    contexts.push(other.context);
    await expect(other.preview).toContainText(sentence(numbersB));
    await expect(other.preview).not.toContainText(`sử dụng là ${number(numbersA.in_use_m2)} m²`);
    expect(other.violations, "vi phạm CSP").toEqual([]);
    passed = true;
  } finally {
    for (const context of contexts) await context.close();
    const problems: string[] = [];
    const steps: [string, string, string | undefined][] = [
      ["rooms", `delete_${PREFIX}_rooms(where: {building_id: {_eq: $id}}) { affected_rows }`, buildingId],
      ["buildings", `delete_${PREFIX}_buildings_by_pk(id: $id) { id }`, buildingId],
      ["facilities", `delete_${PREFIX}_facilities_by_pk(id: $id) { id }`, facilityId],
    ];
    for (const [table, mutation, id] of steps) {
      if (!id) continue;
      try {
        await graphql(request, "admin.b", `mutation($id: uuid!) { ${mutation} }`, { id }, ADMIN);
      } catch (error) {
        problems.push(`xóa ${table} ${id}: ${error instanceof Error ? error.message : String(error)}`);
      }
    }
    // Bài đã hỏng thì lỗi gốc là lỗi cần đọc: ném lỗi dọn ở đây sẽ thay mất nó, nên chỉ in ra.
    if (passed) expect(problems, "dọn dữ liệu kiểm thử").toEqual([]);
    else if (problems.length > 0) console.warn(`Dọn dữ liệu kiểm thử chưa xong:\n${problems.join("\n")}`);
  }
});
