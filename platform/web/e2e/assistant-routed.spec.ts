// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình hỏi chung của trợ lý (ADR 0099): cán bộ mở mục mẫu "Hỏi chung mẫu" của lõi, bấm một câu mẫu dữ liệu và thấy
// bảng văn bản mẫu, rồi gõ một câu ngoài văn bản mẫu trên cùng màn hình và thấy lời từ chối của đường văn bản kèm nút
// đổi sang dữ liệu. Không bước nào cần mô hình: câu mẫu dữ liệu chạy câu truy vấn viết sẵn, câu gõ đi đường văn bản
// (không dịch ý định vì lõi không có lớp ngữ nghĩa) và bị từ chối ở bước tìm. Cần `make seed`.

import { expect, test } from "@playwright/test";
import { openMenuItem, sampleMenuHidden, signIn } from "./support.ts";

test.skip(sampleMenuHidden(), "Bản cài tắt nhóm Mẫu thử của lõi (MORTISE_SAMPLE_MENU=hidden)");

test("một màn hình cho câu hỏi dữ liệu và câu hỏi văn bản", async ({ page }) => {
  await page.goto("/");
  await signIn(page, "user.a");
  await openMenuItem(page, "Hỏi chung mẫu");
  await expect(page.getByRole("heading", { level: 1, name: "Trợ lý" })).toBeVisible();

  await page.getByRole("button", { name: "Đơn vị mình có những văn bản mẫu nào?" }).click();
  await expect(page.getByRole("heading", { name: "Số liệu" })).toBeVisible();
  await expect(page.getByRole("table").getByRole("columnheader", { name: "Tên văn bản" })).toBeVisible();

  await page.getByRole("textbox", { name: "Câu hỏi" }).fill("Lương cơ sở hiện nay là bao nhiêu?");
  await page.getByRole("button", { name: "Hỏi", exact: true }).click();

  await expect(page.getByText(/^Đã hỏi trong văn bản:/)).toBeVisible();
  await expect(page.getByRole("alert").filter({ hasText: "Trợ lý không trả lời" })).toContainText(
    "Không tìm thấy đoạn nào",
  );
  await expect(page.getByRole("heading", { name: "Số liệu" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Hỏi trong dữ liệu" })).toBeVisible();
});
