// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Gói vận hành hiện trường trên trình duyệt cỡ điện thoại: nhân viên mở phiếu công việc từ menu, cập nhật trạng thái
// bằng nút "Cập nhật" (ADR 0054), đính kèm ảnh hiện trường (ADR 0041), trang không cuộn ngang; bản đồ hiện điểm lắp
// đặt ở lớp của giai đoạn của nó, kèm ghi chú vị trí hư cấu. Chạy bằng tài khoản của tenant `dmt` khi bản cài có (mẫu
// cài dien-mat-troi, #244), không thì bằng tài khoản xã Thanh Đông, vì bộ cài nạp gói cho mọi tenant. Gói chưa cài
// (`make app-install APP=field-ops`) thì bài bỏ qua. Bài tự tạo và tự dọn dữ liệu nên không cần dữ liệu demo, trừ
// phiếu công tác: phiếu đã cấp không xóa được qua API (ADR 0107), nên bài phiếu công tác để lại phiếu của mình.

import { type APIRequestContext, expect, test } from "@playwright/test";
import { complete, dropInstance, graphql, openMenuItem, outcome, signIn, token, uniqueTitle } from "./support.ts";

const ADMIN = "tenant_admin";
const PREFIX = "app_field_ops";
// Pixel 7 của Playwright: bề rộng điện thoại phổ biến, cùng cỡ với dự án "mobile" của playwright.config.ts.
const PHONE = { width: 412, height: 915 };

/** Đuôi tên tài khoản demo: dmt khi bản cài có admin.dmt, không thì a (xã Thanh Đông). */
async function accountSuffix(request: APIRequestContext): Promise<string> {
  const response = await request.post("/auth/realms/mortise/protocol/openid-connect/token", {
    form: {
      grant_type: "password",
      client_id: "mortise-test",
      username: "admin.dmt",
      password: process.env.DEMO_USER_PASSWORD ?? "",
    },
  });
  return response.ok() ? "dmt" : "a";
}

async function installed(request: APIRequestContext, user: string): Promise<boolean> {
  const data = await graphql<{ rows: { item: string }[] }>(
    request,
    user,
    `{ rows: platform_menu_items(where: {app: {_eq: "field-ops"}}, limit: 1) { item } }`,
  );
  return data.rows.length > 0;
}

