// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm phép đổi giữa mốc timestamptz và giờ Việt Nam của ô ngày giờ (vnTime.ts): kết quả không phụ thuộc múi giờ của
// máy chạy kiểm thử, kể cả qua nửa đêm và qua năm.

import { describe, expect, it } from "vitest";
import { fromVnWall, toVnIso, vnWall } from "./vnTime";

describe("giờ Việt Nam", () => {
  it("mốc UTC thành giờ Việt Nam, qua nửa đêm và qua năm", () => {
    expect(vnWall("2026-12-15T01:00:00+00:00")).toBe("2026-12-15 08:00:00");
    expect(vnWall("2026-12-31T20:30:00Z")).toBe("2027-01-01 03:30:00");
    expect(vnWall("2026-12-15T08:00:00+07:00")).toBe("2026-12-15 08:00:00");
    expect(vnWall("chưa rõ")).toBeNull();
  });

  it("giờ Việt Nam thành mốc có độ lệch +07:00, bỏ giây", () => {
    expect(fromVnWall("2026-12-15 08:00:00")).toBe("2026-12-15T08:00:00+07:00");
    expect(fromVnWall("2026-12-15 08:05:42")).toBe("2026-12-15T08:05:00+07:00");
    expect(fromVnWall("2026-12-15 08:05")).toBe("2026-12-15T08:05:00+07:00");
    expect(fromVnWall("15/12/2026")).toBeNull();
  });

  it("cùng mốc viết lại theo +07:00; chuỗi không đọc được giữ nguyên", () => {
    expect(toVnIso("2026-12-15T01:00:00.000Z")).toBe("2026-12-15T08:00:00+07:00");
    expect(new Date(toVnIso("2026-12-15T01:00:00Z")).getTime()).toBe(Date.parse("2026-12-15T01:00:00Z"));
    expect(toVnIso("x")).toBe("x");
  });
});
