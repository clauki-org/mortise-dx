// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình soạn bản nháp gói trên trình duyệt (ADR 0071, ADR 0115): quản trị xã A (tenant con) mở "Tạo ứng dụng bằng
// trợ lý" từ nhóm "Chung", gõ nhu cầu và gửi; có mô hình thì hiện câu trả lời (bản nháp model.yaml chưa có lượt đo ở
// docs/assistant-eval/), chưa có mô hình thì hiện thông điệp chỉ cách bật. Cán bộ không thấy mục,
// mở thẳng đường dẫn thì được báo không có quyền. Cần `make seed`.

import { expect, test } from "@playwright/test";
import { openMenuItem, signIn } from "./support.ts";

test("quản trị đơn vị con gửi nhu cầu: bản nháp hay thông điệp chỉ cách bật mô hình", async ({ page }) => {
  // Hai lượt viết của mô hình chung một hạn ASSISTANT_TIMEOUT_SECONDS; cổng chờ tối đa 200 giây.
  test.setTimeout(200_000);
  await page.goto("/");
  await signIn(page, "admin.a");
  await openMenuItem(page, "Tạo ứng dụng bằng trợ lý");
  await expect(page.getByRole("heading", { level: 2, name: "Bạn muốn ứng dụng làm gì?" })).toBeVisible();

  const submit = page.getByRole("button", { name: "Gửi", exact: true });
  await expect(submit).toBeDisabled();
  await page
    .getByLabel("Bạn muốn ứng dụng làm gì?")
    .fill("Cần danh sách đối tượng có mã, tên, trạng thái và một biểu mẫu để thêm đối tượng mới.");
  await submit.click();

  // Dòng "đang soạn câu trả lời" mất là đã có câu trả lời: bản nháp, lời từ chối hay một lỗi.
  const pending = page.getByRole("region", { name: "Hội thoại" }).getByRole("status");
  await expect(pending).toBeVisible();
  await expect(pending).toBeHidden({ timeout: 190_000 });
  // Lỗi chỉ được phép là chưa có mô hình: khi đó trợ lý trả lời bằng một câu chỉ cách bật.
  const failed = page.getByText(/^Chưa soạn được bản nháp\./);
  if ((await failed.count()) > 0) await expect(failed).toContainText("make ai-up");
});

test("cán bộ không thấy mục, mở thẳng đường dẫn thì được báo không có quyền", async ({ page }) => {
  await page.goto("/");
  await signIn(page, "user.a");
  const nav = page.getByRole("navigation", { name: "Menu chính" });
  await expect(nav.getByRole("link", { name: "Việc của tôi", includeHidden: true })).toBeAttached();
  await expect(nav.getByRole("link", { name: "Tạo ứng dụng bằng trợ lý", includeHidden: true })).toHaveCount(0);

  await page.goto("/package-drafts");
  await expect(page.getByText(/Chỉ quản trị đơn vị dùng được trợ lý này/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Gửi", exact: true })).toHaveCount(0);
});
