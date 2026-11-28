// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Gói ổ đĩa đơn vị trên trình duyệt: cán bộ xã Thanh Đông mở một thư mục mở từ menu "Ổ đĩa đơn vị", thêm tài liệu bằng
// nút thêm dòng con, tải bản tệp lên ở màn hình chi tiết của tài liệu (detail.documents, ADR 0041) rồi tải về đúng nội
// dung; người khác cùng xã (lãnh đạo) tải về được tệp đó; cán bộ xã Thanh Tây không thấy dòng nối và nhận 404 với mã
// tệp. Gói chưa cài (`make app-install APP=drive`) thì bài bỏ qua. Bài tự tạo thư mục thử qua GraphQL bằng quản trị xã
// Thanh Đông và tự dọn: tài liệu là bản nháp nên quản trị xóa được, kéo theo dòng nối; tệp vẫn còn ở core.files.

import { type APIRequestContext, expect, type Page, test } from "@playwright/test";
import { graphql, openMenuItem, signIn, token, uniqueTitle } from "./support.ts";

const ADMIN = "tenant_admin";
const PREFIX = "app_drive";
const FILE = "quy-trinh-tiep-nhan.pdf";

async function installed(request: APIRequestContext): Promise<boolean> {
  const data = await graphql<{ rows: { item: string }[] }>(
    request,
    "user.a",
    `{ rows: platform_menu_items(where: {app: {_eq: "drive"}}, limit: 1) { item } }`,
  );
  return data.rows.length > 0;
}

/** Bấm tên tệp và đọc tệp trình duyệt lưu về: tên khi lưu và nội dung. */
async function download(page: Page) {
  const saved = page.waitForEvent("download");
  await page.getByRole("button", { name: FILE }).click();
  const file = await saved;
  const chunks: Buffer[] = [];
  for await (const chunk of await file.createReadStream()) chunks.push(chunk as Buffer);
  return { name: file.suggestedFilename(), body: Buffer.concat(chunks).toString("utf8") };
}

async function linkedFiles(request: APIRequestContext, username: string, documentId: string) {
  const data = await graphql<{ rows: { file_id: string }[] }>(
    request,
    username,
    `query($d: uuid!) { rows: ${PREFIX}_document_files(where: {document_id: {_eq: $d}}) { file_id } }`,
    { d: documentId },
  );
  return data.rows.map((row) => row.file_id);
}

test("cán bộ xã Thanh Đông thêm tài liệu, tải bản tệp lên; người cùng xã tải về, xã Thanh Tây nhận 404", async ({
  page,
  request,
}) => {
  test.skip(!(await installed(request)), "gói drive chưa cài trên bản cài này");
  const code = uniqueTitle("e2e-o-dia").replaceAll(" ", "-");
  const folderName = `Thư mục thử ${code}`;
  const title = `Quy trình tiếp nhận ${code}`;
  const content = `%PDF-1.4\n% Quy trinh tiep nhan ${code}\n%%EOF\n`;
  try {
    await graphql(
      request,
      "admin.a",
      `mutation($code: String!, $name: String!) { insert_${PREFIX}_folders_one(object: {code: $code, name: $name,
        kind: "open"}) { code } }`,
      { code, name: folderName },
      ADMIN,
    );

    await page.goto("/");
    await signIn(page, "user.a");
    await openMenuItem(page, "Ổ đĩa đơn vị");
    await page.getByRole("textbox", { name: "Tìm" }).fill(code);
    await page.getByRole("button", { name: "Tìm" }).click();
    await page.getByRole("link", { name: folderName }).click();
    await expect(page.getByRole("heading", { level: 1, name: folderName })).toBeVisible();

    await page.getByRole("button", { name: "Thêm tài liệu" }).click();
    const dialog = page.getByRole("dialog", { name: "Thêm tài liệu vào thư mục" });
    await dialog.getByRole("textbox", { name: "Tên tài liệu" }).fill(title);
    await dialog.getByRole("button", { name: "Thêm", exact: true }).click();
    await expect(page.getByText("Đã thêm tài liệu; mở tài liệu ở bảng bên dưới để tải tệp lên.")).toBeVisible();
    await page.getByRole("link", { name: title }).click();
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Các bản của tài liệu" })).toBeVisible();

    await page.locator('input[type="file"]').setInputFiles({
      name: FILE,
      mimeType: "application/pdf",
      buffer: Buffer.from(content),
    });
    await page.getByRole("textbox", { name: "Ghi chú" }).fill("Bản 1");
    await page.getByRole("button", { name: "Tải lên bản mới" }).click();
    await expect(page.getByText(`Tệp ${FILE} đã được gắn vào dòng này.`)).toBeVisible();
    await expect(page.getByRole("cell", { name: "Bản 1" })).toBeVisible();
    expect(await download(page)).toEqual({ name: FILE, body: content });

    const documents = await graphql<{ rows: { id: string; status: string; created_by_name: string }[] }>(
      request,
      "user.a",
      `query($f: String!) { rows: ${PREFIX}_documents(where: {folder_code: {_eq: $f}}) { id status created_by_name } }`,
      { f: code },
    );
    expect(documents.rows.map(({ status, created_by_name }) => [status, created_by_name])).toEqual([
      ["draft", "user.a"],
    ]);
    const documentId = documents.rows[0]?.id as string;
    const linked = await linkedFiles(request, "user.a", documentId);
    expect(linked, "một bản tệp sau khi tải lên").toHaveLength(1);
    const fileId = linked[0] as string;

    // Người khác cùng xã: thấy dòng nối và tải về đúng nội dung qua cổng.
    expect(await linkedFiles(request, "manager.a", documentId)).toEqual([fileId]);
    const same = { Authorization: `Bearer ${await token(request, "manager.a")}` };
    const fetched = await request.get(`/v1/files/${fileId}/content`, { headers: same });
    expect(fetched.status(), "lãnh đạo xã Thanh Đông tải tệp").toBe(200);
    expect(await fetched.text()).toBe(content);

    expect(await linkedFiles(request, "user.b", documentId), "xã Thanh Tây không thấy dòng nối").toEqual([]);
    const other = { Authorization: `Bearer ${await token(request, "user.b")}` };
    expect((await request.get(`/v1/files/${fileId}`, { headers: other })).status(), "xã Thanh Tây: thông tin tệp").toBe(
      404,
    );
    expect(
      (await request.get(`/v1/files/${fileId}/content`, { headers: other })).status(),
      "xã Thanh Tây: nội dung",
    ).toBe(404);
  } finally {
    // Bản nháp xóa được bằng quản trị, kéo theo dòng nối (CASCADE); thư mục trống thì xóa được.
    await graphql(
      request,
      "admin.a",
      `mutation($code: String!) {
        delete_${PREFIX}_documents(where: {folder_code: {_eq: $code}}) { affected_rows }
        delete_${PREFIX}_folders(where: {code: {_eq: $code}}) { affected_rows } }`,
      { code },
      ADMIN,
    ).catch((error) => console.warn(`Dọn thư mục thử chưa xong: ${error}`));
  }
});
