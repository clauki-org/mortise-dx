// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm phần không có React của trang "Giả lập thiết bị" (simulator.ts, ADR 0104): chỉ quản trị đơn vị, chữ của giá trị
// và nút bấm nhanh viết kiểu Việt Nam, ô nhập nhận số có dấu phẩy và từ chối chữ, lời gọi đúng đường của API.

import { afterEach, describe, expect, it, vi } from "vitest";
import {
  canControlSimulator,
  formatReading,
  parseReading,
  presetLabel,
  resetDevice,
  setOverride,
  silence,
} from "./simulator";

const base64url = (value: string) => btoa(value).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const tokenWith = (roles: string[]) => `x.${base64url(JSON.stringify({ realm_access: { roles } }))}.y`;
const humidity = { label: "Độ ẩm", unit: "%", presets: [78] };
const power = { label: "Công suất", unit: "kW", presets: [0.5] };
const occupied = { label: "Có người", unit: "", presets: [true, false] };

afterEach(() => vi.unstubAllGlobals());

describe("giả lập thiết bị", () => {
  it("chỉ quản trị đơn vị điều khiển được", () => {
    expect(canControlSimulator(tokenWith(["tenant_admin"]))).toBe(true);
    expect(canControlSimulator(tokenWith(["manager"]))).toBe(false);
    expect(canControlSimulator(undefined)).toBe(false);
  });

  it("viết giá trị và nút bấm nhanh kiểu Việt Nam", () => {
    expect(formatReading(0.5, power)).toBe("0,5 kW");
    expect(formatReading(78, humidity)).toBe("78%");
    expect(formatReading(true, occupied)).toBe("có");
    expect(formatReading(undefined, power)).toBe("chưa có");
    expect(presetLabel("humidity", 78, humidity)).toBe("Độ ẩm 78%");
    expect(presetLabel("power", 0.5, power)).toBe("Công suất 0,5 kW");
    expect(presetLabel("occupied", false, occupied)).toBe("Có người: không");
    expect(presetLabel("level", 3, undefined)).toBe("level 3");
  });

  it("ô nhập nhận số có dấu phẩy, từ chối chữ", () => {
    expect(parseReading("0,5", 4)).toBe(0.5);
    expect(parseReading(" 80 ", 60)).toBe(80);
    expect(parseReading("abc", 60)).toBeNull();
    expect(parseReading("", 60)).toBeNull();
    expect(parseReading("có", false)).toBe(true);
    expect(parseReading("không", true)).toBe(false);
    expect(parseReading("5", true)).toBeNull();
  });

  it("gọi đúng đường của API, tenant không nằm trong yêu cầu", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ device: "archive-01" }), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await setOverride("t", "archive-01", "humidity", 78);
    await silence("t", "archive-01");
    await resetDevice("t", "archive-01");
    const calls = fetchMock.mock.calls as unknown as [string, RequestInit][];
    expect(calls.map(([path, init]) => `${init.method} ${path}`)).toEqual([
      "PUT /v1/simulator/devices/archive-01/overrides/humidity",
      "POST /v1/simulator/devices/archive-01/silence",
      "POST /v1/simulator/devices/archive-01/reset",
    ]);
    expect(calls[0]?.[1].body).toBe('{"value":78}');
  });
});
