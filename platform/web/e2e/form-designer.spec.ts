// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trình thiết kế biểu mẫu (ADR 0096), qua biểu mẫu "Tạo thư mục của tôi" của gói Ổ đĩa đơn vị: quản trị tỉnh (quản trị
// org) thêm một trường tùy chỉnh kiểu ngày, tạo phần "Kiểm tra", đưa trường vào phần đó bằng nút (đường bàn phím, không
// kéo chuột), đặt bắt buộc rồi lưu; cán bộ xã Thanh Đông thấy trường trong phần đó và không gửi được khi bỏ trống.
// Phần chỉnh của mục và trường thử (mã tiền tố e2e_fd_) được dọn trước và sau bài: phần chỉnh bắt buộc còn sót lại sẽ
// chặn mọi người trong tỉnh tạo thư mục. Cần gói drive đã cài.

import { type APIRequestContext, expect, test } from "@playwright/test";
import { graphql, sidebar, signIn } from "./support.ts";

const ADMIN = "admin.tinh";
const SOURCE = "app_drive_folders";
const FORM_PATH = "/apps/drive/my-folder";

async function restoreDefaults(request: APIRequestContext) {
  await graphql(
    request,
    ADMIN,
    `mutation { delete_platform_config_overrides(where: {app: {_eq: "drive"}, item: {_eq: "my-folder"}}) { affected_rows } }`,
    {},
    "tenant_admin",
  );
  await graphql(
    request,
    ADMIN,
    `mutation($s: String!, $p: String!) { delete_platform_custom_fields(where: {source: {_eq: $s}, code: {_like: $p}}) { affected_rows } }`,
    // Dấu gạch dưới là ký tự đại diện của LIKE; thoát để chỉ khớp đúng tiền tố.
    { s: SOURCE, p: "e2e\\_fd\\_%" },
    "tenant_admin",
  );
}

test("quản trị tỉnh thêm trường ngày vào một phần, đặt bắt buộc; cán bộ xã thấy trường và không gửi được khi bỏ trống", async ({
  page,
  browser,
  request,
}) => {
  const run = Date.now().toString(36);
  const code = `e2e_fd_${run}`;
  const label = `Ngày kiểm ${run}`;
  await restoreDefaults(request);
  try {
    await page.goto("/");
    await signIn(page, ADMIN);
    // Chờ về lại ứng dụng sau đăng nhập; đi tiếp ngay thì lệnh goto cắt ngang bước nhận token và trang về màn chào.
    await expect(sidebar(page)).toBeVisible();
    await page.goto(FORM_PATH);
    await page.getByRole("link", { name: "Thiết kế biểu mẫu" }).click();
    await expect(page.getByRole("heading", { level: 1, name: /^Thiết kế biểu mẫu/ })).toBeVisible();

    // Trường tùy chỉnh mới ghi ngay và đứng cuối biểu mẫu.
    await page.getByRole("button", { name: "+ Trường tùy chỉnh" }).click();
    const fields = page.getByRole("region", { name: "Trường tùy chỉnh" });
    await fields.getByRole("textbox", { name: "Mã" }).fill(code);
    await fields.getByRole("textbox", { name: "Nhãn" }).fill(label);
    await fields.getByRole("combobox", { name: "Kiểu" }).click();
    await page.getByRole("option", { name: "Ngày" }).click();
    await fields.getByRole("button", { name: "Thêm trường" }).click();
    await expect(fields.getByText(`Đã thêm trường "${label}".`)).toBeVisible();

    await page.getByRole("textbox", { name: "Tên phần mới" }).fill("Kiểm tra");
    await page.getByRole("button", { name: "Thêm phần" }).click();
    await page
      .getByRole("region", { name: "Không thuộc phần nào" })
      .getByRole("button", { name: label, exact: true })
      .click();
    const props = page.getByRole("region", { name: "Thuộc tính" });
    await props.getByRole("combobox", { name: "Phần" }).click();
    await page.getByRole("option", { name: "Kiểm tra" }).click();
    await props.getByRole("checkbox", { name: "Bắt buộc" }).check();
    await expect(
      page.getByRole("region", { name: "Kiểm tra" }).getByRole("button", { name: label, exact: true }),
    ).toBeVisible();

    // Bản xem trước vẽ đúng biểu mẫu sẽ lưu: trường nằm trong khung "Kiểm tra".
    const preview = page.getByRole("region", { name: "Xem trước" });
    await expect(preview.getByRole("group", { name: "Kiểm tra" })).toContainText(label);

    const save = page.getByRole("region", { name: "Lưu thiết kế" });
    await save.getByRole("button", { name: "Lưu" }).click();
    await expect(save.getByRole("status")).toHaveText(/^Đã lưu \d+ thay đổi\.$/);

    const { baseURL, locale } = test.info().project.use;
    const context = await browser.newContext({ baseURL, locale });
    try {
      const officer = await context.newPage();
      await officer.goto("/");
      await signIn(officer, "user.a");
      await expect(sidebar(officer)).toBeVisible();
      await officer.goto(FORM_PATH);
      const section = officer.getByRole("group", { name: "Kiểm tra" });
      await expect(section).toContainText(label);
      await officer.getByRole("textbox", { name: "Mã thư mục" }).fill(`e2e-fd-${run}`);
      await officer.getByRole("textbox", { name: "Tên thư mục" }).fill(`Thư mục thử ${run}`);
      await officer.getByRole("button", { name: "Tạo", exact: true }).click();
      await expect(section.getByText("Bắt buộc nhập")).toBeVisible();
      await expect(officer.getByText("Đã tạo thư mục riêng.")).toHaveCount(0);
    } finally {
      await context.close();
    }
  } finally {
    await restoreDefaults(request).catch((error) => console.warn(`Về mặc định chưa xong: ${error}`));
  }
});
