// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Chuông thông báo trên trình duyệt (ADR 0073): người duyệt xã Thanh Đông đang mở trang thì cán bộ xã Thanh Đông gửi hồ
// sơ, chuông lên thêm một mà không tải lại trang (subscription qua websocket của cổng); bấm dòng mới nhất mở đúng việc
// đó và số chưa đọc giảm lại. Chạy trên quy trình mẫu core-approval của lõi; hồ sơ thử bị xóa ở Flowable khi xong.

import { expect, type Page, test } from "@playwright/test";
import { dropInstance, signIn, submitApproval, taskOf, uniqueTitle } from "./support.ts";

const bell = (page: Page) => page.getByRole("button", { name: /^Thông báo,/ });

async function unread(page: Page): Promise<number> {
  const label = (await bell(page).getAttribute("aria-label")) ?? "";
  return Number(label.match(/(\d+) chưa đọc/)?.[1] ?? 0);
}

/**
 * Số chưa đọc khi đã đứng yên: ngay sau khi trang mở, chuông tự đánh dấu đã đọc thông báo của việc đã đóng
 * (settleNotices.ts), nên số đọc quá sớm có thể còn giảm và mốc so sẽ sai.
 */
async function steadyUnread(page: Page): Promise<number> {
  let last = await unread(page);
  for (let round = 0; round < 10; round += 1) {
    await page.waitForTimeout(1_500);
    const now = await unread(page);
    if (now === last) return now;
    last = now;
  }
  return last;
}

test("chuông của người duyệt lên số khi có việc mới, bấm vào mở đúng việc và số giảm", async ({ page, request }) => {
  await page.goto("/");
  await signIn(page, "manager.a");
  await expect(page.getByRole("heading", { level: 1, name: "Trang chủ" })).toBeVisible();
  // Chờ websocket nối xong và nhận số hiện có, để số sau đây so với đúng mốc.
  await expect(bell(page)).toHaveAttribute("aria-busy", "false", { timeout: 15_000 });
  const before = await steadyUnread(page);

  const title = uniqueTitle("Thông báo cho người duyệt");
  const instance = await submitApproval(request, "user.a", title);
  try {
    const task = await taskOf(request, "manager.a", instance);
    // Không tải lại trang: số đổi chỉ khi dòng mới tới qua subscription.
    await expect(bell(page)).toHaveAttribute("aria-label", `Thông báo, ${before + 1} chưa đọc`, { timeout: 30_000 });

    await bell(page).click();
    const newest = page.getByRole("list", { name: "Danh sách thông báo" }).getByRole("button").first();
    await expect(newest).toContainText("Việc mới: Duyệt yêu cầu");
    await expect(newest).toContainText("Chưa đọc");
    await newest.click();

    await expect(page).toHaveURL(new RegExp(`/tasks/${task}$`));
    await expect(page.getByRole("heading", { level: 1, name: title })).toBeVisible();
    await expect(bell(page)).toHaveAttribute(
      "aria-label",
      before === 0 ? "Thông báo, không có thông báo mới" : `Thông báo, ${before} chưa đọc`,
    );
  } finally {
    await dropInstance(request, instance);
  }
});

test("websocket không gửi token thì Hasura không nhận kết nối", async ({ page }) => {
  await page.goto("/");
  // Mở từ trang của bản cài để CSP của trang cũng được kiểm: connect-src 'self' phải cho websocket cùng máy.
  const pageUrl = new URL(page.url());
  const url = `${pageUrl.protocol === "https:" ? "wss" : "ws"}://${pageUrl.host}/v1/graphql`;
  const outcome = await page.evaluate(
    (address) =>
      new Promise<string>((resolve) => {
        const socket = new WebSocket(address, "graphql-transport-ws");
        const done = (value: string) => {
          resolve(value);
          socket.close();
        };
        socket.onopen = () => socket.send(JSON.stringify({ type: "connection_init", payload: {} }));
        socket.onmessage = (event) => done(JSON.parse(String(event.data)).type === "connection_ack" ? "ack" : "khác");
        socket.onclose = () => done("đóng");
        socket.onerror = () => done("lỗi");
        setTimeout(() => done("hết giờ"), 10_000);
      }),
    url,
  );
  // "lỗi" là CSP hay cổng chặn trước khi tới Hasura; "ack" là Hasura nhận kết nối không token.
  expect(["đóng", "khác"]).toContain(outcome);
});
