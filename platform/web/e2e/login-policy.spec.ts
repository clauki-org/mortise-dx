// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Đăng nhập" trên trình duyệt (ADR 0079): quản trị Tỉnh Thanh Lam mở trang từ nhóm "Chung", chọn đơn vị của
// chính mình (tinh-mau) và cho phép Passkey qua hộp xác nhận; sau đó API trả chính sách mới, nhật ký có dòng của lần
// đổi, và token mới của leader.tinh (cùng tenant) mang vai trò passkey_allowed. Chính sách được trả về như lúc đầu kể
// cả khi bài hỏng giữa chừng.
//
// Không có tenant demo nào riêng cho bài này. Bài đổi phần Passkey của tinh-mau vì không bài nào khác dựa vào nó: bài
// OTP (smoke) dùng tinh-khac, passkey.spec.ts dùng xa-c và xa-b, smoke kiểm Passkey của xa-c và xa-a. Bật Passkey không
// đổi cách ai đăng nhập bằng mật khẩu, nên lỡ bài dừng trước khi trả lại thì các bài sau vẫn đăng nhập được; chỉ nút
// "Thêm Passkey" hiện thêm cho người của tinh-mau. Các bài chạy lần lượt (workers: 1).

import { type APIRequestContext, expect, test } from "@playwright/test";
import { openMenuItem, signIn, token } from "./support.ts";

const ADMIN = "admin.tinh";
const TARGET = "tinh-mau";
const TARGET_NAME = "Tỉnh Thanh Lam";
// Người cùng tenant, đăng nhập chỉ bằng mật khẩu, để lấy token mới mà không tốn mã OTP.
const MEMBER = "leader.tinh";

type Policy = { otp: "all" | "approvers"; passkey: boolean };
type Listing = {
  units: { tenant: string; policy: Policy }[];
  changes: { tenant: string; actor: string; after: Policy }[];
};

async function listing(request: APIRequestContext): Promise<Listing> {
  const response = await request.get("/v1/workflow/login-policies", {
    headers: { Authorization: `Bearer ${await token(request, ADMIN)}` },
  });
  expect(response.ok(), "quản trị org đọc được cách đăng nhập").toBeTruthy();
  return response.json();
}

const policyOf = async (request: APIRequestContext) =>
  (await listing(request)).units.find((unit) => unit.tenant === TARGET)?.policy;

async function restore(request: APIRequestContext, policy: Policy) {
  const response = await request.post(`/v1/workflow/login-policies/${TARGET}`, {
    headers: { Authorization: `Bearer ${await token(request, ADMIN)}` },
    data: policy,
  });
  expect(response.ok(), `trả ${TARGET} về chính sách ban đầu`).toBeTruthy();
}

/** Vai trò client của mortise-web trong một token mới của MEMBER, không qua bộ nhớ token của support.ts. */
async function memberWebRoles(request: APIRequestContext): Promise<string[]> {
  const response = await request.post("/auth/realms/mortise/protocol/openid-connect/token", {
    form: {
      grant_type: "password",
      client_id: "mortise-test",
      username: MEMBER,
      password: process.env.DEMO_USER_PASSWORD ?? "",
    },
  });
  expect(response.ok(), `lấy token mới cho ${MEMBER}`).toBeTruthy();
  const { access_token: access }: { access_token: string } = await response.json();
  const claims = JSON.parse(Buffer.from(access.split(".")[1] ?? "", "base64url").toString("utf8"));
  return claims.resource_access?.["mortise-web"]?.roles ?? [];
}

test("quản trị org cho phép Passkey ở đơn vị của mình qua trang Đăng nhập, có dòng nhật ký, rồi trả lại", async ({
  page,
  request,
}) => {
  const initial = await policyOf(request);
  expect(initial, `${TARGET} thuộc org của ${ADMIN}`).toBeDefined();
  expect(initial?.passkey, `${TARGET} bắt đầu ở chỗ không cho Passkey`).toBe(false);
  try {
    await page.goto("/");
    await signIn(page, ADMIN);
    await openMenuItem(page, "Đăng nhập");
    await expect(page).toHaveURL(/\/login-policy$/);
    await expect(page.getByRole("heading", { level: 1, name: "Đăng nhập" })).toBeVisible();

    await page.getByRole("button", { name: `Chọn ${TARGET_NAME}`, exact: true }).click();
    await expect(page.getByRole("heading", { name: "Tư vấn" })).toBeVisible();
    await page.getByRole("radio", { name: "Cho phép Passkey" }).check();
    await page.getByRole("button", { name: "Áp dụng" }).click();
    const dialog = page.getByRole("dialog", { name: "Đổi cách đăng nhập" });
    await expect(dialog.getByText(/Áp dụng từ lần đăng nhập sau/)).toBeVisible();
    await dialog.getByRole("button", { name: "Áp dụng" }).click();
    await expect(page.getByRole("status").getByText("Đã áp dụng")).toBeVisible();

    expect((await policyOf(request))?.passkey, "API trả chính sách mới").toBe(true);
    const latest = (await listing(request)).changes[0];
    expect(latest, "nhật ký có dòng của lần đổi").toMatchObject({
      tenant: TARGET,
      actor: ADMIN,
      after: { passkey: true },
    });
    expect(await memberWebRoles(request), "token mới của người cùng đơn vị có passkey_allowed").toContain(
      "passkey_allowed",
    );
  } finally {
    if (initial) await restore(request, initial);
  }
  expect(await memberWebRoles(request), "trả lại thì token mới không còn passkey_allowed").not.toContain(
    "passkey_allowed",
  );
});

test("quản trị xã gọi API đổi cách đăng nhập nhận 403", async ({ request }) => {
  const response = await request.post("/v1/workflow/login-policies/xa-b", {
    headers: { Authorization: `Bearer ${await token(request, "admin.b")}` },
    data: { otp: "approvers", passkey: false },
  });
  expect(response.status()).toBe(403);
});
