// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Gói giao việc (apps/tasks) trên trình duyệt: cán bộ xã Thanh Đông mở "Giao việc" (Kanban theo trạng thái), bấm
// "Chuyển sang" trên thẻ chưa ai nhận và chọn "Đang làm", thẻ sang cột mới và CSDL ghi cán bộ đó là người nhận (tên lấy
// từ token). Người khác cùng xã gọi thẳng API để chuyển thẻ đó thì khớp 0 dòng; cán bộ xã Thanh Tây không thấy việc.
// Tên tệp khác tasks.spec.ts, bài của bảng việc quy trình trong khung. Gói chưa cài (`make app-install APP=tasks`) thì
// bài bỏ qua. Bài tự tạo việc bằng tài khoản quản trị (không phải nhập OTP) và tự dọn.

import { type APIRequestContext, expect, test } from "@playwright/test";
import { graphql, openMenuItem, signIn, subOf, uniqueTitle } from "./support.ts";

const ADMIN = "tenant_admin";

async function installed(request: APIRequestContext): Promise<boolean> {
  const data = await graphql<{ rows: { item: string }[] }>(
    request,
    "user.a",
    `{ rows: platform_menu_items(where: {app: {_eq: "tasks"}}, limit: 1) { item } }`,
  );
  return data.rows.length > 0;
}

async function taskOf(request: APIRequestContext, username: string, id: string) {
  const data = await graphql<{ rows: { status: string; assignee_id: string | null; assignee_name: string | null }[] }>(
    request,
    username,
    `query($id: uuid!) { rows: app_tasks_tasks(where: {id: {_eq: $id}}) { status assignee_id assignee_name } }`,
    { id },
  );
  return data.rows[0];
}

test("cán bộ xã Thanh Đông nhận việc bằng nút chuyển thẻ; người khác không chuyển được, xã Thanh Tây không thấy", async ({
  page,
  request,
}) => {
  test.skip(!(await installed(request)), "gói tasks chưa cài trên bản cài này");
  const title = uniqueTitle("Việc thử e2e");
  let id: string | undefined;
  let passed = false;
  try {
    const created = await graphql<{ row: { id: string } }>(
      request,
      "admin.a",
      `mutation($t: String!) { row: insert_app_tasks_tasks_one(object: {title: $t, priority: "normal"}) { id } }`,
      { t: title },
      ADMIN,
    );
    id = created.row.id;

    await page.goto("/");
    await signIn(page, "user.a");
    await openMenuItem(page, "Giao việc");
    await page.getByRole("textbox", { name: "Tìm" }).fill(title);
    await page.getByRole("button", { name: "Tìm" }).click();
    // Chọn kiểu rõ ràng: quản trị org đổi được kiểu mặc định ở chế độ Chỉnh sửa (ADR 0070).
    await page.getByRole("radiogroup", { name: "Kiểu hiển thị" }).getByText("Kanban", { exact: true }).click();
    const board = page.getByRole("region", { name: "Giao việc" });
    const card = (column: string) => board.getByRole("list", { name: column }).getByRole("link", { name: title });
    await expect(card("Cần làm")).toBeVisible();

    await page.getByRole("button", { name: `Chuyển sang: ${title}` }).click();
    await page.getByRole("menuitem", { name: "Đang làm" }).click();
    await expect(page.getByRole("status").filter({ hasText: /chuyển/ })).toHaveText(
      `Đã chuyển "${title}" sang "Đang làm".`,
    );
    await expect(card("Đang làm")).toBeVisible();
    expect(await taskOf(request, "user.a", id)).toEqual({
      status: "doing",
      assignee_id: await subOf(request, "user.a"),
      assignee_name: "user.a",
    });

    // Người khác cùng xã (vai trò user) gọi thẳng API: quyền update chỉ khớp việc chưa ai nhận hay việc của mình.
    const other = await graphql<{ result: { affected_rows: number } }>(
      request,
      "admin.a",
      `mutation($id: uuid!) { result: update_app_tasks_tasks(where: {id: {_eq: $id}}, _set: {status: "todo"}) {
        affected_rows } }`,
      { id },
    );
    expect(other.result.affected_rows).toBe(0);
    expect((await taskOf(request, "user.a", id))?.status).toBe("doing");
    expect(await taskOf(request, "user.b", id)).toBeUndefined();
    passed = true;
  } finally {
    let problem = "";
    try {
      if (id) {
        await graphql(
          request,
          "admin.a",
          `mutation($id: uuid!) { delete_app_tasks_tasks(where: {id: {_eq: $id}}) { affected_rows } }`,
          { id },
          ADMIN,
        );
      }
    } catch (error) {
      problem = error instanceof Error ? error.message : String(error);
    }
    // Bài đã hỏng thì lỗi gốc là lỗi cần đọc: lỗi dọn khi đó chỉ in ra.
    if (passed) expect(problem, "dọn dữ liệu kiểm thử").toBe("");
    else if (problem) console.warn(`Dọn dữ liệu kiểm thử chưa xong: ${problem}`);
  }
});
