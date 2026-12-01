// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm thử phần thuần của màn hình "Giám sát trợ lý" (ADR 0091): khoảng ngày mặc định, điều kiện lọc gửi Hasura, các
// ngày của khoảng và trần MAX_DAYS, câu đếm theo ngày và theo kết quả, cách gộp số đếm, nhãn lý do, ai thấy mục menu.

import { describe, expect, it } from "vitest";
import {
  canMonitorAssistant,
  dailyCounts,
  dailyQuery,
  dailyVariables,
  daysOf,
  defaultFilter,
  isTruncated,
  MAX_DAYS,
  reasonText,
  runsWhere,
  totals,
} from "./assistantRuns";

const base64url = (value: string) => btoa(value).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const tokenWith = (roles: string[]) => `x.${base64url(JSON.stringify({ realm_access: { roles } }))}.y`;

describe("defaultFilter", () => {
  it("là bảy ngày gần nhất, tính cả hôm nay", () => {
    expect(defaultFilter(new Date(2026, 11, 1, 15))).toEqual({
      kind: null,
      outcome: null,
      from: "2026-11-25",
      to: "2026-12-01",
    });
  });
});

describe("runsWhere", () => {
  it("luôn có khoảng ngày, tính cả ngày cuối", () => {
    const where = runsWhere({ kind: null, outcome: null, from: "2026-12-01", to: "2026-12-01" });
    const [range] = where._and as { ran_at: { _gte: string; _lt: string } }[];
    expect(new Date(range?.ran_at._lt ?? "").getTime() - new Date(range?.ran_at._gte ?? "").getTime()).toBe(
      24 * 3600 * 1000,
    );
  });

  it("lọc thêm loại và kết quả", () => {
    const where = runsWhere({ kind: "data", outcome: "refused", from: "2026-12-01", to: "2026-12-02" });
    expect((where._and as unknown[]).slice(1)).toEqual([{ kind: { _eq: "data" } }, { outcome: { _eq: "refused" } }]);
  });
});

describe("daysOf", () => {
  it("mới nhất trước, qua ranh giới tháng", () => {
    expect(daysOf({ from: "2026-11-29", to: "2026-12-01" })).toEqual(["2026-12-01", "2026-11-30", "2026-11-29"]);
  });

  it("khoảng ngược thì rỗng", () => {
    expect(daysOf({ from: "2026-12-02", to: "2026-12-01" })).toEqual([]);
  });

  it("khoảng dài chỉ giữ MAX_DAYS ngày cuối", () => {
    const days = daysOf({ from: "2026-01-01", to: "2026-12-01" });
    expect(days).toHaveLength(MAX_DAYS);
    expect(days[0]).toBe("2026-12-01");
    expect(isTruncated({ from: "2026-01-01" }, days)).toBe(true);
  });

  it("khoảng đúng MAX_DAYS ngày không bị cắt", () => {
    const days = daysOf({ from: "2026-11-01", to: "2026-12-01" });
    expect(days).toHaveLength(MAX_DAYS);
    expect(isTruncated({ from: "2026-11-01" }, days)).toBe(false);
  });
});

describe("đếm theo ngày", () => {
  const days = ["2026-12-01", "2026-11-30"];

  it("mỗi ngày ba câu đếm, mỗi câu một biến", () => {
    const query = dailyQuery(days);
    expect(query.match(/platform_assistant_runs_aggregate/g)).toHaveLength(6);
    expect(query).toContain("$d1_error: platform_assistant_runs_bool_exp!");
  });

  it("biến lọc theo ngày, kết quả và loại, không lọc theo kết quả của bộ lọc", () => {
    const variables = dailyVariables(
      { kind: "documents", outcome: "error", from: "2026-11-30", to: "2026-12-01" },
      days,
    );
    expect(Object.keys(variables)).toHaveLength(6);
    const and = (variables.d0_refused as { _and: unknown[] })._and;
    expect(and.slice(1)).toEqual([{ outcome: { _eq: "refused" } }, { kind: { _eq: "documents" } }]);
  });

  it("gộp số đếm thành dòng theo ngày và tổng", () => {
    const count = (n: number) => ({ aggregate: { count: n } });
    const rows = dailyCounts(days, { d0_answered: count(29), d0_refused: count(8), d1_error: count(1) });
    expect(rows).toEqual([
      { day: "2026-12-01", answered: 29, refused: 8, error: 0, total: 37 },
      { day: "2026-11-30", answered: 0, refused: 0, error: 1, total: 1 },
    ]);
    expect(totals(rows)).toEqual({ total: 38, answered: 29, refused: 8, error: 1 });
  });
});

describe("nhãn và quyền", () => {
  it("mã lý do có nhãn; mã lạ hiện nguyên; không mã thì null", () => {
    expect(reasonText("no_evidence")).toBe("Không đủ căn cứ trong văn bản");
    expect(reasonText("rules_k2")).toBe("Ngoài phạm vi tài khoản");
    expect(reasonText("new_code")).toBe("new_code");
    expect(reasonText(null)).toBeNull();
  });

  it("chỉ quản trị đơn vị thấy mục menu", () => {
    expect(canMonitorAssistant(tokenWith(["tenant_admin", "user"]))).toBe(true);
    expect(canMonitorAssistant(tokenWith(["user"]))).toBe(false);
    expect(canMonitorAssistant(undefined)).toBe(false);
  });
});
