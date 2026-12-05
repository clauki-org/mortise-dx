// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần dùng chung của các bài kiểm thử trên trình duyệt: đăng nhập qua trang Keycloak như người dùng, và tạo dữ liệu
// đầu vào qua API bằng client kiểm thử mortise-test (password grant, chỉ dùng cho kiểm thử, ADR 0006).

import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { type APIRequestContext, expect, type Page } from "@playwright/test";

const repoRoot = fileURLToPath(new URL("../../..", import.meta.url));

// Tài khoản phải nhập mã OTP khi đăng nhập: người duyệt demo (vai trò manager, ADR 0011). Không tenant demo nào bắt
// mọi tài khoản nhập OTP (ADR 0116).
const needsOtp = (username: string) => username.startsWith("manager.");

/** Mã OTP chưa dùng: Keycloak từ chối mã đã dùng, nên scripts/otp.py nhớ mã đã cấp và chờ khung mới khi cần. */
export function otp(username: string): string {
  return execFileSync("uv", ["run", "--quiet", "--no-project", "python", "scripts/otp.py", "next", username], {
    cwd: repoRoot,
    encoding: "utf8",
  }).trim();
}

export function password(): string {
  const value = process.env.DEMO_USER_PASSWORD;
  if (!value) throw new Error("Thiếu DEMO_USER_PASSWORD: chạy qua `make e2e`, lệnh này nạp .env");
  return value;
}

export async function signIn(page: Page, username: string) {
  await page.getByRole("button", { name: "Đăng nhập" }).click();
  await page.locator("#username").fill(username);
  await page.locator("#password").fill(password());
  await page.locator("#kc-login").click();
  if (needsOtp(username)) {
    // Không thấy ô nhập mã thì báo rõ, thay vì chờ hết giờ: thường là chưa chạy `make seed` sau khi đổi realm.
    await expect(page.locator("#otp"), `${username} phải được hỏi mã OTP (ADR 0011)`).toBeVisible();
    await page.locator("#otp").fill(otp(username));
    await page.locator("#kc-login").click();
  }
}

// Mỗi lần lấy token của người duyệt tốn một mã OTP, mà mỗi khung 30 giây chỉ có ba mã Keycloak còn nhận; giữ token
// của từng tài khoản tới gần lúc hết hạn để bài kiểm không phải chờ mã mới.
const tokens = new Map<string, { value: string; expiresAt: number }>();

export async function token(request: APIRequestContext, username: string): Promise<string> {
  const cached = tokens.get(username);
  if (cached && cached.expiresAt - Date.now() > 60_000) return cached.value;
  const form: Record<string, string> = {
    grant_type: "password",
    client_id: "mortise-test",
    username,
    password: password(),
  };
  if (needsOtp(username)) form.totp = otp(username);
  const response = await request.post("/auth/realms/mortise/protocol/openid-connect/token", { form });
  expect(response.ok(), `lấy token cho ${username}`).toBeTruthy();
  const body: { access_token: string; expires_in: number } = await response.json();
  tokens.set(username, { value: body.access_token, expiresAt: Date.now() + body.expires_in * 1000 });
  return body.access_token;
}

/** sub trong token của một tài khoản: Hasura đặt vào X-Hasura-User-Id, phân công cán bộ so với giá trị này. */
export async function subOf(request: APIRequestContext, username: string): Promise<string> {
  const payload = (await token(request, username)).split(".")[1] ?? "";
  return JSON.parse(Buffer.from(payload, "base64url").toString("utf8")).sub;
}

async function workflow(
  request: APIRequestContext,
  username: string,
  method: "GET" | "POST",
  path: string,
  data?: object,
) {
  const response = await request.fetch(`/v1/workflow${path}`, {
    method,
    headers: { Authorization: `Bearer ${await token(request, username)}` },
    data,
  });
  expect(response.ok(), `${method} /v1/workflow${path} với ${username}`).toBeTruthy();
  return response.json();
}

/** Mở một hồ sơ trên quy trình mẫu core-approval; trả mã quy trình. */
export async function submitApproval(request: APIRequestContext, username: string, title: string): Promise<string> {
  const started = await workflow(request, username, "POST", "/processes/core-approval/instances", {
    variables: { title },
  });
  return started.id;
}

/** Mã task đang chờ của một quy trình, theo cách người duyệt thấy. */
export async function taskOf(request: APIRequestContext, username: string, instance: string): Promise<string> {
  const tasks: { id: string; processInstanceId: string }[] = await workflow(request, username, "GET", "/tasks");
  const task = tasks.find((candidate) => candidate.processInstanceId === instance);
  if (!task) throw new Error(`${username} không thấy task của quy trình ${instance}`);
  return task.id;
}

