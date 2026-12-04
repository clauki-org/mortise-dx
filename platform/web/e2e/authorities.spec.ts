// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Phân cấp thẩm quyền" (ADR 0086): quản trị Tỉnh Thanh Lam đổi bước quyết định của hồ sơ rà soát ở xã Thanh Tây
// từ người duyệt sang quản trị xã qua hộp xác nhận. Hồ sơ lập trước khi lưu giữ vai trò cũ, hồ sơ lập sau tới vai trò
// mới; "Về mặc định" trả dòng về như gói khai. Vai trò của bước đọc ở biến authority_decide mà workflow-api đặt lúc lập
// hồ sơ, trên việc đầu tiên của hồ sơ mà manager.b thấy: bước quyết định chỉ tới sau các bước duyệt.
//
// Bài dùng xã Thanh Tây (xa-b) vì tests/workflow.sh của gói và smoke của lõi đổi dòng của xã Thanh Đông. record.spec.ts
// và notices.spec.ts cũng lập hồ sơ rà soát ở xã Thanh Tây, nhưng các bài chạy lần lượt (workers: 1) và bài này trả
// dòng về manager, xóa hồ sơ thử kể cả khi hỏng giữa chừng, nên bài sau vẫn gặp dòng mặc định.

import { type APIRequestContext, expect, test } from "@playwright/test";
import { dropInstance, graphql, openMenuItem, sidebar, signIn, token, uniqueTitle } from "./support.ts";

const ADMIN = "admin.tinh";
const UNIT = "Xã Thanh Tây (Tỉnh Thanh Lam)";
const STEP = "Quyết định của người có thẩm quyền";

/** user.b lập hồ sơ rà soát không vượt ngưỡng nào, nên đi dòng gốc của bảng; trả mã quy trình. */
async function review(request: APIRequestContext, title: string): Promise<string> {
  const response = await request.post("/v1/workflow/processes/facilities-review/instances", {
    headers: { Authorization: `Bearer ${await token(request, "user.b")}` },
    data: { variables: { title, excessM2: 0 } },
  });
  expect(response.ok(), "user.b lập được hồ sơ rà soát").toBeTruthy();
  return (await response.json()).id;
}

/** Vai trò workflow-api đặt cho bước quyết định lúc lập hồ sơ, đọc trên việc đang chờ mà manager.b thấy. */
async function deciderOf(request: APIRequestContext, instance: string): Promise<string | undefined> {
  const response = await request.get("/v1/workflow/tasks", {
    headers: { Authorization: `Bearer ${await token(request, "manager.b")}` },
  });
  expect(response.ok(), "manager.b đọc được việc của mình").toBeTruthy();
  const tasks: { processInstanceId: string; variables: { authority_decide?: string } }[] = await response.json();
  return tasks.find((task) => task.processInstanceId === instance)?.variables.authority_decide;
}

const ROW = `{ tenant_id: { _eq: "xa-b" }, process: { _eq: "facilities-review" }, step: { _eq: "decide" },
  rule: { _eq: "default" } }`;

async function savedRole(request: APIRequestContext) {
  const data = await graphql<{ rows: { role: string }[] }>(
    request,
    ADMIN,
    `query { rows: core_step_authorities(where: ${ROW}) { role } }`,
    {},
    "tenant_admin",
  );
  return data.rows[0]?.role;
}

test("quản trị tỉnh đổi phân cấp của một xã: hồ sơ lập sau tới vai trò mới, hồ sơ đã lập giữ vai trò cũ", async ({
  page,
  request,
}) => {
  const instances: string[] = [];
  try {
    expect(await savedRole(request), "dòng gốc của xã Thanh Tây đang đúng mặc định").toBe("manager");
    instances.push(await review(request, uniqueTitle("Rà soát trước khi đổi")));

    await page.goto("/");
    await signIn(page, ADMIN);
    // Mục hiện khi Hasura trả dòng cho quản trị tỉnh; chờ nó trước, không thì openMenuItem đi tìm ở ô chuyển app.
    await expect(sidebar(page).getByRole("link", { name: "Phân cấp thẩm quyền" })).toBeVisible();
    await openMenuItem(page, "Phân cấp thẩm quyền");
    await page.getByRole("combobox", { name: "Đơn vị" }).click();
    await page.getByRole("option", { name: UNIT }).click();

    const step = page.getByRole("region", { name: STEP, exact: true });
    const row = step.getByRole("row").filter({ hasText: "Hồ sơ không vượt ngưỡng nào" });
    await row.getByRole("combobox", { name: /^Vai trò cho/ }).selectOption("tenant_admin");
    await row.getByRole("button", { name: "Lưu", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "Đổi phân cấp thẩm quyền" });
    await expect(dialog).toContainText("từ Người duyệt sang Quản trị đơn vị");
    await expect(dialog).toContainText("giữ vai trò đã chọn lúc lập hồ sơ");
    await dialog.getByRole("button", { name: "Lưu", exact: true }).click();
    await expect(page.getByRole("status").filter({ hasText: "Đã lưu" })).toContainText(
      "theo dòng mới: Quản trị đơn vị",
    );
    await expect(row).toContainText("Đã đổi");
    expect(await savedRole(request)).toBe("tenant_admin");

    instances.push(await review(request, uniqueTitle("Rà soát sau khi đổi")));
    expect(await deciderOf(request, instances[0] ?? ""), "hồ sơ đã lập giữ vai trò cũ").toBe("manager");
    expect(await deciderOf(request, instances[1] ?? ""), "hồ sơ lập sau tới vai trò mới").toBe("tenant_admin");

    await row.getByRole("button", { name: "Về mặc định" }).click();
    await dialog.getByRole("button", { name: "Lưu", exact: true }).click();
    await expect(row.getByRole("combobox", { name: /^Vai trò cho/ })).toHaveValue("manager");
    await expect(row).not.toContainText("Đã đổi");
    expect(await savedRole(request)).toBe("manager");
  } finally {
    await graphql(
      request,
      ADMIN,
      `mutation { update_core_step_authorities(where: ${ROW}, _set: { role: "manager" }) { affected_rows } }`,
      {},
      "tenant_admin",
    );
    for (const instance of instances) await dropInstance(request, instance);
  }
});
