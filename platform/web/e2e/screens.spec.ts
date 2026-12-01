// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Chụp ảnh màn hình cho docs/guides và docs/demo.md: mỗi ảnh là docs/assets/screens/<tên>.png, đúng tên mà tài liệu trỏ
// tới. Không phải bài kiểm: chỉ chạy qua `make docs-screens` (dự án screens, screens-phone của playwright.config.ts),
// trên bản cài chính quyền sau `make seed` và `make seed-demo`. Mỗi ảnh một bài, tự đăng nhập, mở thẳng đường dẫn rồi
// bấm tới trạng thái cần chụp; không bài nào lưu thay đổi. Bài cần dữ liệu riêng (việc chờ người duyệt) tự tạo và tự
// xóa trong `finally`. Bài có thẻ @phone chụp ở cỡ điện thoại.

import { fileURLToPath } from "node:url";
import { type APIRequestContext, expect, type Page, test } from "@playwright/test";
import { appSwitcher, dropInstance, graphql, signIn, submitApproval, taskOf, uniqueTitle } from "./support.ts";

const OUT = fileURLToPath(new URL("../../../docs/assets/screens/", import.meta.url));
const PREFIX = "app_facilities_commune";

/** Chờ trang vẽ xong như visual.spec.ts: có tiêu đề, hết vòng "Đang tải", mạng lặng (bản đồ có thể không lặng hẳn). */
async function settle(page: Page) {
  await expect(page.getByRole("heading", { level: 1 }).first()).toBeVisible();
  await expect(page.locator('[aria-label^="Đang tải"]')).toHaveCount(0, { timeout: 30_000 });
  await page.waitForLoadState("networkidle", { timeout: 10_000 }).catch(() => undefined);
}

// Cả trang nhưng cắt ở 1600 px: trang có danh sách dài (dòng gốc của kho lạnh) thành ảnh dài hàng nghìn px, đọc không nổi.
const MAX_HEIGHT = 1600;
const shoot = async (page: Page, name: string) => {
  // Biểu thức dạng chuỗi: tsconfig của e2e không có thư viện "dom", nên không gõ được `document` trong hàm.
  const height = Number(await page.evaluate("document.documentElement.scrollHeight"));
  const width = page.viewportSize()?.width ?? 1280;
  await page.screenshot({
    path: `${OUT}${name}.png`,
    fullPage: true,
    clip: { x: 0, y: 0, width, height: Math.min(height, MAX_HEIGHT) },
  });
};

async function facilityPath(request: APIRequestContext, code: string): Promise<string> {
  const data = await graphql<{ rows: { id: string }[] }>(
    request,
    "user.a",
    `query($code: String!) { rows: ${PREFIX}_facilities(where: {code: {_eq: $code}}) { id } }`,
    { code },
  );
  const id = data.rows[0]?.id;
  if (!id) throw new Error(`user.a không thấy cơ sở ${code}: chạy \`make seed-demo\``);
  return `/apps/facilities-commune/facilities/${id}`;
}

type Shot = {
  name: string;
  user: string;
  path: string | ((request: APIRequestContext) => Promise<string>);
  /** Bấm tới trạng thái cần chụp, sau khi trang đã vẽ. */
  prepare?: (page: Page) => Promise<void>;
  phone?: boolean;
};

