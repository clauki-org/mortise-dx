// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Thiết kế quy trình" trên trình duyệt (ADR 0102): quản trị Tỉnh Thanh Lam mở quy trình "Đề nghị cấp vật tư"
// (gói supplies-commune), thêm bước "Phòng Tài chính xem xét" trước bước duyệt, lưu và triển khai cho các xã. Hồ sơ
// mới của user.a đi qua bước mới (manager.a hoàn thành nó) rồi mới tới bước duyệt. Quy trình được trả về bản của gói
// kể cả khi bài hỏng giữa chừng, vì form.spec.ts, cases.spec.ts và smoke của gói dựa vào bản đó; các bài chạy lần
// lượt (workers: 1). Quy trình viết tay "Rà soát diện tích trụ sở" chỉ xem được.

import { type APIRequestContext, expect, test } from "@playwright/test";
import { complete, dropInstance, openMenuItem, sidebar, signIn, token, uniqueTitle } from "./support.ts";

const ADMIN = "admin.tinh";
const PROCESS = "supply-request";
const NEW_STEP = "Phòng Tài chính xem xét";

type View = { version: number; designed: boolean; design: { steps: { id: string; name: string }[] } | null };
type Task = { id: string; name: string; step: string; processInstanceId: string };

async function call(
  request: APIRequestContext,
  username: string,
  path: string,
  init: { method?: string; data?: object } = {},
) {
  const response = await request.fetch(`/v1/workflow${path}`, {
    method: init.method ?? "GET",
    headers: { Authorization: `Bearer ${await token(request, username)}` },
    data: init.data,
  });
  expect(response.ok(), `${init.method ?? "GET"} /v1/workflow${path} với ${username}: ${await response.text()}`).toBe(
    true,
  );
  return response.json();
}

const view = (request: APIRequestContext): Promise<View> => call(request, ADMIN, `/process-designs/${PROCESS}`);

/** Việc đang chờ của một hồ sơ mà người dùng thấy, theo tên bước. */
async function waitingTask(request: APIRequestContext, username: string, instance: string, name: string) {
  let found: Task | undefined;
  await expect
    .poll(async () => {
      const tasks: Task[] = await call(request, username, "/tasks");
      found = tasks.find((task) => task.processInstanceId === instance);
      return found?.name;
    })
    .toBe(name);
  return found as Task;
}

test("quản trị org thêm bước vào quy trình, hồ sơ mới đi qua bước mới", async ({ page, request }) => {
  const before = await view(request);
  expect(before.designed, "bài bắt đầu từ bản của gói").toBe(false);
  let instance: string | undefined;
  try {
    await page.goto("/");
    await signIn(page, ADMIN);
    // Mục hiện khi trang biết người đăng nhập là quản trị org; chờ nó trước, không thì openMenuItem tìm ở ô chuyển app.
    await expect(sidebar(page).getByRole("link", { name: "Thiết kế quy trình" })).toBeVisible();
    await openMenuItem(page, "Thiết kế quy trình");
    await page.getByRole("combobox", { name: "Quy trình" }).click();
    await expect(page.getByRole("option", { name: /Rà soát diện tích trụ sở \(chỉ xem\)/ })).toBeVisible();
    await page.getByRole("option", { name: /^Đề nghị cấp vật tư/ }).click();

    await page.getByRole("button", { name: "Thêm bước người làm" }).click();
    const card = page.getByRole("region", { name: "Bước người làm: Bước mới" });
    await card.getByRole("textbox", { name: "Tên bước" }).fill(NEW_STEP);
    const added = page.getByRole("region", { name: `Bước người làm: ${NEW_STEP}` });
    await added.getByRole("button", { name: `Đưa ${NEW_STEP} lên` }).click();
    await page.getByRole("button", { name: "Lưu và triển khai" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Hồ sơ đang chạy giữ phiên bản cũ" })).toBeVisible();

    const after = await view(request);
    expect(after.designed).toBe(true);
    expect(after.design?.steps.map((step) => step.name)).toEqual([NEW_STEP, "Duyệt đề nghị cấp vật tư"]);

    const started = await call(request, "user.a", `/processes/${PROCESS}/instances`, {
      method: "POST",
      data: { variables: { title: uniqueTitle("Đề nghị qua bước mới") } },
    });
    instance = started.id as string;
    const first = await waitingTask(request, "manager.a", instance, NEW_STEP);
    expect(await complete(request, "manager.a", first.id, { comment: "Đủ kinh phí" })).toBe(204);
    const second = await waitingTask(request, "manager.a", instance, "Duyệt đề nghị cấp vật tư");
    expect(second.step).toBe("approve");
  } finally {
    if (instance) await dropInstance(request, instance);
    const current = await view(request);
    if (current.designed) {
      await call(request, ADMIN, `/process-designs/${PROCESS}/restore`, {
        method: "POST",
        data: { version: current.version },
      });
    }
  }
  const restored = await view(request);
  expect(restored.designed).toBe(false);
  expect(restored.design?.steps.map((step) => step.id)).toEqual(["approve"]);
});