/** Hoàn thành task qua API; trả mã HTTP để bài kiểm khẳng định cả trường hợp bị từ chối. */
export async function complete(request: APIRequestContext, username: string, task: string, variables: object) {
  const response = await request.post(`/v1/workflow/tasks/${task}/complete`, {
    headers: { Authorization: `Bearer ${await token(request, username)}` },
    data: { variables },
  });
  return response.status();
}

/** Các đơn vị người dùng đọc được qua GraphQL; quyền Hasura đúng thì chỉ có đơn vị của họ. */
export async function visibleTenants(request: APIRequestContext, username: string): Promise<string[]> {
  const response = await request.post("/v1/graphql", {
    headers: { Authorization: `Bearer ${await token(request, username)}` },
    data: { query: "{ core_tenants { id } }" },
  });
  expect(response.ok(), `GraphQL với ${username}`).toBeTruthy();
  const body: { data: { core_tenants: { id: string }[] } } = await response.json();
  return body.data.core_tenants.map((tenant) => tenant.id);
}

/**
 * Gọi GraphQL bằng token của một tài khoản, với vai trò chọn bằng header X-Hasura-Role (mặc định user); trả phần
 * data. Lỗi GraphQL làm bài kiểm dừng ngay với nguyên văn lỗi, không để lỗi lộ ra muộn ở bước sau.
 */
export async function graphql<T>(
  request: APIRequestContext,
  username: string,
  query: string,
  variables: object = {},
  role = "user",
): Promise<T> {
  const response = await request.post("/v1/graphql", {
    headers: { Authorization: `Bearer ${await token(request, username)}`, "X-Hasura-Role": role },
    data: { query, variables },
  });
  expect(response.ok(), `GraphQL với ${username}`).toBeTruthy();
  const body: { data?: T; errors?: { message: string }[] } = await response.json();
  expect(body.errors, `GraphQL với ${username} (${role})`).toBeUndefined();
  return body.data as T;
}

/**
 * Xóa một quy trình thử thẳng ở Flowable trong máy chủ: workflow-api không có lệnh hủy, mà hồ sơ người duyệt tự lập
 * (bài người lập không tự duyệt) thì không ai trong xã đóng được. Không xóa thì bảng việc demo tích hồ sơ sau mỗi lần
 * chạy.
 */
export async function dropInstance(request: APIRequestContext, instance: string) {
  const secret = process.env.FLOWABLE_ADMIN_PASSWORD;
  if (!secret) throw new Error("Thiếu FLOWABLE_ADMIN_PASSWORD: chạy qua `make e2e`, lệnh này nạp .env");
  const port = process.env.FLOWABLE_PORT || "8083";
  const response = await request.delete(
    `http://127.0.0.1:${port}/flowable-rest/service/runtime/process-instances/${encodeURIComponent(instance)}`,
    { headers: { Authorization: `Basic ${Buffer.from(`rest-admin:${secret}`).toString("base64")}` } },
  );
  expect(response.status(), `xóa quy trình thử ${instance} ở Flowable`).toBe(204);
}

/**
 * Xóa cơ sở thử cùng phòng, tòa của nó thẳng trong CSDL. API không cho vai trò nào xóa cơ sở: cơ sở hết dùng thì thanh
 * lý (ADR 0118). Phân công và giấy tờ đi theo cơ sở (ON DELETE CASCADE); cơ sở còn tin công khai thì vẫn không xóa được.
 */
export async function dropFacilities(...ids: (string | undefined)[]) {
  const list = ids.filter((id): id is string => Boolean(id));
  if (list.length === 0) return;
  const schema = "app_facilities_commune";
  execFileSync(
    "docker",
    [
      "compose",
      "exec",
      "-T",
      "postgres",
      "psql",
      "-qXAt1",
      "-v",
      "ON_ERROR_STOP=1",
      "-U",
      "hasura",
      "-d",
      "mortise",
      "-v",
      `ids={${list.join(",")}}`,
    ],
    {
      cwd: repoRoot,
      encoding: "utf8",
      input: `DELETE FROM ${schema}.rooms r USING ${schema}.buildings b
                WHERE r.tenant_id = b.tenant_id AND r.building_id = b.id AND b.facility_id = ANY (:'ids'::uuid[]);
              DELETE FROM ${schema}.buildings WHERE facility_id = ANY (:'ids'::uuid[]);
              DELETE FROM ${schema}.facilities WHERE id = ANY (:'ids'::uuid[]);`,
    },
  );
}

export async function outcome(request: APIRequestContext, username: string, instance: string) {
  return workflow(request, username, "GET", `/instances/${instance}`);
}

