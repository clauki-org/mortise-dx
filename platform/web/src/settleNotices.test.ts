// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Thông báo việc nào được coi là đã xử lý: việc của nó không còn trong danh sách việc đang chờ người xem.

import { describe, expect, it } from "vitest";
import { PENDING_SUBSCRIPTION, settledIds } from "./settleNotices";

describe("settledIds", () => {
  const pending = [
    { id: "n-1", task_id: "t-1" },
    { id: "n-2", task_id: "t-2" },
    { id: "n-3", task_id: "t-1" },
  ];

  it("chọn thông báo mà việc đã đóng, giữ thông báo của việc còn chờ", () => {
    expect(settledIds(pending, ["t-2"])).toEqual(["n-1", "n-3"]);
  });

  it("không chọn gì khi mọi việc còn chờ", () => {
    expect(settledIds(pending, ["t-1", "t-2", "t-9"])).toEqual([]);
  });

  it("bỏ qua thông báo không mang mã việc", () => {
    expect(settledIds([{ id: "n-4", task_id: null }], [])).toEqual([]);
  });
});

describe("PENDING_SUBSCRIPTION", () => {
  it("chỉ đọc thông báo việc chưa đọc, không giới hạn số dòng", () => {
    expect(PENDING_SUBSCRIPTION).toContain('kind: { _in: ["task", "due"] }');
    expect(PENDING_SUBSCRIPTION).toContain("read_at: { _is_null: true }");
    expect(PENDING_SUBSCRIPTION).not.toContain("limit");
  });
});
