// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình "Giám sát trợ lý" (ADR 0091): admin.a hỏi một câu qua API, lượt đó được đếm thêm trong dòng giám sát của
// xa-a; admin.b không đọc được lượt của admin.a; user.a không có mục trên menu. Câu hỏi nằm ngoài văn bản mẫu nên bị
// từ chối ở bước tìm, không cần mô hình. Dòng giám sát chỉ thêm được, không xóa được qua API: mỗi lần chạy để lại một
// dòng (và một dòng nhật ký câu hỏi), như bài assistant-routed.spec.ts.

import { type APIRequestContext, expect, test } from "@playwright/test";
import { graphql, openMenuItem, sidebar, signIn, subOf, token } from "./support.ts";

const ADMIN = "admin.a";
type Count = { platform_assistant_runs_aggregate: { aggregate: { count: number } } };
type Rows = { platform_assistant_runs: { tenant_id: string; kind: string; outcome: string }[] };
const COUNT = `query ($sub: String!) {
  platform_assistant_runs_aggregate(where: { asked_by: { _eq: $sub }, kind: { _eq: "documents" } }) {
    aggregate { count }
  }
}`;
const LATEST = `query ($sub: String!) {
  platform_assistant_runs(where: { asked_by: { _eq: $sub } }, order_by: { ran_at: desc }, limit: 1) {
    tenant_id kind outcome
  }
}`;

const countOf = async (request: APIRequestContext, username: string, sub: string) =>
  (await graphql<Count>(request, username, COUNT, { sub }, "tenant_admin")).platform_assistant_runs_aggregate.aggregate
    .count;

/** admin.a hỏi một câu ngoài văn bản mẫu; câu bị từ chối ở bước tìm (200, `refused`). */
async function ask(request: APIRequestContext) {
  const response = await request.post("/v1/assistant/questions", {
    headers: { Authorization: `Bearer ${await token(request, ADMIN)}` },
    data: { question: "Lương cơ sở hiện nay là bao nhiêu?", app: "core", documents: ["example-rules"] },
  });
  expect(response.status(), await response.text()).toBe(200);
}

test("lượt hỏi của quản trị xã được đếm, xã khác không thấy", async ({ request }) => {
  const sub = await subOf(request, ADMIN);
  const before = await countOf(request, ADMIN, sub);
  await ask(request);
  expect(await countOf(request, ADMIN, sub)).toBeGreaterThan(before);
  const latest = await graphql<Rows>(request, ADMIN, LATEST, { sub }, "tenant_admin");
  expect(latest.platform_assistant_runs).toEqual([{ tenant_id: "xa-a", kind: "documents", outcome: "refused" }]);

  // Đối chứng: lượt của admin.a có thật (vừa đọc được), admin.b hỏi đúng người đó thì rỗng, nên rỗng là do quyền.
  const other = await graphql<Rows>(request, "admin.b", LATEST, { sub }, "tenant_admin");
  expect(other.platform_assistant_runs).toEqual([]);
});

test("quản trị xã mở trang giám sát và thấy số theo ngày", async ({ page, request }) => {
  // Tự tạo một lượt hôm nay, không dựa vào bài khác hay dữ liệu demo.
  await ask(request);
  await page.goto("/");
  await signIn(page, ADMIN);
  await openMenuItem(page, "Giám sát trợ lý");
  await expect(page).toHaveURL(/\/assistant-runs$/);
  await expect(page.getByRole("heading", { level: 1, name: "Giám sát trợ lý" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Số lượt theo ngày" }).getByRole("row")).toHaveCount(8);
  await expect(page.getByRole("region", { name: "Các lượt hỏi" }).getByRole("row").nth(1)).toBeVisible();
});

test("cán bộ không có mục giám sát trợ lý trên menu", async ({ page }) => {
  await page.goto("/");
  await signIn(page, "user.a");
  await page.getByRole("heading", { level: 1 }).first().waitFor();
  const burger = page.getByRole("button", { name: "Mở menu" });
  if (await burger.isVisible()) await burger.click();
  await expect(sidebar(page)).toHaveAttribute("aria-busy", "false");
  await expect(sidebar(page).getByRole("link", { name: "Nhật ký thay đổi", exact: true })).toHaveCount(0);
  await expect(sidebar(page).getByRole("link", { name: "Giám sát trợ lý", exact: true })).toHaveCount(0);
});
