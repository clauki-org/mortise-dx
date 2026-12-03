// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang thiết lập lần đầu /setup trên trình duyệt (ADR 0109). Mọi bản cài: /setup mở mà không chuyển sang đăng nhập,
// bản cài không chờ thiết lập hay đã xong thì trang báo đóng; /v1/graphql không token vẫn 401. Bản cài đang chờ thiết
// lập (`make install PRESET=blank`, chạy riêng bài này: `npx playwright test setup.spec.ts` qua `make e2e`): lấy mã mới
// bằng scripts/setup-code.sh như người vận hành, nhập sai một lần (báo số lượt còn), nhập đúng, đặt tên org, chọn ba
// gói, tạo quản trị; cùng lúc gửi một lần hoàn tất khác qua API, chỉ một lần thành công. Người thắng đăng nhập bằng
// mật khẩu tạm, đặt mật khẩu mới, thấy đúng ba gói; /setup khóa hẳn. Bài làm bản cài khóa vĩnh viễn nên chỉ chạy được
// một lần trên mỗi bản cài trắng.

import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";
import { appList, appSwitcher } from "./support.ts";

const repoRoot = fileURLToPath(new URL("../../..", import.meta.url));
const ORG = "Công ty Điện lạnh Bắc Hà";
const CHOSEN = ["Kho", "Vận hành hiện trường", "Công văn"];
const ADMIN = "admin.bacha";

/** Mã mới như người vận hành chạy `make setup-code`; mã cũ (nếu có) hết dùng được. */
function freshCode(): string {
  const out = execFileSync("scripts/setup-code.sh", { cwd: repoRoot, encoding: "utf8" });
  const code = out.match(/\b[A-Z2-9]{4}(?:-[A-Z2-9]{4}){4}\b/)?.[0];
  if (!code) throw new Error(`scripts/setup-code.sh không in mã:\n${out}`);
  return code;
}

test("mọi bản cài: /setup không chuyển sang đăng nhập, API dữ liệu vẫn đòi token", async ({ page, request }) => {
  const graphql = await request.post("/v1/graphql", { data: { query: "{ __typename }" } });
  expect(graphql.status(), "/v1/graphql không token").toBe(401);
  const state = await request.get("/v1/setup");
  expect([200, 404, 410], "GET /v1/setup không cần token").toContain(state.status());
  await page.goto("/setup");
  await expect(page).toHaveURL(/\/setup$/);
  const heading = page.getByRole("heading", { level: 1 });
  if (state.status() === 200) await expect(heading).toHaveText("Thiết lập bản cài");
  else await expect(heading).toHaveText(state.status() === 410 ? "Bản cài đã thiết lập" : "Không có bước thiết lập");
});

test("bản cài trắng: thiết lập trên /setup, quản trị đầu tiên đăng nhập và thấy đúng gói đã chọn", async ({
  page,
  request,
}) => {
  test.skip(
    (await request.get("/v1/setup")).status() !== 200,
    "bản cài không chờ thiết lập (cần make install PRESET=blank)",
  );
  const code = freshCode();

  await page.goto("/setup");
  await expect(page.getByText("Bước 1/3: Mã thiết lập")).toBeVisible();
  await page.getByLabel("Mã thiết lập").fill("SAI0-SAI0-SAI0-SAI0-SAI0");
  await page.getByRole("button", { name: "Tiếp tục" }).click();
  await expect(page.getByRole("alert")).toContainText("lần thử");
  await page.getByLabel("Mã thiết lập").fill(code.toLowerCase());
  await page.getByRole("button", { name: "Tiếp tục" }).click();

  await expect(page.getByText("Bước 2/3: Tên tổ chức và ứng dụng")).toBeVisible();
  await page.getByLabel("Tên tổ chức").fill(ORG);
  for (const name of CHOSEN) await page.getByRole("checkbox", { name, exact: true }).check();
  await page.getByRole("button", { name: "Tiếp tục" }).click();

  await expect(page.getByText("Bước 3/3: Tài khoản quản trị")).toBeVisible();
  await page.getByLabel("Tên đăng nhập").fill(ADMIN);
  await page.getByLabel("Tên hiển thị").fill("Quản trị Bắc Hà");

  // Hai lần hoàn tất cùng lúc: trang và một lời gọi API khác tên đăng nhập. CSDL giữ dòng trạng thái (NOWAIT), nên
  // đúng một lần thành công; lần kia nhận 409 (đang thiết lập) hay 410 (đã xong).
  const [rival] = await Promise.all([
    request.post("/v1/setup/complete", {
      data: { code, org_name: "Org khác", apps: [], admin: { username: "admin.rival", display_name: "Rival" } },
    }),
    page.getByRole("button", { name: "Hoàn tất" }).click(),
  ]);
  const uiWon = rival.status() !== 201;
  let username = ADMIN;
  let password: string;
  if (uiWon) {
    expect([409, 410], "lần gửi thua nhận 409 hay 410").toContain(rival.status());
    await expect(page.getByRole("heading", { name: "Đã thiết lập xong" })).toBeVisible();
    password = await page.getByLabel("Mật khẩu tạm").inputValue();
  } else {
    await expect(page.getByRole("alert").or(page.getByRole("heading", { name: "Bản cài đã thiết lập" }))).toBeVisible();
    ({ password } = await rival.json());
    username = "admin.rival";
  }
  expect(password).toMatch(/^\S{14}$/);

  // /setup khóa hẳn, kể cả với đúng mã vừa dùng.
  expect((await request.get("/v1/setup")).status()).toBe(410);
  expect((await request.post("/v1/setup/code", { data: { code } })).status()).toBe(410);

  await page.goto("/");
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await page.locator("#username").fill(username);
  await page.locator("#password").fill(password);
  await page.locator("#kc-login").click();
  // Mật khẩu tạm: Keycloak bắt đặt mật khẩu mới ngay ở lần đăng nhập đầu.
  const fresh = `Moi-${Date.now().toString(36)}-Aa9`;
  await page.locator("#password-new").fill(fresh);
  await page.locator("#password-confirm").fill(fresh);
  await page.locator("#password-confirm").press("Enter");

  await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
  // Lần API thắng không chọn gói nào, nên chỉ lần trang thắng có ô chuyển app để kiểm.
  if (!uiWon) return;
  await appSwitcher(page).click();
  const shown = appList(page);
  for (const name of CHOSEN) await expect(shown.getByText(name, { exact: true })).toBeVisible();
  await expect(shown.getByText("Giao việc", { exact: true })).toHaveCount(0);
});
