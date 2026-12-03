// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm giới hạn, phím và cách lưu bề rộng thanh bên (sidebarWidth.ts): ngoài giới hạn thì kẹp lại, giá trị hỏng về mặc
// định, phím mũi tên đổi từng bước, phím khác để trình duyệt xử lý. Vitest chạy trong Node nên localStorage là bản giả.

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { clampWidth, readWidth, SIDEBAR_WIDTH, widthForKey, writeWidth } from "./sidebarWidth";

describe("sidebarWidth", () => {
  beforeEach(() => {
    const store = new Map<string, string>();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => store.set(key, value),
    });
  });
  afterEach(() => vi.unstubAllGlobals());

  it("kẹp bề rộng trong giới hạn, giá trị không phải số về mặc định", () => {
    expect(clampWidth(50)).toBe(SIDEBAR_WIDTH.min);
    expect(clampWidth(9999)).toBe(SIDEBAR_WIDTH.max);
    expect(clampWidth(300.6)).toBe(301);
    expect(clampWidth(Number.NaN)).toBe(SIDEBAR_WIDTH.initial);
  });

  it("đọc lại bề rộng đã lưu; chưa lưu hay hỏng thì là mặc định", () => {
    expect(readWidth()).toBe(SIDEBAR_WIDTH.initial);
    writeWidth(320);
    expect(readWidth()).toBe(320);
    localStorage.setItem("mortise.sidebar-width", "rộng");
    expect(readWidth()).toBe(SIDEBAR_WIDTH.initial);
  });

  it("phím mũi tên đổi từng bước trong giới hạn, Home và End về hai đầu, phím khác không đổi", () => {
    expect(widthForKey("ArrowRight", 260)).toBe(260 + SIDEBAR_WIDTH.step);
    expect(widthForKey("ArrowLeft", SIDEBAR_WIDTH.min)).toBe(SIDEBAR_WIDTH.min);
    expect(widthForKey("Home", 300)).toBe(SIDEBAR_WIDTH.min);
    expect(widthForKey("End", 300)).toBe(SIDEBAR_WIDTH.max);
    expect(widthForKey("Tab", 300)).toBeNull();
  });
});
