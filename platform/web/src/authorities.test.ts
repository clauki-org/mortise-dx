// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Hàm thuần của trang "Phân cấp thẩm quyền" (authorities.ts, ADR 0086): ai thấy trang, nhóm dòng, mặc định, câu xác
// nhận nói đúng điều xảy ra với hồ sơ đã lập.

import { describe, expect, it } from "vitest";
import {
  type AuthorityRow,
  appText,
  canEditAuthorities,
  effectText,
  isDefault,
  optionsOf,
  refusalOf,
  roleLabel,
  ruleText,
  stepsOf,
  unitsOf,
} from "./authorities";

const row = (over: Partial<AuthorityRow> = {}): AuthorityRow => ({
  tenant_id: "xa-b",
  app: "pkg",
  process: "review",
  step: "decide",
  title: "Quyết định",
  rule: "default",
  variable: null,
  above: null,
  role: "manager",
  scope: "tenant",
  default_role: "manager",
  default_above: null,
  choices: ["manager", "tenant_admin"],
  tenant: { name: "Xã B" },
  ...over,
});

const threshold = row({ rule: "big", variable: "area", above: "1000", default_above: 1000, scope: "parent" });

describe("canEditAuthorities", () => {
  it("cần vai trò tenant_admin và ít nhất một dòng Hasura trả", () => {
    const one = { core_step_authorities: [{ tenant_id: "xa-b" }] };
    expect(canEditAuthorities(["tenant_admin"], one)).toBe(true);
    expect(canEditAuthorities(["tenant_admin"], { core_step_authorities: [] })).toBe(false);
    expect(canEditAuthorities(["manager"], one)).toBe(false);
    expect(canEditAuthorities(["tenant_admin"], undefined)).toBe(false);
  });
});

describe("unitsOf, stepsOf", () => {
  it("mỗi đơn vị một lần, theo tên; thiếu tên thì dùng mã", () => {
    const rows = [
      row(),
      row({ tenant_id: "xa-a", tenant: { name: "Xã A" } }),
      row({ tenant_id: "xa-z", tenant: null }),
    ];
    expect(unitsOf(rows)).toEqual([
      { tenant: "xa-a", name: "Xã A" },
      { tenant: "xa-b", name: "Xã B" },
      { tenant: "xa-z", name: "xa-z" },
    ]);
  });

  it("nhóm theo bước của một đơn vị, dòng gốc trước", () => {
    const steps = stepsOf([threshold, row(), row({ tenant_id: "xa-a" })], "xa-b");
    expect(steps).toHaveLength(1);
    expect(steps[0]?.title).toBe("Quyết định");
    expect(steps[0]?.rows.map((r) => r.rule)).toEqual(["default", "big"]);
    expect(stepsOf([row({ title: null })], "xa-b")[0]?.title).toBe("decide");
  });
});

describe("nhãn và mặc định", () => {
  it("vai trò của lõi có tên, vai trò khác giữ mã; dòng parent nói đơn vị cha", () => {
    expect(roleLabel("tenant_admin", "tenant")).toBe("Quản trị đơn vị");
    expect(roleLabel("manager", "parent")).toBe("Người duyệt của đơn vị cha");
    expect(roleLabel("thu_kho", "tenant")).toBe("thu_kho");
  });

  it("dòng ngưỡng nói cả trường hợp thiếu biến, như workflow-api", () => {
    expect(ruleText(row())).toBe("Hồ sơ không vượt ngưỡng nào");
    expect(ruleText(threshold)).toBe("Hồ sơ vượt ngưỡng 1.000, hay chưa có số để so");
  });

  it("so mặc định theo số, kể cả khi Hasura trả numeric dạng chuỗi", () => {
    expect(isDefault(threshold)).toBe(true);
    expect(isDefault(row({ role: "tenant_admin" }))).toBe(false);
    expect(isDefault(row({ above: "1", variable: "x", default_above: 2 }))).toBe(false);
    expect(isDefault(row({ default_role: null }))).toBeNull();
  });

  it("tên ứng dụng lấy từ menu, quy trình mẫu không thuộc ứng dụng nào, không thấy tên thì giữ mã", () => {
    const names = new Map([["facilities-commune", "Cơ sở vật chất xã"]]);
    expect(appText("facilities-commune", names)).toBe("Ứng dụng Cơ sở vật chất xã");
    expect(appText("core", names)).toBe("Quy trình mẫu của nền tảng");
    expect(appText("khac", names)).toBe("Ứng dụng khac");
  });

  it("chỉ chọn trong danh sách gói khai; chưa khai thì chỉ còn vai trò hiện tại", () => {
    expect(optionsOf(row())).toEqual(["manager", "tenant_admin"]);
    expect(optionsOf(row({ choices: null, role: "user" }))).toEqual(["user"]);
  });
});

describe("effectText", () => {
  it("nói hồ sơ đã lập giữ vai trò chọn lúc lập, hồ sơ lập sau theo dòng mới, và luật OTP", () => {
    const lines = effectText("Xã B", "Quyết định", { row: row(), role: "tenant_admin", above: null });
    expect(lines[0]).toContain("từ Người duyệt sang Quản trị đơn vị");
    expect(lines[1]).toContain("Hồ sơ lập từ lúc lưu theo dòng mới");
    expect(lines[1]).toContain("kể cả hồ sơ chưa tới bước này, giữ vai trò đã chọn lúc lập hồ sơ");
    expect(lines[2]).toContain("OTP");
    expect(lines).toHaveLength(3);
  });

  it("về mặc định đổi cả ngưỡng thì nói ra", () => {
    const edited = { ...threshold, above: 5000 };
    const lines = effectText("Xã B", "Q", { row: edited, role: "manager", above: 1000 });
    expect(lines[1]).toBe("Ngưỡng của dòng đổi từ 5.000 về 1.000.");
  });
});

describe("refusalOf", () => {
  it("viết lại lỗi ràng buộc vai trò, giữ lời khác của máy chủ", () => {
    const error = (message: string) => ({ graphQLErrors: [{ message }] }) as never;
    expect(refusalOf(error('violates check constraint "step_authorities_choices"'))).toBe(
      "Gói không cho chọn vai trò này ở dòng này.",
    );
    expect(refusalOf(error("khác"))).toBe("khác");
    expect(refusalOf(undefined)).toBeNull();
  });
});
