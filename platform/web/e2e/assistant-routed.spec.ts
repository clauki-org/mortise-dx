// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình hỏi chung của trợ lý (ADR 0099) trên mục mẫu "Hỏi chung mẫu" của lõi. Bài đầu bấm một câu mẫu dữ liệu, thấy
// bảng văn bản mẫu và câu truy vấn đã chạy sau "Xem câu truy vấn" (ADR 0027), rồi gõ một câu ngoài văn bản mẫu và thấy
// lời từ chối của đường văn bản, không câu trích nào, kèm nút đổi sang dữ liệu. Không bước nào cần mô hình: câu mẫu dữ
// liệu chạy câu truy vấn viết sẵn, câu gõ đi đường văn bản (không dịch ý định vì lõi không có lớp ngữ nghĩa) và bị từ
// chối ở bước tìm. Bài thứ hai đổi câu đó sang đường dữ liệu (ADR 0034): có mô hình thì hiện dòng ghi mô hình đã viết
// câu (kết quả hay lời từ chối đều được, độ đúng đo bằng bộ câu hỏi riêng); chưa có thì hiện thông điệp chỉ cách bật.
// Cần `make seed`.

import { expect, type Page, test } from "@playwright/test";
import { openMenuItem, sampleMenuHidden, signIn } from "./support.ts";

test.skip(sampleMenuHidden(), "Bản cài tắt nhóm Mẫu thử của lõi (MORTISE_SAMPLE_MENU=hidden)");

const OUTSIDE = "Lương cơ sở hiện nay là bao nhiêu?";

/** Gõ câu ngoài văn bản mẫu; đường văn bản từ chối ở bước tìm, trước khi gọi mô hình. */
async function askOutside(page: Page) {
  await page.getByRole("textbox", { name: "Câu hỏi" }).fill(OUTSIDE);
  await page.getByRole("button", { name: "Hỏi", exact: true }).click();
  await expect(page.getByText(/^Đã hỏi trong văn bản:/)).toBeVisible();
  await expect(page.getByRole("alert").filter({ hasText: "Trợ lý không trả lời" })).toContainText(
    "Không tìm thấy đoạn nào",
  );
}

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await signIn(page, "user.a");
  await openMenuItem(page, "Hỏi chung mẫu");
  await expect(page.getByRole("heading", { level: 1, name: "Trợ lý" })).toBeVisible();
});

test("một màn hình cho câu mẫu dữ liệu và câu hỏi văn bản", async ({ page }) => {
  await page.getByRole("button", { name: "Đơn vị mình có những văn bản mẫu nào?" }).click();
  await expect(page.getByRole("heading", { name: "Số liệu" })).toBeVisible();
  const table = page.getByRole("table");
  await expect(table.getByRole("columnheader", { name: "Tên văn bản" })).toBeVisible();
  await expect(table.getByRole("cell", { name: "Quy chế mẫu về đặt phòng họp (hư cấu)" })).toBeVisible();
  // Câu truy vấn là mã kỹ thuật, thu sau "Xem câu truy vấn"; một lần bấm là đọc được.
  await expect(page.getByRole("heading", { name: "Câu truy vấn đã chạy" })).toBeHidden();
  await page.getByText("Xem câu truy vấn", { exact: true }).click();
  await expect(page.getByRole("heading", { name: "Câu truy vấn đã chạy" })).toBeVisible();
  await expect(page.getByText("platform_knowledge_documents(where:")).toBeVisible();

  await askOutside(page);
  await expect(page.getByRole("heading", { name: "Căn cứ" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Số liệu" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Hỏi trong dữ liệu" })).toBeVisible();
});

test("đổi sang dữ liệu: mô hình viết câu truy vấn, hay thông điệp chỉ cách bật mô hình", async ({ page }) => {
  // Mô hình trên CPU có thể mất tới ASSISTANT_TIMEOUT_SECONDS cho hai lượt viết; cổng chờ tối đa 200 giây.
  test.setTimeout(200_000);
  await askOutside(page);
  // Cuộc hội thoại mới: câu đổi đường không thành câu hỏi tiếp, nên mô hình không phải viết lại câu trước khi hỏi.
  await page.getByRole("button", { name: "Cuộc hội thoại mới" }).click();
  await page.getByRole("button", { name: "Hỏi trong dữ liệu" }).click();

  // Dòng "Câu truy vấn do ... viết" hiện với mọi kết quả có gọi mô hình, kể cả khi mô hình từ chối (không có khối câu).
  const written = page.getByText(/^Câu truy vấn do .+ viết, (chạy tại chỗ|qua API )/);
  const notRunning = page.getByRole("alert").filter({ hasText: "make ai-up" });
  await expect(written.or(notRunning)).toBeVisible({ timeout: 190_000 });
});
