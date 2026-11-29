// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm cách ghép nguồn dữ liệu (lineage.ts, ADR 0081): cây từ view xuống bảng gốc, nhãn lấy từ danh mục của gói kể cả
// loại con, quan hệ hai nhánh cùng đọc chỉ mở một lần, vòng không làm treo, gốc không có thì không có cây.

import { describe, expect, it } from "vitest";
import { baseTables, catalogLabels, kindText, type LineageRow, lineageTree } from "./lineage";
import type { MenuItem } from "./menu";

const row = (source: string, kind: string, reads: string[] = []): LineageRow => {
  const [schema, ...rest] = source.split("__");
  return { source, schema_name: schema ?? "", relation_name: rest.join("__"), kind, columns: ["id"], reads };
};

// Hình của gói thử: summary đọc allowances và rooms; allowances đọc staff; by_type đọc summary và rooms.
const ROWS = [
  row("s__summary", "view", ["s__rooms", "s__allowances", "core__tenants"]),
  row("s__allowances", "view", ["s__staff"]),
  row("s__by_type", "view", ["s__summary", "s__rooms"]),
  row("s__rooms", "table"),
  row("s__staff", "table"),
  row("core__tenants", "table"),
];

const item = (over: Partial<MenuItem>): MenuItem => ({
  app: "pkg",
  app_name: null,
  item: "list",
  label: "Danh sách",
  component: "catalog",
  config: null,
  roles: null,
  icon: null,
  on_menu: true,
  ...over,
});

describe("lineageTree", () => {
  it("đi từ view xuống tới bảng gốc, nhánh con theo thứ tự tên", () => {
    const tree = lineageTree(ROWS, "s__summary", new Map());
    expect(tree?.children.map((node) => node.source)).toEqual(["core__tenants", "s__allowances", "s__rooms"]);
    expect(tree?.children[1]?.children.map((node) => node.source)).toEqual(["s__staff"]);
    expect(baseTables(tree as NonNullable<typeof tree>)).toEqual(["core__tenants", "s__rooms", "s__staff"]);
  });

  it("dùng nhãn của danh mục, không có thì tên kỹ thuật", () => {
    const tree = lineageTree(ROWS, "s__summary", new Map([["s__rooms", "Phòng"]]));
    const rooms = tree?.children.find((node) => node.source === "s__rooms");
    expect(rooms?.label).toBe("Phòng");
    expect(rooms?.technical).toBe("s.rooms");
    expect(tree?.label).toBe("s.summary");
  });

  it("view hai nhánh cùng đọc chỉ mở một lần, lần sau đánh dấu đã ghi", () => {
    const rows = [...ROWS, row("s__top", "view", ["s__by_type", "s__summary"])];
    const tree = lineageTree(rows, "s__top", new Map());
    const byType = tree?.children[0];
    expect(byType?.children[1]?.source).toBe("s__summary");
    expect(byType?.children[1]?.repeated).toBe(false);
    const again = tree?.children[1];
    expect(again?.source).toBe("s__summary");
    expect(again?.repeated).toBe(true);
    expect(again?.children).toEqual([]);
  });

  it("bảng gặp lại không bị đánh dấu, vì bảng không có nhánh con để bỏ", () => {
    const tree = lineageTree(ROWS, "s__by_type", new Map());
    const rooms = tree?.children.find((node) => node.source === "s__rooms");
    expect(rooms?.repeated).toBe(false);
  });

  it("vòng trong dữ liệu không làm treo", () => {
    const rows = [row("s__a", "view", ["s__b"]), row("s__b", "view", ["s__a"])];
    const tree = lineageTree(rows, "s__a", new Map());
    expect(tree?.children[0]?.children[0]?.repeated).toBe(true);
  });

  it("bỏ quan hệ được đọc mà không có trong các dòng", () => {
    const tree = lineageTree([row("s__v", "view", ["other__x"])], "s__v", new Map());
    expect(tree?.children).toEqual([]);
  });

  it("gốc không có trong các dòng thì không có cây", () => {
    expect(lineageTree(ROWS, "s__missing", new Map())).toBeNull();
  });
});

describe("catalogLabels", () => {
  it("lấy tiêu đề của danh mục và nhãn của loại con lồng nhau, chỉ của gói đang xem", () => {
    const config = {
      title: "Cơ sở",
      source: "s__facilities",
      detail: {
        children: [
          {
            id: "b",
            label: "Tòa nhà",
            source: "s__buildings",
            detail: { children: [{ id: "r", label: "Phòng", source: "s__rooms" }] },
          },
        ],
      },
    };
    const labels = catalogLabels(
      [
        item({ config }),
        item({ app: "other", config: { title: "Khác", source: "s__rooms" } }),
        item({ component: "dashboard", config: { title: "Bảng", source: "s__summary" } }),
      ],
      "pkg",
    );
    expect(Object.fromEntries(labels)).toEqual({
      s__facilities: "Cơ sở",
      s__buildings: "Tòa nhà",
      s__rooms: "Phòng",
    });
  });
});

describe("kindText", () => {
  it("ghi loại bằng chữ, loại lạ giữ nguyên", () => {
    expect(kindText("table")).toBe("bảng gốc");
    expect(kindText("view")).toBe("view");
    expect(kindText("foreign")).toBe("foreign");
  });
});
