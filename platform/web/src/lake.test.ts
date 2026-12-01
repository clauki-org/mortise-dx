// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm phần không có React của trang "Kho dữ liệu" (lake.ts, ADR 0095): dòng biểu đồ cộng theo kỳ hay theo đơn vị,
// nhãn nguồn, khoảng ngày mặc định.

import { describe, expect, it } from "vitest";
import { type AggregateInfo, chartOf, chartRows, defaultRange, sourceLabel } from "./lake";

const DAILY: AggregateInfo = {
  name: "readings_daily",
  label: "Số đo thiết bị theo ngày",
  period: "day",
  columns: [{ name: "n", label: "Số lần đo" }],
};
const ROWS = [
  { tenant_id: "xa-b", day: "2026-11-20", entity_id: "urn:d2", n: 4 },
  { tenant_id: "xa-a", day: "2026-11-21", entity_id: "urn:d1", n: 2 },
  { tenant_id: "xa-a", day: "2026-11-20", entity_id: "urn:d1", n: 3 },
];

describe("chartRows", () => {
  it("cộng theo ngày khi xem đơn vị mình", () => {
    expect(chartRows(ROWS, "day", "own")).toEqual([
      { group: "2026-11-20", n: 7 },
      { group: "2026-11-21", n: 2 },
    ]);
  });

  it("cộng theo đơn vị khi xem các đơn vị con", () => {
    expect(chartRows(ROWS, "day", "children")).toEqual([
      { group: "xa-a", n: 5 },
      { group: "xa-b", n: 4 },
    ]);
  });
});

describe("chartOf", () => {
  it("trục là kỳ hay đơn vị, cột là số đếm của bảng", () => {
    expect(chartOf(DAILY, "own").x.label).toBe("Ngày");
    expect(chartOf(DAILY, "children").x.label).toBe("Đơn vị");
    expect(chartOf(DAILY, "own").y[0]).toMatchObject({ column: "n", label: "Số lần đo" });
  });
});

describe("sourceLabel và defaultRange", () => {
  it("đặt tên nguồn dễ đọc", () => {
    expect(sourceLabel("readings")).toBe("Số đo thiết bị");
    expect(sourceLabel("closed:tasks/closed_tasks")).toBe("Bản ghi đã đóng: tasks/closed_tasks");
  });

  it("khoảng mặc định là 90 ngày tới ngày mai theo UTC", () => {
    expect(defaultRange(new Date("2026-12-01T05:00:00Z"))).toEqual({ from: "2026-09-02", to: "2026-12-02" });
  });
});
