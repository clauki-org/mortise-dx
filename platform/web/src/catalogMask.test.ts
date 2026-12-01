// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0

import { describe, expect, it } from "vitest";
import { type CatalogNode, configProblems } from "./catalog";
import { mergeRaw, rawPlan, rawQuery, rawVariables, selectName, sortColumn } from "./catalogMask";
import { listVariables, rowsQuery } from "./catalogQuery";

const node: CatalogNode = {
  source: "app_x_sites",
  fields: [
    { name: "code", label: "Mã" },
    { name: "phone", label: "Điện thoại", masked: { field: "phone_masked", roles: ["manager", "tenant_admin"] } },
  ],
  list: { columns: ["code", "phone"] },
};

describe("trường dữ liệu cá nhân của danh mục", () => {
  it("đọc bản đã che dưới tên trường, các trường khác giữ nguyên", () => {
    expect(selectName(node, "phone")).toBe("phone: phone_masked");
    expect(selectName(node, "code")).toBe("code");
    expect(rowsQuery(node, ["code", "phone"])).toContain("{ id code phone: phone_masked }");
  });

  it("xếp theo bản đã che", () => {
    expect(sortColumn(node, "phone")).toBe("phone_masked");
    const variables = listVariables(node, { search: "", filters: {}, page: 0, sort: { field: "phone" } });
    expect(variables.order_by[0]).toEqual({ phone_masked: "asc_nulls_last" });
  });

  it("chỉ đọc bản gốc khi người xem có vai trò được phép", () => {
    expect(rawPlan(node, ["code", "phone"], ["user"])).toBeUndefined();
    expect(rawPlan(node, ["code"], ["manager"])).toBeUndefined();
    expect(rawPlan(node, ["code", "phone"], ["user", "tenant_admin"])).toEqual({
      role: "tenant_admin",
      names: ["phone"],
    });
  });

  it("thay bản che bằng bản gốc theo khóa, dòng không có bản gốc giữ bản che", () => {
    const plan = { role: "manager", names: ["phone"] };
    expect(rawQuery(node, plan)).toBe(
      "query($where: app_x_sites_bool_exp!) { rows: app_x_sites(where: $where) { id phone } }",
    );
    const rows = [
      { id: "a", code: "A", phone: "09** *** 678" },
      { id: "b", code: "B", phone: "02** *** 101" },
    ];
    expect(rawVariables(node, rows)).toEqual({ where: { id: { _in: ["a", "b"] } } });
    expect(mergeRaw(node, rows, plan, [{ id: "a", phone: "0912 345 678" }])).toEqual([
      { id: "a", code: "A", phone: "0912 345 678" },
      { id: "b", code: "B", phone: "02** *** 101" },
    ]);
    expect(mergeRaw(node, rows, undefined, undefined)).toBe(rows);
  });

  it("báo tên computed field hay vai trò sai vì chúng vào câu truy vấn và header", () => {
    expect(configProblems(node)).toEqual([]);
    const bad: CatalogNode = {
      ...node,
      fields: [{ name: "phone", label: "SĐT", masked: { field: "phone masked", roles: ["Manager"] } }],
      list: { columns: ["phone"] },
    };
    expect(configProblems(bad)).toEqual([
      'trường che "phone" cần tên cột và masked.field hợp lệ',
      'masked.roles của "phone" có vai trò "Manager" không hợp lệ',
    ]);
  });
});
