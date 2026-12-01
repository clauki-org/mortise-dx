// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm nhãn chữ nhận dạng cạnh tệp đính kèm, khi nào đọc lại, và cấu hình trợ lý hỏi riêng một tệp (ADR 0092).

import { describe, expect, it } from "vitest";
import { configProblems } from "./assistant";
import {
  askFileConfig,
  type FileText,
  fileTextsQuery,
  fileTextsVariables,
  shouldPoll,
  textBadge,
  textIds,
  textsOf,
} from "./fileTexts";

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
  const now = Date.parse("2026-12-01T10:00:00Z");
  const scan = { id: FILE, contentType: "application/pdf", created: "2026-12-01T09:59:00Z" };

  it("đọc lại khi ảnh, PDF vừa tải lên chưa có dòng hay đang nhận dạng, thôi khi đã xong", () => {
    expect(shouldPoll([scan], [], now)).toBe(true);
    expect(shouldPoll([scan], [row("working")], now)).toBe(true);
    expect(shouldPoll([scan], [row("done")], now)).toBe(false);
    expect(shouldPoll([scan], [row("skipped")], now)).toBe(false);
  });

  it("không đọc lại tệp cũ hay tệp không phải ảnh, PDF khi chưa có dòng (chưa bật dịch vụ)", () => {
    expect(shouldPoll([{ ...scan, created: "2026-12-01T09:00:00Z" }], [], now)).toBe(false);
    expect(shouldPoll([{ ...scan, contentType: "application/vnd.ms-excel" }], [], now)).toBe(false);
    expect(shouldPoll([{ ...scan, created: undefined }], [], now)).toBe(false);
  });
});

it("bỏ mã tệp sai dạng trước khi đưa vào câu truy vấn", () => {
  expect(textIds([FILE, "", "abc"])).toEqual([FILE]);
});

it("cấu hình hỏi riêng một tệp qua được bước kiểm cấu hình trợ lý", () => {
  expect(configProblems(askFileConfig(FILE, "app_x_item_documents"))).toEqual([]);
  expect(askFileConfig(FILE, "app_x_item_documents")).toMatchObject({
    documents: [FILE],
    source: "app_x_item_documents",
  });
});

describe("chữ đọc qua dòng nối", () => {
  const config = { title: "Giấy tờ", source: "app_x_item_documents", via: "item_id", file: "file_id" };

  it("không đọc platform_file_texts ở gốc, chỉ qua quan hệ file_text của bảng nối", () => {
    const query = fileTextsQuery(config);
    expect(query).toContain("rows: app_x_item_documents(where: $where) { file_text {");
    expect(query).not.toContain("platform_file_texts");
    expect(fileTextsVariables(config, [FILE])).toEqual({ where: { file_id: { _in: [FILE] } } });
  });

  it("bỏ dòng nối chưa có chữ, tệp nối hai lần chỉ tính một", () => {
    expect(textsOf([{ file_text: row("done") }, { file_text: null }, { file_text: row("working") }])).toEqual([
      row("done"),
    ]);
  });
});
