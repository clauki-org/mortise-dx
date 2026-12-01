// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm thử phần thuần của màn hình "Nhật ký thay đổi" (ADR 0089): điều kiện lọc gửi Hasura, các trường đổi giữa trước
// và sau, khóa của dòng, ai thấy mục menu, và địa chỉ của hai lời gọi kiểm.

import { afterEach, describe, expect, it, vi } from "vitest";
import { auditWhere, canReadAudit, changedFields, checkSeal, rowKeyText, valueText, verifyAudit } from "./audit";

const base64url = (value: string) => btoa(value).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const tokenWith = (roles: string[]) => `x.${base64url(JSON.stringify({ realm_access: { roles } }))}.y`;

describe("auditWhere", () => {
  it("không lọc gì thì điều kiện rỗng", () => {
    expect(auditWhere({ table: null, actor: null, from: null, to: null })).toEqual({ _and: [] });
  });

  it("lọc theo bảng, người sửa và tính cả ngày cuối", () => {
    const where = auditWhere({ table: "core.files", actor: "s1", from: "2026-12-01", to: "2026-12-01" });
    const and = where._and as Record<string, { _gte?: string; _lt?: string }>[];
    expect(and[0]).toEqual({ table_name: { _eq: "core.files" } });
    expect(and[1]).toEqual({ actor: { _eq: "s1" } });
    const from = new Date(and[2]?.at?._gte ?? "");
    const to = new Date(and[3]?.at?._lt ?? "");
    expect(to.getTime() - from.getTime()).toBe(24 * 3600 * 1000);
  });
});

describe("changedFields", () => {
  it("sửa dòng chỉ trả trường đã đổi", () => {
    const changes = changedFields({ before: { id: 1, name: "A", area: 10 }, after: { id: 1, name: "B", area: 10 } });
    expect(changes).toEqual([{ field: "name", before: "A", after: "B" }]);
  });

  it("thêm dòng: mọi trường có giá trị là mới", () => {
    expect(changedFields({ before: null, after: { id: 2, note: null } })).toEqual([
      { field: "id", before: null, after: "2" },
    ]);
  });

  it("xóa dòng: mọi trường có giá trị là bỏ", () => {
    expect(changedFields({ before: { id: 3 }, after: null })).toEqual([{ field: "id", before: "3", after: null }]);
  });

  it("giá trị lồng nhau so theo JSON", () => {
    const changes = changedFields({ before: { tags: ["a"] }, after: { tags: ["a", "b"] } });
    expect(changes).toEqual([{ field: "tags", before: '["a"]', after: '["a","b"]' }]);
  });
});

describe("valueText và rowKeyText", () => {
  it("chuỗi giữ nguyên, null là không có", () => {
    expect(valueText("x")).toBe("x");
    expect(valueText(null)).toBeNull();
    expect(valueText(false)).toBe("false");
  });

  it("khóa nhiều cột nối bằng dấu phẩy", () => {
    expect(rowKeyText({ tenant_id: "xa-a", code: "CS01" })).toBe("tenant_id=xa-a, code=CS01");
    expect(rowKeyText(null)).toBe("");
  });
});

describe("canReadAudit", () => {
  it("chỉ quản trị đơn vị thấy mục", () => {
    expect(canReadAudit(tokenWith(["user", "tenant_admin"]))).toBe(true);
    expect(canReadAudit(tokenWith(["user", "rollup_reader"]))).toBe(false);
  });
});

describe("lời gọi kiểm", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("gọi đúng địa chỉ của workflow-api, mã hồ sơ được mã hóa", async () => {
    const calls: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (path: string) => {
        calls.push(path);
        return new Response(JSON.stringify({ intact: true }), { status: 200 });
      }),
    );
    await verifyAudit("t");
    await checkSeal("t", "a/b");
    expect(calls).toEqual(["/v1/workflow/audit/verify", "/v1/workflow/cases/a%2Fb/seal-check"]);
  });
});
