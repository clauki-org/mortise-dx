// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm cột tiến độ hồ sơ của danh mục (catalogStatus.ts, ADR 0110): nhãn theo bước đang chờ, sự kiện kết thúc, hồ sơ
// bị dừng và dòng chưa có hồ sơ; khóa của dòng gửi đi; lỗi cấu hình kiểm lại lúc chạy; câu gọi workflow-api.

import { afterEach, describe, expect, it, vi } from "vitest";
import { configProblems } from "./catalog";
import { fetchRecordStatus, type StatusConfig, statusLabel, statusProblems, statusValues } from "./catalogStatus";

const config: StatusConfig = {
  label: "Tiến độ",
  process: "work-permit",
  variable: "permitId",
  none: { label: "Chưa giao", tone: "neutral" },
  steps: { allow: { label: "Chờ cho phép", tone: "warn" } },
  ended: { closed: { label: "Đã khóa", tone: "ok" } },
};

describe("nhãn tiến độ", () => {
  it("theo bước, kết thúc, dừng; bước và kết thúc chưa đặt chữ có nhãn chung", () => {
    const open = (steps: string[]) => ({ value: "p", state: "open" as const, steps, outcome: null });
    expect(statusLabel(config, open(["allow"]))?.label).toBe("Chờ cho phép");
    expect(statusLabel(config, open(["other", "allow"]))?.label).toBe("Chờ cho phép");
    expect(statusLabel(config, open([]))?.label).toBe("Đang xử lý");
    expect(statusLabel(config, { value: "p", state: "ended", steps: [], outcome: "closed" })?.label).toBe("Đã khóa");
    expect(statusLabel(config, { value: "p", state: "ended", steps: [], outcome: "x" })?.label).toBe("Đã xong");
    expect(statusLabel(config, { value: "p", state: "stopped", steps: [], outcome: null })?.label).toBe("Đã dừng");
  });

  it("dòng chưa có hồ sơ: nhãn none, không khai thì ô trống", () => {
    expect(statusLabel(config, undefined)?.label).toBe("Chưa giao");
    expect(statusLabel({ ...config, none: undefined }, undefined)).toBeUndefined();
  });

  it("khóa của dòng dạng chữ, không trùng, bỏ khóa trống", () => {
    expect(statusValues("id", [{ id: 1 }, { id: "a" }, { id: 1 }, { id: null }])).toEqual(["1", "a"]);
  });
});

describe("cấu hình", () => {
  it("dùng được; tên quy trình, biến hay tone sai bị báo", () => {
    expect(statusProblems(config)).toEqual([]);
    expect(statusProblems({ ...config, variable: "a b" })).toHaveLength(1);
    expect(statusProblems({ ...config, steps: { allow: { label: " " } } })).toHaveLength(1);
    expect(statusProblems({ ...config, ended: { closed: { label: "x", tone: "red" as never } } })).toHaveLength(1);
    const catalog = { source: "t", fields: [{ name: "c", label: "C" }], list: { columns: ["c"], status: config } };
    expect(configProblems(catalog)).toEqual([]);
    expect(configProblems({ ...catalog, list: { ...catalog.list, status: { ...config, process: "x y" } } })).toEqual([
      "list.status.process sai",
    ]);
  });
});

describe("gọi workflow-api", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("một yêu cầu cho cả trang, mỗi khóa một tham số value", async () => {
    const fetch = vi.fn(async () => new Response(JSON.stringify({ items: [] }), { status: 200 }));
    vi.stubGlobal("fetch", fetch);
    await fetchRecordStatus("t", config, ["a", "b&c"]);
    expect(String((fetch.mock.calls[0] as unknown[])[0])).toBe(
      "/v1/workflow/processes/work-permit/record-status?variable=permitId&value=a&value=b%26c",
    );
  });
});