test("nhân viên cập nhật phiếu và đính kèm ảnh trên điện thoại; bản đồ hiện điểm theo giai đoạn", async ({
  page,
  request,
}) => {
  const suffix = await accountSuffix(request);
  const admin = `admin.${suffix}`;
  const user = `user.${suffix}`;
  test.skip(!(await installed(request, user)), "gói field-ops chưa cài trên bản cài này");

  const code = uniqueTitle("e2e-hien-truong").replaceAll(" ", "-");
  const siteName = `Điểm thử ${code}`;
  const title = `Thay công tơ ${code}`;
  let passed = false;
  try {
    await graphql(
      request,
      admin,
      `mutation($code: String!, $name: String!) {
        insert_${PREFIX}_customers_one(object: {code: $code, name: "Khách thử"}) { code }
        insert_${PREFIX}_sites_one(object: {code: $code, customer_code: $code, name: $name, status: "operating",
          latitude: 20.44, longitude: 106.41}) { code } }`,
      { code, name: siteName },
      ADMIN,
    );
    await graphql(
      request,
      user,
      `mutation($code: String!, $title: String!) { insert_${PREFIX}_work_orders_one(object: {code: $code,
        site_code: $code, kind: "repair", title: $title, assignee: "Kỹ thuật viên thử"}) { id } }`,
      { code, title },
    );

    await page.setViewportSize(PHONE);
    await page.goto("/");
    await signIn(page, user);
    await openMenuItem(page, "Phiếu công việc");
    await page.getByRole("textbox", { name: "Tìm" }).fill(code);
    await page.getByRole("button", { name: "Tìm" }).click();
    await page.getByRole("link", { name: code }).click();
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();

    await page.getByRole("button", { name: "Cập nhật", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "Cập nhật phiếu công việc" });
    await dialog.getByRole("combobox", { name: "Trạng thái" }).click();
    await page.getByRole("option", { name: "Đang làm" }).click();
    await dialog.getByRole("button", { name: "Lưu" }).click();
    await expect(page.getByText("Đã lưu phiếu công việc.")).toBeVisible();
    const saved = await graphql<{ rows: { status: string }[] }>(
      request,
      user,
      `query($code: String!) { rows: ${PREFIX}_work_orders(where: {code: {_eq: $code}}) { status } }`,
      { code },
    );
    expect(saved.rows).toEqual([{ status: "in_progress" }]);

    const photo = "anh-hien-truong.png";
    await page.locator('input[type="file"]').setInputFiles({
      name: photo,
      mimeType: "image/png",
      buffer: Buffer.from(`anh thu ${code}`),
    });
    await page.getByRole("textbox", { name: "Ghi chú" }).fill("Công tơ trước khi thay");
    await page.getByRole("button", { name: "Đính kèm ảnh, biên bản" }).click();
    await expect(page.getByText(`Tệp ${photo} đã được gắn vào dòng này.`)).toBeVisible();
    await expect(page.getByRole("cell", { name: "Công tơ trước khi thay" })).toBeVisible();
    // Tệp e2e biên dịch không có thư viện kiểu DOM, nên đọc kích thước qua globalThis.
    type Viewport = { innerWidth: number; document: { documentElement: { scrollWidth: number } } };
    const overflow = await page.evaluate(() => {
      const view = globalThis as unknown as Viewport;
      return view.document.documentElement.scrollWidth - view.innerWidth;
    });
    expect(overflow, "trang chi tiết phiếu không cuộn ngang trên điện thoại").toBeLessThanOrEqual(0);

    await openMenuItem(page, "Bản đồ điểm lắp đặt");
    await expect(page.getByRole("heading", { level: 1, name: "Bản đồ điểm lắp đặt" })).toBeVisible();
    await expect(
      page.getByRole("region", { name: "Đang vận hành" }).getByRole("row", { name: siteName }),
    ).toBeVisible();
    await expect(page.getByText("Khách hàng và vị trí điểm lắp đặt là hư cấu, chỉ để minh họa.")).toBeVisible();
    passed = true;
  } finally {
    // Phiếu kéo theo dòng ảnh (CASCADE); điểm và khách hàng giữ nhau bằng RESTRICT nên xóa theo thứ tự.
    let problem = "";
    try {
      await graphql(
        request,
        admin,
        `mutation($code: String!) {
          delete_${PREFIX}_work_orders(where: {code: {_eq: $code}}) { affected_rows }
          delete_${PREFIX}_sites(where: {code: {_eq: $code}}) { affected_rows }
          delete_${PREFIX}_customers(where: {code: {_eq: $code}}) { affected_rows } }`,
        { code },
        ADMIN,
      );
    } catch (error) {
      problem = error instanceof Error ? error.message : String(error);
    }
    // Bài đã hỏng thì lỗi gốc là lỗi cần đọc: lỗi dọn khi đó chỉ in ra.
    if (passed) expect(problem, "dọn dữ liệu kiểm thử").toBe("");
    else if (problem) console.warn(`Dọn dữ liệu kiểm thử chưa xong: ${problem}`);
  }
});

// Phiếu công tác an toàn điện (ADR 0107). Phiếu đã cấp không xóa được qua API, nên bài dùng một điểm và thiết bị cố
// định E2E-PCT, tạo một lần rồi giữ lại; mỗi lần chạy thêm một phiếu có số riêng.
const PERMIT_SITE = "E2E-PCT";

