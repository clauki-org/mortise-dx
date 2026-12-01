// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm nhãn chữ nhận dạng cạnh tệp đính kèm, khi nào đọc lại, và cấu hình trợ lý hỏi riêng một tệp (ADR 0092).

import { describe, expect, it } from "vitest";
import { configProblems } from "./assistant";
import { askFileConfig, type FileText, shouldPoll, textBadge } from "./fileTexts";

const FILE = "6f1c2b0e-1111-4000-8000-000000000001";
const row = (status: FileText["status"], reason: string | null = null): FileText => ({
  file_id: FILE,
  status,
  pages: status === "done" ? ["Quyết định phân cấp."] : [],
  engine: "tesseract 5.5.0 (vie)",
  reason,
});

describe("textBadge", () => {
  it("hiện nhãn khi đã nhận dạng, đang nhận dạng hay lỗi", () => {
    expect(textBadge(row("done"))?.label).toBe("Đã nhận dạng chữ");
    expect(textBadge(row("working"))?.label).toBe("Đang nhận dạng chữ");
    expect(textBadge(row("failed", "Nhận dạng quá 120 giây nên dừng."))).toEqual({
      label: "Chưa nhận dạng được chữ",
      tone: "warn",
      title: "Nhận dạng quá 120 giây nên dừng.",
    });
  });

  it("không hiện gì khi chưa có dòng hay tệp không phải ảnh", () => {
    expect(textBadge(undefined)).toBeNull();
    expect(textBadge(row("skipped", "Không thấy chữ nào trong tệp."))).toBeNull();
  });
});

describe("shouldPoll", () => {
  it("đọc lại khi tệp chưa có dòng hay đang nhận dạng, thôi khi đã xong", () => {
    expect(shouldPoll([FILE], [])).toBe(true);
    expect(shouldPoll([FILE], [row("working")])).toBe(true);
    expect(shouldPoll([FILE], [row("done")])).toBe(false);
    expect(shouldPoll([FILE], [row("skipped")])).toBe(false);
  });
});

it("cấu hình hỏi riêng một tệp qua được bước kiểm cấu hình trợ lý", () => {
  expect(configProblems(askFileConfig(FILE))).toEqual([]);
  expect(askFileConfig(FILE).documents).toEqual([FILE]);
});
