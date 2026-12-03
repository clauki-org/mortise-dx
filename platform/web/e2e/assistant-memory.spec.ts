// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Lịch sử hội thoại của trợ lý (ADR 0101): cán bộ hỏi một câu ở mục mẫu "Hỏi chung mẫu" (ADR 0099), thấy câu đó trong
// "Xem lịch sử", người khác cùng mã hội thoại hay cùng đơn vị khác không đọc được nó, rồi xóa lịch sử. Mỗi cuộc hội
// thoại chỉ một câu hỏi, đi đường văn bản và bị từ chối ở bước tìm trước khi gọi mô hình, nên bài chạy được khi chưa
// bật Ollama: câu thứ hai mới gọi mô hình để viết lại câu hỏi tiếp. Cần `make seed` (văn bản và mục menu mẫu của lõi).

import { type APIRequestContext, expect, test } from "@playwright/test";
import { openMenuItem, sampleMenuHidden, signIn, token, uniqueTitle } from "./support.ts";

test.skip(sampleMenuHidden(), "Bản cài tắt nhóm Mẫu thử của lõi (MORTISE_SAMPLE_MENU=hidden)");

const forget = async (request: APIRequestContext, username: string) =>
  request.post("/v1/assistant/conversations/forget", {
    headers: { Authorization: `Bearer ${await token(request, username)}` },
    data: {},
  });

test("câu đã hỏi hiện trong lịch sử của chính người hỏi và xóa được", async ({ page, request }) => {
  const question = uniqueTitle("Lương cơ sở hiện nay là bao nhiêu, mã");
  try {
    await page.goto("/");
    await signIn(page, "user.a");
    await openMenuItem(page, "Hỏi chung mẫu");
    await page.getByRole("textbox", { name: "Câu hỏi" }).fill(question);
    await page.getByRole("button", { name: "Hỏi", exact: true }).click();
    await expect(page.getByText("Trợ lý không tìm thấy căn cứ để trả lời câu này.", { exact: true })).toBeVisible();

    await page.getByRole("button", { name: "Xem lịch sử" }).click();
    const history = page.getByRole("list", { name: "Lịch sử hội thoại" });
    await expect(history).toContainText(question);

    // Người khác không đọc được lịch sử này, dù cùng mục menu.
    const other = await request.post("/v1/assistant/conversations", {
      headers: { Authorization: `Bearer ${await token(request, "user.b")}` },
      data: {},
    });
    expect(other.status()).toBe(200);
    expect(JSON.stringify(await other.json())).not.toContain(question);

    await page.getByRole("button", { name: "Xóa lịch sử" }).click();
    await expect(page.getByText("Chưa có câu hỏi nào trong lịch sử.")).toBeVisible();
    await expect(history).toHaveCount(0);
  } finally {
    await forget(request, "user.a");
  }
});