async function permitSite(request: APIRequestContext, admin: string) {
  const found = await graphql<{ rows: { code: string }[] }>(
    request,
    admin,
    `query($code: String!) { rows: ${PREFIX}_sites(where: {code: {_eq: $code}}) { code } }`,
    { code: PERMIT_SITE },
    ADMIN,
  );
  if (found.rows.length > 0) return;
  await graphql(
    request,
    admin,
    `mutation($code: String!) {
      insert_${PREFIX}_customers_one(object: {code: $code, name: "Khách thử phiếu công tác"}) { code }
      insert_${PREFIX}_sites_one(object: {code: $code, customer_code: $code, name: "Điểm thử phiếu công tác",
        status: "operating"}) { code }
      insert_${PREFIX}_devices_one(object: {site_code: $code, code: "CT", kind: "meter",
        device_name: "e2e-pct-meter"}) { code } }`,
    { code: PERMIT_SITE },
    ADMIN,
  );
}

/** Việc của một bước trong hồ sơ phiếu công tác mà tài khoản thấy trên bảng việc. */
async function permitTask(request: APIRequestContext, username: string, permitId: string, step: string) {
  const response = await request.get("/v1/workflow/tasks", {
    headers: { Authorization: `Bearer ${await token(request, username)}` },
  });
  expect(response.ok(), `GET /v1/workflow/tasks với ${username}`).toBeTruthy();
  const tasks: { id: string; step: string; process: string; processInstanceId: string; variables: object }[] =
    await response.json();
  return tasks.find(
    (task) =>
      task.process === "work-permit" &&
      task.step === step &&
      (task.variables as { permitId?: string }).permitId === permitId,
  );
}

