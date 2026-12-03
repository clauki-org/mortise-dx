// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Gói công văn trên trình duyệt (ADR 0106). Văn bản đến: văn thư xã Thanh Đông mở văn bản trong "Văn bản đến", bấm
// "Trình lãnh đạo"; lãnh đạo bút phê giao cán bộ kèm hạn (qua API, như bảng việc gửi); cán bộ thấy việc "Xử lý văn bản
// đến" trên trang chủ và mở được; hoàn thành thì hồ sơ kết thúc, được niêm phong. Văn bản đi: lãnh đạo không phát hành
// bản nháp của mình, phát hành bản nháp của cán bộ; trang chi tiết hiện số và ký hiệu ghép theo cấu hình của xã. Gói
// chưa cài (`make app-install APP=correspondence`) thì bài bỏ qua. Bài tự tạo loại văn bản thử bằng quản trị xã và tự
// dọn; chữ viết tắt của xã chỉ tạo khi chưa có, và được xóa lại.

import { type APIRequestContext, expect, test } from "@playwright/test";
import { complete, graphql, openMenuItem, outcome, signIn, subOf, taskOf, token, uniqueTitle } from "./support.ts";

const ADMIN = "tenant_admin";
const PREFIX = "app_correspondence";

async function installed(request: APIRequestContext): Promise<boolean> {
  const data = await graphql<{ rows: { item: string }[] }>(
    request,
    "user.a",
    `{ rows: platform_menu_items(where: {app: {_eq: "correspondence"}}, limit: 1) { item } }`,
  );
  return data.rows.length > 0;
}

/** Ngày theo giờ UTC, dạng YYYY-MM-DD, cách hôm nay `days` ngày. */
const dayOffset = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);