const SHOTS: Shot[] = [
  // Hướng dẫn người dùng (cán bộ xã Thanh Đông, lãnh đạo tỉnh).
  { name: "trang-chu", user: "user.a", path: "/" },
  {
    name: "chon-ung-dung",
    user: "user.a",
    path: "/apps/facilities-commune/dashboard",
    prepare: async (page) => {
      await appSwitcher(page).click();
    },
  },
  { name: "danh-muc", user: "user.a", path: "/apps/facilities-commune/facilities" },
  { name: "chi-tiet-co-so", user: "user.a", path: (request) => facilityPath(request, "TS-A1") },
  { name: "tim-kiem", user: "user.a", path: "/search?q=tru%20so" },
  { name: "bang-dieu-hanh", user: "user.a", path: "/apps/facilities-commune/dashboard" },
  {
    name: "nguon-du-lieu",
    user: "user.a",
    path: "/apps/facilities-commune/dashboard",
    prepare: async (page) => {
      const area = page.getByRole("region", { name: "Diện tích nhà làm việc của xã" });
      await area.locator("summary", { hasText: "Nguồn dữ liệu" }).click();
      await expect(area.getByRole("list", { name: /^Nguồn dữ liệu của / })).toBeVisible();
    },
  },
  { name: "kho-du-lieu", user: "admin.a", path: "/lake" },
  { name: "theo-doi-ho-so", user: "user.a", path: "/apps/facilities-commune/reviews" },
  { name: "cai-dat-thong-bao", user: "user.a", path: "/notification-settings" },
  {
    name: "hoi-du-lieu",
    user: "user.a",
    path: "/apps/facilities-commune/ask-data",
    prepare: async (page) => {
      await page.getByRole("button", { name: "Xã mình vượt bao nhiêu m²?" }).click();
      await expect(page.getByRole("table").first()).toBeVisible({ timeout: 30_000 });
    },
  },
  { name: "hoi-van-ban", user: "user.a", path: "/apps/facilities-commune/ask-documents" },
  { name: "giao-viec", user: "user.a", path: "/apps/tasks/board" },
  { name: "bang-tin", user: "user.a", path: "/apps/bulletin/posts" },
  { name: "o-dia", user: "user.a", path: "/apps/drive/folders" },
  // Hướng dẫn quản trị org (quản trị tỉnh) và quản trị đơn vị (quản trị xã Thanh Đông).
  { name: "trang-ung-dung", user: "admin.tinh", path: "/packages" },
  {
    name: "che-do-chinh-sua",
    user: "admin.tinh",
    path: "/apps/facilities-commune/facilities",
    prepare: async (page) => {
      await page.getByRole("button", { name: "Chỉnh sửa" }).click();
      await expect(page.getByRole("region", { name: "Chỉnh sửa trang" })).toBeVisible();
    },
  },
  {
    name: "thiet-ke-bieu-mau",
    user: "admin.tinh",
    path: "/apps/drive/my-folder",
    prepare: async (page) => {
      await page.getByRole("link", { name: "Thiết kế biểu mẫu" }).click();
      await expect(page.getByRole("heading", { level: 1, name: /^Thiết kế biểu mẫu/ })).toBeVisible();
    },
  },
  {
    name: "trang-cach-dang-nhap",
    user: "admin.tinh",
    path: "/login-policy",
    prepare: async (page) => {
      await page.getByRole("button", { name: "Chọn Xã Thanh Đông (Tỉnh Thanh Lam)", exact: true }).click();
      await expect(page.getByRole("heading", { name: "Tư vấn" })).toBeVisible();
    },
  },
  {
    name: "phan-cap-tham-quyen",
    user: "admin.tinh",
    path: "/authorities",
    prepare: async (page) => {
      await page.getByRole("combobox", { name: "Đơn vị" }).click();
      await page.getByRole("option", { name: "Xã Thanh Nam (Tỉnh Thanh Lam)" }).click();
      await expect(page.getByRole("region", { name: "Quyết định của người có thẩm quyền", exact: true })).toBeVisible();
    },
  },
  { name: "nguoi-dung", user: "admin.a", path: "/users" },
  {
    name: "nhat-ky-thay-doi",
    user: "admin.a",
    path: "/audit",
    prepare: async (page) => {
      await page.getByRole("button", { name: "Kiểm chuỗi băm" }).click();
      await expect(page.getByRole("status").getByText(/^Nguyên vẹn, [\d.]+ dòng$/)).toBeVisible({ timeout: 30_000 });
    },
  },
  { name: "du-lieu-luu-tru", user: "admin.a", path: "/lake" },
  { name: "giam-sat-tro-ly", user: "admin.a", path: "/assistant-runs" },
  { name: "tao-ung-dung-bang-tro-ly", user: "admin.a", path: "/package-drafts" },
  // Cỡ điện thoại: dùng giao diện ở hiện trường và khi cài lên màn hình chính.
  { name: "dien-thoai-trang-chu", user: "user.a", path: "/", phone: true },
  {
    name: "dien-thoai-menu",
    user: "user.a",
    path: "/apps/facilities-commune/facilities",
    phone: true,
    prepare: async (page) => {
      await page.getByRole("button", { name: "Mở menu" }).click();
    },
  },
  { name: "dien-thoai-danh-muc", user: "user.a", path: "/apps/facilities-commune/facilities", phone: true },
];

for (const shot of SHOTS) {
  test(`chụp ${shot.name}${shot.phone ? " @phone" : ""}`, async ({ page, request }) => {
    // Mở thẳng đường dẫn rồi đăng nhập: đăng nhập xong quay lại đúng trang đó.
    await page.goto(typeof shot.path === "string" ? shot.path : await shot.path(request));
    await signIn(page, shot.user);
    await settle(page);
    await shot.prepare?.(page);
    await page.waitForLoadState("networkidle", { timeout: 10_000 }).catch(() => undefined);
    await shoot(page, shot.name);
  });
}

test("chụp trang chào và trang đăng nhập", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Đăng nhập" }).first()).toBeVisible();
  await page.waitForLoadState("networkidle", { timeout: 10_000 }).catch(() => undefined);
  await shoot(page, "trang-chao");
  await page.getByRole("button", { name: "Đăng nhập" }).first().click();
  await expect(page.locator("#username")).toBeVisible();
  await shoot(page, "trang-dang-nhap");
});

// Người duyệt cần một việc đang chờ: cán bộ gửi một hồ sơ trên quy trình mẫu core-approval, hồ sơ bị xóa khi chụp xong.
// Một bài cho ba ảnh vì mỗi lần người duyệt đăng nhập tốn một mã OTP.
test("chụp việc của người duyệt, chuông và màn hình xử lý", async ({ page, request }) => {
  const title = uniqueTitle("Đề nghị duyệt mua máy in");
  const instance = await submitApproval(request, "user.a", title);
  try {
    const task = await taskOf(request, "manager.a", instance);
    await page.goto("/tasks");
    await signIn(page, "manager.a");
    await settle(page);
    await expect(page.getByText(title)).toBeVisible();
    await shoot(page, "viec-cua-toi");

    await page.getByRole("button", { name: /^Thông báo,/ }).click();
    await expect(page.getByRole("list", { name: "Danh sách thông báo" })).toBeVisible();
    await shoot(page, "thong-bao");
    await page.keyboard.press("Escape");

    await page.goto(`/tasks/${task}`);
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await settle(page);
    await shoot(page, "xu-ly-viec");
  } finally {
    await dropInstance(request, instance);
  }
});
