// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Gói sinh từ model.yaml (ADR 0088) trên bản cài, bằng gói mẫu "Sổ thiết bị": người duyệt thấy và sửa phiếu báo hỏng
// của cán bộ (danh mục và biểu mẫu sửa chạy bằng vai trò rộng nhất mà tài khoản có); cán bộ không tự đặt trạng thái
// phiếu (`write: [manager]`), cả trên biểu mẫu lẫn qua GraphQL; trên trang trợ lý của gói, nút "Chỉnh sửa" của quản
// trị tổ chức nằm trên thanh của khung chat (ADR 0070). Gói chưa cài (`make app-install APP=equipment-register`) thì
// bài bỏ qua. Bài tự tạo dữ liệu và xóa bằng quản trị đơn vị, vai trò duy nhất được xóa.

import { type APIRequestContext, expect, test } from "@playwright/test";
import { graphql, openMenuItem, signIn, token, uniqueTitle } from "./support.ts";

const PREFIX = "app_equipment_register";
const ADMIN = "tenant_admin";

async function installed(request: APIRequestContext): Promise<boolean> {
  const data = await graphql<{ rows: { item: string }[] }>(
    request,
    "user.a",
    `{ rows: platform_menu_items(where: {app: {_eq: "equipment-register"}}, limit: 1) { item } }`,
  );
  return data.rows.length > 0;
}

/** Lời báo lỗi của Hasura khi user.a gửi câu này bằng vai trò user; rỗng khi qua. */
async function refusal(request: APIRequestContext, query: string, variables: object): Promise<string> {
  const response = await request.post("/v1/graphql", {
    headers: { Authorization: `Bearer ${await token(request, "user.a")}`, "X-Hasura-Role": "user" },
    data: { query, variables },
  });
  const body: { errors?: { message: string }[] } = await response.json();
  return body.errors?.map((error) => error.message).join("; ") ?? "";
}

/** Một thiết bị của xã Thanh Đông cho phiếu báo hỏng trỏ tới; trả mã phòng để dọn. */
async function device(request: APIRequestContext, code: string): Promise<{ room: string; device: string }> {
  const room = await graphql<{ row: { id: string } }>(
    request,
    "admin.a",
    `mutation($m: String!) { row: insert_${PREFIX}_phong_one(object: {ma: $m, ten: $m}) { id } }`,
    { m: code },
    ADMIN,
  );
  const made = await graphql<{ row: { id: string } }>(
    request,
    "admin.a",
    `mutation($p: uuid!, $m: String!) { row: insert_${PREFIX}_thiet_bi_one(object: {phong_id: $p, ma: $m, ten: $m}) {
      id } }`,
    { p: room.row.id, m: code },
    ADMIN,
  );
  return { room: room.row.id, device: made.row.id };
}

async function cleanUp(request: APIRequestContext, ids: { room: string; device: string }) {
  await graphql(
    request,
    "admin.a",
    `mutation($p: uuid!, $t: uuid!) {
      a: delete_${PREFIX}_bao_hong(where: {thiet_bi_id: {_eq: $t}}) { affected_rows }
      b: delete_${PREFIX}_thiet_bi(where: {id: {_eq: $t}}) { affected_rows }
      c: delete_${PREFIX}_phong(where: {id: {_eq: $p}}) { affected_rows } }`,
    { p: ids.room, t: ids.device },
    ADMIN,
  );
}

test("cán bộ không tự đặt trạng thái phiếu; người duyệt sửa phiếu của cán bộ, kể cả trạng thái", async ({
  browser,
  page,
  request,
}) => {
  test.skip(!(await installed(request)), "gói equipment-register chưa cài trên bản cài này");
  const code = uniqueTitle("e2e-tb").replaceAll(" ", "-");
  const ids = await device(request, code);
  try {
    const insert = `mutation($o: ${PREFIX}_bao_hong_insert_input!) { row: insert_${PREFIX}_bao_hong_one(object: $o) {
      id trang_thai } }`;
    const report = { thiet_bi_id: ids.device, tieu_de: code, mo_ta: "Hỏng màn hình", ngay_bao: "2026-12-05" };
    // Hasura không có cột trang_thai trong quyền thêm và sửa của user.
    expect(await refusal(request, insert, { o: { ...report, trang_thai: "xong" } })).toContain("trang_thai");
    const made = await graphql<{ row: { id: string; trang_thai: string } }>(request, "user.a", insert, { o: report });
    expect(made.row.trang_thai).toBe("moi");
    const update = `mutation($id: uuid!) { update_${PREFIX}_bao_hong_by_pk(pk_columns: {id: $id},
      _set: {trang_thai: "xong"}) { id } }`;
    expect(await refusal(request, update, { id: made.row.id })).toContain("trang_thai");

    // Biểu mẫu sửa của cán bộ không có ô trạng thái.
    await page.goto("/");
    await signIn(page, "user.a");
    await openMenuItem(page, "Phiếu báo hỏng");
    await page.getByRole("link", { name: code }).click();
    await page.getByRole("button", { name: "Sửa", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "Sửa phiếu báo hỏng" });
    await expect(dialog.getByLabel(/Mô tả hỏng hóc/)).toBeVisible();
    await expect(dialog.getByRole("combobox", { name: /Trạng thái/ })).toHaveCount(0);

    // Người duyệt thấy phiếu cán bộ lập trong danh mục và chuyển trạng thái.
    const manager = await browser.newPage();
    await manager.goto("/");
    await signIn(manager, "manager.a");
    await openMenuItem(manager, "Phiếu báo hỏng");
    await manager.getByRole("link", { name: code }).click();
    await manager.getByRole("button", { name: "Sửa", exact: true }).click();
    const form = manager.getByRole("dialog", { name: "Sửa phiếu báo hỏng" });
    await form.getByRole("combobox", { name: /Trạng thái/ }).click();
    await manager.getByRole("option", { name: "Đã sửa xong" }).click();
    await form.getByRole("button", { name: "Lưu" }).click();
    await expect(manager.getByText("Đã lưu.")).toBeVisible();
    await manager.close();
    const saved = await graphql<{ row: { trang_thai: string } }>(
      request,
      "admin.a",
      `query($id: uuid!) { row: ${PREFIX}_bao_hong_by_pk(id: $id) { trang_thai } }`,
      { id: made.row.id },
      ADMIN,
    );
    expect(saved.row.trang_thai).toBe("xong");
  } finally {
    await cleanUp(request, ids);
  }
});

test("trên trang trợ lý của gói, nút Chỉnh sửa nằm trên thanh của khung chat", async ({ page, request }) => {
  test.skip(!(await installed(request)), "gói equipment-register chưa cài trên bản cài này");
  await page.goto("/");
  await signIn(page, "admin.tinh");
  await openMenuItem(page, "Phiếu báo hỏng");
  await openMenuItem(page, "Trợ lý");
  const edit = page.getByRole("button", { name: "Chỉnh sửa", exact: true });
  const fresh = page.getByRole("button", { name: "Cuộc hội thoại mới" });
  await expect(edit).toBeVisible();
  const [a, b] = [await edit.boundingBox(), await fresh.boundingBox()];
  // Cùng một hàng với nút của màn hình chat, không đứng riêng phía trên.
  expect(Math.abs((a?.y ?? 0) - (b?.y ?? 100))).toBeLessThan(8);
});