test("văn thư trình văn bản đến, lãnh đạo bút phê, cán bộ xử lý; văn bản đi không do người lập tự phát hành", async ({
  page,
  request,
}) => {
  test.skip(!(await installed(request)), "gói correspondence chưa cài trên bản cài này");
  const code = uniqueTitle("e2e-cv").replaceAll(" ", "-");
  const summary = `Văn bản đến thử ${code}`;
  const number = 800000 + Math.floor(Math.random() * 90000);
  let ownSettings = false;
  try {
    await graphql(
      request,
      "admin.a",
      `mutation($c: String!) { insert_${PREFIX}_doc_types_one(object: {code: $c, label: "Loại thử", abbreviation: "E2E"})
        { code } }`,
      { c: code },
      ADMIN,
    );
    const settings = await graphql<{ rows: { org_code: string }[] }>(
      request,
      "admin.a",
      `{ rows: ${PREFIX}_settings { org_code } }`,
      {},
      ADMIN,
    );
    let orgCode = settings.rows[0]?.org_code;
    if (!orgCode) {
      orgCode = "E2E";
      ownSettings = true;
      await graphql(
        request,
        "admin.a",
        `mutation { insert_${PREFIX}_settings_one(object: {org_code: "E2E"}) { org_code } }`,
        {},
        ADMIN,
      );
    }
    const created = await graphql<{ row: { id: string } }>(
      request,
      "user.a",
      `mutation($n: Int!, $d: date!, $t: String!, $s: String!) { row: insert_${PREFIX}_incoming_one(object: {
        arrival_no: $n, received_on: $d, sender: "Nơi gửi thử", type_code: $t, summary: $s}) { id } }`,
      { n: number, d: dayOffset(0), t: code, s: summary },
    );
    const incomingId = created.row.id;

    // Văn thư trình trên giao diện.
    await page.goto("/");
    await signIn(page, "user.a");
    await openMenuItem(page, "Văn bản đến");
    await page.getByRole("textbox", { name: "Tìm" }).fill(code);
    await page.getByRole("button", { name: "Tìm" }).click();
    await page.getByRole("link", { name: summary }).click();
    await expect(page.getByRole("heading", { level: 1, name: summary })).toBeVisible();
    await page.getByRole("button", { name: "Trình lãnh đạo" }).click();
    const dialog = page.getByRole("dialog", { name: "Trình lãnh đạo" });
    await dialog.getByRole("button", { name: "Gửi" }).click();
    await expect(page.getByText("Đã gửi: Trình lãnh đạo")).toBeVisible();

    // Lãnh đạo bút phê: tìm hồ sơ theo biến incomingId trên bảng việc của lãnh đạo.
    const leaderTasks = await request.get("/v1/workflow/tasks", {
      headers: { Authorization: `Bearer ${await token(request, "manager.a")}` },
    });
    const instance = (
      (await leaderTasks.json()) as { processInstanceId: string; variables: Record<string, unknown> }[]
    ).find((task) => task.variables.incomingId === incomingId)?.processInstanceId as string;
    expect(instance, "lãnh đạo thấy việc bút phê").toBeTruthy();
    const due = dayOffset(3);
    expect(
      await complete(request, "manager.a", await taskOf(request, "manager.a", instance), {
        directive: "Giao cán bộ báo cáo",
        handlerRole: "user",
        dueOn: due,
        assigned: true,
      }),
    ).toBe(204);

    // Cán bộ thấy việc xử lý trên trang chủ và mở được văn bản.
    await page.goto("/");
    await page.getByRole("link", { name: summary }).first().click();
    await expect(page.getByText("Giao cán bộ báo cáo")).toBeVisible();
    expect(
      await complete(request, "user.a", await taskOf(request, "user.a", instance), {
        result: "Đã báo cáo",
        handled: true,
      }),
    ).toBe(204);
    const done = await outcome(request, "user.a", instance);
    expect(done).toMatchObject({ ended: true, outcome: "handled" });
    expect(done.seal?.hash).toMatch(/^[0-9a-f]{64}$/);

    // Văn bản đi: người lập không tự phát hành, chặn ở quyền Hasura.
    const draft = async (username: string, text: string) =>
      (
        await graphql<{ row: { id: string } }>(
          request,
          username,
          `mutation($t: String!, $s: String!) { row: insert_${PREFIX}_outgoing_one(object: {type_code: $t, summary: $s,
            recipients: "Nơi nhận thử"}) { id } }`,
          { t: code, s: text },
        )
      ).row.id;
    const issue = (id: string) =>
      graphql<{ result: { affected_rows: number } }>(
        request,
        "manager.a",
        `mutation($id: uuid!, $n: Int!, $d: date!) { result: update_${PREFIX}_outgoing(where: {id: {_eq: $id}},
          _set: {status: "issued", number: $n, issued_on: $d}) { affected_rows } }`,
        { id, n: number, d: dayOffset(0) },
        "manager",
      );
    const own = await draft("manager.a", `Văn bản đi của lãnh đạo ${code}`);
    expect((await issue(own)).result.affected_rows, "lãnh đạo không phát hành bản nháp của mình").toBe(0);
    const outgoingSummary = `Văn bản đi thử ${code}`;
    const staff = await draft("user.a", outgoingSummary);
    expect((await issue(staff)).result.affected_rows).toBe(1);
    const issued = await graphql<{ row: { signer_id: string } }>(
      request,
      "user.a",
      `query($id: uuid!) { row: ${PREFIX}_outgoing_by_pk(id: $id) { signer_id } }`,
      { id: staff },
    );
    expect(issued.row.signer_id).toBe(await subOf(request, "manager.a"));

    await openMenuItem(page, "Văn bản đi");
    await page.getByRole("textbox", { name: "Tìm" }).fill(code);
    await page.getByRole("button", { name: "Tìm" }).click();
    await page.getByRole("link", { name: outgoingSummary }).click();
    await expect(page.getByText(`${number}/E2E-${orgCode}`)).toBeVisible();
  } finally {
    await graphql(
      request,
      "admin.a",
      `mutation($c: String!) {
        delete_${PREFIX}_outgoing(where: {type_code: {_eq: $c}}) { affected_rows }
        delete_${PREFIX}_incoming(where: {type_code: {_eq: $c}}) { affected_rows }
        delete_${PREFIX}_doc_types(where: {code: {_eq: $c}}) { affected_rows } }`,
      { c: code },
      ADMIN,
    ).catch((error) => console.warn(`Dọn dữ liệu thử chưa xong: ${error}`));
    if (ownSettings) {
      await graphql(
        request,
        "admin.a",
        `mutation { delete_${PREFIX}_settings(where: {}) { affected_rows } }`,
        {},
        ADMIN,
      ).catch((error) => console.warn(`Dọn chữ viết tắt thử chưa xong: ${error}`));
    }
  }
});