test("người cấp phiếu giao phiếu công tác, người cho phép cho vào làm, phiếu được khóa và niêm phong", async ({
  browser,
  page,
  request,
}) => {
  const suffix = await accountSuffix(request);
  const admin = `admin.${suffix}`;
  const user = `user.${suffix}`;
  const manager = `manager.${suffix}`;
  test.skip(!(await installed(request, user)), "gói field-ops chưa cài trên bản cài này");

  await permitSite(request, admin);
  const code = uniqueTitle("PCT-e2e").replaceAll(" ", "-");
  const work = `Kiểm tra công tơ ${code}`;
  const issued = await graphql<{ row: { id: string } }>(
    request,
    manager,
    `mutation($code: String!, $site: String!, $work: String!) { row: insert_${PREFIX}_work_permits_one(object: {
      code: $code, site_code: $site, device_code: "CT", work_content: $work, scope: "Hộp công tơ",
      work_condition: "near_live", safety_measures: "Cắt áp tô mát sau công tơ, treo biển", work_unit: "Tổ thử",
      issuer_name: "Người cấp thử", allower_name: "Người cho phép thử", leader_name: "Người chỉ huy thử",
      members: "Người thử", planned_from: "2026-12-15T07:30:00+07:00",
      planned_to: "2026-12-15T11:30:00+07:00"}) { id } }`,
    { code, site: PERMIT_SITE, work },
    "manager",
  );
  const permitId = issued.row.id;
  let instance = "";
  try {
    await page.goto("/");
    await signIn(page, manager);
    await openMenuItem(page, "Phiếu công tác");
    await page.getByRole("textbox", { name: "Tìm" }).fill(code);
    await page.getByRole("button", { name: "Tìm" }).click();
    // Cột tiến độ đọc hồ sơ từ workflow-api (ADR 0110): phiếu vừa lập chưa có hồ sơ. Tìm theo số phiếu chỉ còn dòng này.
    await expect(page.getByText("Chưa giao", { exact: true })).toBeVisible();
    await page.getByRole("link", { name: code }).click();
    await expect(page.getByRole("heading", { level: 1, name: code })).toBeVisible();
    // Thiết bị thử không gửi số đo: khối số đo hiện câu của gói, không lộ số đo của đơn vị khác.
    await expect(page.getByText("Thiết bị tại nơi làm việc chưa gửi số đo.", { exact: false })).toBeVisible();
    await page.getByRole("button", { name: "Giao phiếu cho người cho phép" }).click();
    await page.getByRole("dialog").getByRole("button", { name: "Gửi" }).click();
    await expect(page.getByText("Đã gửi: Giao phiếu cho người cho phép")).toBeVisible();

    const allow = await permitTask(request, user, permitId, "allow");
    expect(allow, "bước cho phép tới bảng việc của nhân viên").toBeTruthy();
    instance = allow?.processInstanceId ?? "";
    expect(
      await complete(request, manager, allow?.id ?? "", { allowed: true, allow_note: "x" }),
      "người lập không tự duyệt",
    ).toBe(403);
    // Giao cho một người (ADR 0111): người cấp phiếu không chọn được người cho phép của chính phiếu mình,
    // nhân viên có vai trò của bước thì được, và người cấp phiếu không có trong danh sách người nhận.
    const people = async (username: string) =>
      request.get(`/v1/workflow/tasks/${allow?.id}/people`, {
        headers: { Authorization: `Bearer ${await token(request, username)}` },
      });
    expect((await people(manager)).status(), "người lập không chọn người duyệt").toBe(403);
    const listed = await people(user);
    expect(listed.status()).toBe(200);
    expect(((await listed.json()) as { people: { name: string }[] }).people.length).toBeGreaterThan(0);

    // Người cho phép làm trên giao diện, phiên trình duyệt riêng.
    const { baseURL, locale } = test.info().project.use;
    const allower = await (await browser.newContext({ baseURL, locale })).newPage();
    await allower.goto("/");
    await signIn(allower, user);
    // Chờ trang chủ vẽ xong để lượt đăng nhập kết thúc trước khi đổi địa chỉ, như tasks.spec.ts.
    await expect(allower.getByRole("heading", { level: 1, name: "Trang chủ" })).toBeVisible();
    await allower.goto(`/tasks/${allow?.id}`);
    await expect(allower.getByRole("heading", { level: 1, name: work })).toBeVisible();
    // Chi tiết phiếu và khối số đo hiện ngay trên màn hình việc (record.show, ADR 0111), không phải mở trang khác.
    const permit = allower.getByRole("region", { name: "Phiếu công tác" });
    await expect(permit.getByRole("heading", { level: 2, name: `Phiếu công tác: ${code}` })).toBeVisible();
    await expect(permit.getByText("Thiết bị tại nơi làm việc chưa gửi số đo.", { exact: false })).toBeVisible();
    await expect(
      allower.getByRole("region", { name: "Người làm" }).getByRole("button", { name: "Nhận việc" }),
    ).toBeVisible();
    await allower.getByLabel(/Biện pháp an toàn đã làm/).fill("Đã cắt áp tô mát, treo biển");
    await allower.getByRole("button", { name: "Cho phép vào làm việc" }).click();
    await expect(allower).toHaveURL(/\/tasks$/);
    await allower.context().close();

    for (const [step, variables] of [
      ["receive", { received: true, receive_note: "Đã nhận" }],
      ["finish", { withdrawn: true, finish_note: "Đã rút hết người" }],
      ["lock", { locked: true, lock_note: "Đã kiểm tra" }],
    ] as const) {
      const task = await permitTask(request, user, permitId, step);
      expect(await complete(request, user, task?.id ?? "", variables), `bước ${step}`).toBe(204);
    }
    const review = await permitTask(request, manager, permitId, "review");
    expect(await complete(request, manager, review?.id ?? "", { reviewed: true }), "bước review").toBe(204);
    const status = await outcome(request, manager, instance);
    expect(status).toMatchObject({ ended: true, outcome: "closed" });
    expect((status as { seal?: { hash?: string } }).seal?.hash, "hồ sơ đã khóa có băm niêm phong").toBeTruthy();
    instance = "";
    await openMenuItem(page, "Phiếu công tác");
    await page.getByRole("textbox", { name: "Tìm" }).fill(code);
    await page.getByRole("button", { name: "Tìm" }).click();
    await expect(page.getByRole("link", { name: code })).toBeVisible();
    await expect(page.getByText("Đã khóa", { exact: true })).toBeVisible();
  } finally {
    // Hồ sơ dừng giữa chừng thì xóa ở Flowable để bảng việc demo không tích việc; phiếu ở lại vì không xóa được.
    if (instance) await dropInstance(request, instance);
  }
});
