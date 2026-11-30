// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm câu trả lời của trợ lý trong khung chat soạn bản nháp (PackageDraftChat.tsx, ADR 0071): lỗi hiện như một câu
// trả lời bình thường kèm cách làm tiếp, chỉ chạm hạn mức (429) mới thành khung đỏ; tin của người gửi hiện như chữ
// thường. Dựng ra HTML bằng react-dom/server.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ApiError } from "./api";
import { hitLimit, type Turn, TurnView } from "./PackageDraftChat";

function render(turn: Turn): string {
  return renderToStaticMarkup(
    <MantineProvider>
      <TurnView turn={turn} viewing={{ open: null, onOpen: () => {} }} />
    </MantineProvider>,
  );
}

describe("TurnView", () => {
  it("lỗi của mô hình là một câu trả lời bình thường, không có khung", () => {
    const error = new ApiError(503, "Mô hình chưa chạy; người vận hành chạy make ai-up.");
    const html = render({ id: 0, text: "Cần danh sách", state: "failed", error });
    expect(html).toContain("Chưa soạn được bản nháp. Mô hình chưa chạy; người vận hành chạy make ai-up.");
    expect(html).not.toContain('role="alert"');
  });

  it("chạm hạn mức thì khung đỏ", () => {
    const error = new ApiError(429, "Đã gửi quá nhiều yêu cầu trong một lúc. Chờ một phút rồi thử lại.");
    const html = render({ id: 0, text: "Cần danh sách", state: "failed", error });
    expect(html).toContain('role="alert"');
    expect(html).toContain("Đã chạm hạn mức");
  });

  it("API mô hình hết hạn mức (503 kèm câu của dịch vụ) cũng là khung đỏ; mô hình quá tải thì không", () => {
    const quota = new ApiError(503, "API mô hình đang giới hạn tần suất hay đã hết hạn mức; thử lại sau ít phút.");
    expect(hitLimit(quota)).toBe(true);
    expect(render({ id: 0, text: "Cần danh sách", state: "failed", error: quota })).toContain('role="alert"');
    expect(hitLimit(new ApiError(503, "API mô hình đang quá tải; thử lại sau ít phút."))).toBe(false);
  });

  it("lượt đã dừng nói rõ đã dừng và cách làm tiếp", () => {
    expect(render({ id: 0, text: "Cần danh sách", state: "stopped" })).toContain("Đã dừng. Sửa mô tả rồi gửi lại");
  });

  it("tin của người gửi có thẻ HTML hiện như chữ thường; lượt đang chờ nói trợ lý đang soạn câu trả lời", () => {
    const html = render({ id: 0, text: "<b>đậm</b>", state: "pending" });
    expect(html).toContain("&lt;b&gt;đậm&lt;/b&gt;");
    expect(html).toContain("đang soạn câu trả lời");
    expect(html).toContain('role="status"');
  });
});