/** Tên hồ sơ không trùng giữa các lần chạy, để bài kiểm tìm đúng dòng của mình trên bảng việc. */
export const uniqueTitle = (label: string) => `${label} ${Date.now().toString(36)}`;

/** Thanh bên và nút của ô chuyển app (AppSwitcher.tsx, ADR 0078). */
export const sidebar = (page: Page) => page.getByRole("navigation", { name: "Menu chính" });
export const appSwitcher = (page: Page) => sidebar(page).getByRole("button", { name: /^Chọn ứng dụng/ });
/** Danh sách app của ô chuyển app; chỉ có trong trang khi ô đang mở. */
export const appList = (page: Page) => sidebar(page).getByRole("list", { name: "Ứng dụng đang bật" });

/**
 * Bản cài tắt nhóm "Mẫu thử" của lõi (MORTISE_SAMPLE_MENU=hidden, `sample_menu: false` của mẫu cài): mục mẫu không có
 * trên menu nên bài mở chúng từ menu bỏ qua thay vì chờ hết giờ. Mặc định (biến trống hay shown) nhóm vẫn hiện.
 */
export const sampleMenuHidden = () => process.env.MORTISE_SAMPLE_MENU === "hidden";

/**
 * Mở một mục menu theo đúng nhãn, như người dùng: trên màn hình hẹp thì mở nút menu trước; mục không có trên thanh bên
 * của app đang hiện thì chọn lần lượt từng app ở ô chuyển app cho tới khi thấy mục. Chờ thanh bên hết aria-busy (menu
 * của gói đã tải) rồi mới kết luận mục không có, để không chọn app khác khi menu còn đang tải.
 */
export async function openMenuItem(page: Page, label: string) {
  const nav = sidebar(page);
  const burger = page.getByRole("button", { name: "Mở menu" });
  // Ngay sau khi đăng nhập, khung trang có thể chưa vẽ: hỏi nút mở menu lúc đó thì ở cỡ điện thoại bỏ lỡ bước mở menu
  // và chờ mãi một liên kết đang ẩn. Chờ tiêu đề trang trước để khung đã có.
  await page.getByRole("heading", { level: 1 }).first().waitFor();
  if (await burger.isVisible()) await burger.click();
  await expect(nav).toHaveAttribute("aria-busy", "false");
  const link = nav.getByRole("link", { name: label, exact: true });
  if ((await link.count()) === 0) await chooseAppWith(page, label);
  // Chờ trang của mục vừa bấm vẽ xong: chọn app trên ô chuyển app mở trang đầu của app, và địa chỉ đổi trước khi
  // React thay trang. Trang cũ có thể có cùng ô nhập (hai trang trợ lý đều có ô "Câu hỏi"), bài gõ vào trang cũ thì
  // trang mới hiện ra với ô trống. Mỗi mục là một khối có key riêng (PackagePage), nên tiêu đề cũ bị gỡ khỏi trang.
  const href = await link.getAttribute("href");
  const from = new URL(page.url()).pathname;
  const before = await page.getByRole("heading", { level: 1 }).first().elementHandle();
  await link.click();
  // Bấm lại mục đang mở thì trang không đổi, tiêu đề cũ ở nguyên.
  if (!href || href === from) return;
  await expect(page).toHaveURL((url) => url.pathname === href);
  await before?.waitForElementState("hidden");
}

async function chooseAppWith(page: Page, label: string) {
  const link = sidebar(page).getByRole("link", { name: label, exact: true });
  await appSwitcher(page).click();
  const count = await appList(page).getByRole("link").count();
  for (let index = 0; index < count; index++) {
    if (index > 0) await appSwitcher(page).click();
    const app = appList(page).getByRole("link").nth(index);
    const href = (await app.getAttribute("href")) ?? "";
    await app.click();
    // Chờ chính thanh bên đổi sang mục của app vừa chọn, không chờ thanh địa chỉ: địa chỉ có thể đổi trước khi thanh
    // bên vẽ lại, đếm lúc đó là đếm mục của app cũ.
    const prefix = `/apps/${href.split("/")[2] ?? ""}/`;
    await expect(sidebar(page).locator(`a[href^="${prefix}"]`).first()).toBeAttached();
    if ((await link.count()) > 0) return;
  }
  throw new Error(`Không app nào trên ô chuyển app có mục menu "${label}"`);
}

/**
 * Thương hiệu đang dùng của bản cài, như giao diện đọc (src/branding.ts, ADR 0108): bản ghi quản trị org chỉnh trên
 * trang "Thương hiệu" nếu có, không thì /branding.json.
 */
export async function effectiveBranding<T>(request: APIRequestContext): Promise<T> {
  const edited = await request.get("/v1/branding");
  return (edited.ok() ? edited : await request.get("/branding.json")).json();
}
