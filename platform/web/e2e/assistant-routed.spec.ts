// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Màn hình hỏi chung của trợ lý (ADR 0099) trên mục mẫu "Hỏi chung mẫu" của lõi. Bài đầu bấm một câu mẫu dữ liệu, thấy
// bảng văn bản mẫu và câu truy vấn đã chạy trong mục "Chi tiết" (ADR 0027), rồi gõ một câu ngoài văn bản mẫu và thấy
// một câu "không tìm thấy căn cứ", không câu trích nào, kèm nút đổi sang dữ liệu; lý do của đường văn bản trong "Chi
// tiết". Không bước nào cần mô hình: câu mẫu dữ
// liệu chạy câu truy vấn viết sẵn, câu gõ đi đường văn bản (không dịch ý định vì lõi không có lớp ngữ nghĩa) và bị từ
// chối ở bước tìm. Bài thứ hai đổi câu đó sang đường dữ liệu (ADR 0034): có mô hình thì "Chi tiết" ghi mô hình đã viết
// câu (kết quả hay lời từ chối đều được, độ đúng đo bằng bộ câu hỏi riêng); chưa có thì hiện thông điệp chỉ cách bật.
// Các lượt nối tiếp nhau trong khung hội thoại (#409): lượt trước còn trên màn hình nên bài kiểm lượt mới nhất, và
// "Cuộc hội thoại mới" trả về màn hình trống. Cần `make seed`.

import { expect, type Page, test } from "@playwright/test";
import { openMenuItem, sampleMenuHidden, signIn } from "./support.ts";

test.skip(sampleMenuHidden(), "Bản cài tắt nhóm Mẫu thử của lõi (MORTISE_SAMPLE_MENU=hidden)");

const OUTSIDE = "Lương cơ sở hiện nay là bao nhiêu?";
const NO_BASIS = "Trợ lý không tìm thấy căn cứ để trả lời câu này.";

/** Gõ câu ngoài văn bản mẫu; đường văn bản từ chối ở bước tìm, trước khi gọi mô hình. */
async function askOutside(page: Page) {
  await page.getByRole("textbox", { name: "Câu hỏi" }).fill(OUTSIDE);
  await page.getByRole("button", { name: "Hỏi", exact: true }).click();
  const turn = lastTurn(page);
  await expect(turn.getByText(NO_BASIS, { exact: true })).toBeVisible();
  await expect(turn.getByRole("alert")).toHaveCount(0);
  // Đường đã hỏi và lý do từ chối là chữ kỹ thuật, trong "Chi tiết" đóng sẵn.
  await expect(turn.getByText(/^Đã hỏi trong văn bản:/)).toBeHidden();
  await turn.getByText("Chi tiết", { exact: true }).click();
  await expect(turn.getByText(/^Đã hỏi trong văn bản:/)).toBeVisible();
  await expect(turn.getByText(/^Phần văn bản: trợ lý không trả lời\. Không tìm thấy đoạn nào/)).toBeVisible();
}

/** Lượt hỏi mới nhất: các lượt trước vẫn ở trên màn hình (#409). */
const lastTurn = (page: Page) => page.getByRole("log", { name: "Cuộc hội thoại" }).getByRole("article").last();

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
  // Câu truy vấn là mã kỹ thuật, thu trong "Chi tiết" của bong bóng trả lời; một lần bấm là đọc được.
  await expect(page.getByRole("heading", { name: "Câu truy vấn đã chạy" })).toBeHidden();
  await lastTurn(page).getByText("Chi tiết", { exact: true }).click();
  await expect(page.getByRole("heading", { name: "Câu truy vấn đã chạy" })).toBeVisible();
  await expect(page.getByText("platform_knowledge_documents(where:")).toBeVisible();

  await askOutside(page);
  // Lượt câu mẫu vẫn ở trên; lượt mới chỉ có lời từ chối của phần văn bản, và câu hỏi đã gõ hiện trong lượt đó.
  const log = page.getByRole("log", { name: "Cuộc hội thoại" });
  await expect(log.getByRole("article")).toHaveCount(2);
  await expect(log.getByRole("article").first().getByRole("heading", { name: "Số liệu" })).toBeVisible();
  const turn = lastTurn(page);
  await expect(turn.getByText(OUTSIDE, { exact: true })).toBeVisible();
  await expect(turn.getByRole("heading", { name: "Căn cứ" })).toHaveCount(0);
  await expect(turn.getByRole("heading", { name: "Số liệu" })).toHaveCount(0);
  await expect(turn.getByRole("button", { name: "Hỏi trong dữ liệu" })).toBeVisible();
  // Gửi xong ô hỏi trống để gõ câu tiếp.
  await expect(page.getByRole("textbox", { name: "Câu hỏi" })).toHaveValue("");

  // Cuộc hội thoại mới bắt đầu từ màn hình trống.
  await page.getByRole("button", { name: "Cuộc hội thoại mới" }).click();
  await expect(log).toHaveCount(0);
});

test("đổi sang dữ liệu: mô hình viết câu truy vấn, hay thông điệp chỉ cách bật mô hình", async ({ page }) => {
  // Câu đổi đường là câu hỏi tiếp của câu vừa hỏi (ADR 0101): mô hình có thể viết lại câu rồi mới viết câu truy vấn,
  // mỗi lượt tới ASSISTANT_TIMEOUT_SECONDS; cổng chờ một yêu cầu tối đa 200 giây.
  test.setTimeout(260_000);
  await askOutside(page);
  await lastTurn(page).getByRole("button", { name: "Hỏi trong dữ liệu" }).click();
  await expect(page.getByRole("log", { name: "Cuộc hội thoại" }).getByRole("article")).toHaveCount(2);

  // Dòng "Câu truy vấn do ... viết" có trong "Chi tiết" của mọi kết quả có gọi mô hình, kể cả khi mô hình từ chối
  // (không có khối câu). Lỗi mô hình chưa chạy không có "Chi tiết" (mục "Chi tiết kỹ thuật" của lỗi khác tên).
  const turn = lastTurn(page);
  const details = turn.getByText("Chi tiết", { exact: true });
  const notRunning = turn.getByRole("alert").filter({ hasText: "make ai-up" });
  await expect(details.or(notRunning)).toBeVisible({ timeout: 250_000 });
  if (await details.isVisible()) {
    await details.click();
    await expect(turn.getByText(/^Câu truy vấn do .+ viết, (chạy tại chỗ|qua API )/)).toBeVisible();
  }
});
