// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm nguồn của tìm chung (search.ts, ADR 0093): chỉ danh mục có global_search, mỗi bảng một nhóm với mục trên menu
// được ưu tiên hơn khối, mục bị ẩn không tìm, thứ tự theo menu; câu truy vấn gọi hàm <nguồn>_search với chữ qua biến.

import { describe, expect, it } from "vitest";
import type { MenuItem } from "./menu";
import { searchable, searchPath, searchQuery, searchSources } from "./search";

const catalog = (source: string, search: object | undefined) => ({
  title: "T",
  source,
  fields: [{ name: "name", label: "Tên" }],
  list: { columns: ["name"] },
  detail: { title: "name" },
  ...(search ? { global_search: search } : {}),
});

const entry = (app: string, item: string, config: unknown, more: Partial<MenuItem> = {}): MenuItem => ({
  app,
  app_name: `Tên ${app}`,
  item,
  label: `Mục ${item}`,
  component: "catalog",
  config,
  roles: null,
  icon: null,
  on_menu: true,
  ...more,
});

describe("searchSources", () => {
  it("lấy danh mục có global_search, theo thứ tự menu", () => {
    const sources = searchSources([
      entry("a", "one", catalog("app_a_one", { columns: ["name"], subtitle: "address" })),
      entry("a", "plain", catalog("app_a_plain", undefined)),
      entry("a", "form", {}, { component: "form" }),
      entry("b", "two", catalog("app_b_two", { columns: ["name"] })),
    ]);
    expect(sources).toEqual([
      {
        app: "a",
        appName: "Tên a",
        item: "one",
        label: "Mục one",
        source: "app_a_one",
        key: "id",
        title: "name",
        subtitle: "address",
      },
      expect.objectContaining({ app: "b", item: "two", source: "app_b_two", subtitle: undefined }),
    ]);
  });

  it("một bảng một nhóm, mục trên menu thắng khối; mục bị ẩn không tìm", () => {
    const config = catalog("app_a_one", { columns: ["name"] });
    const sources = searchSources([
      entry("a", "block", config, { on_menu: false }),
      entry("a", "menu", config),
      entry("a", "hidden", catalog("app_a_hidden", { columns: ["name"] }), { hidden: true }),
    ]);
    expect(sources.map((source) => source.item)).toEqual(["menu"]);
  });
});

describe("searchQuery", () => {
  it("gọi hàm tìm của nguồn, chữ gõ và giới hạn đi qua biến", () => {
    const [source] = searchSources([entry("a", "one", catalog("app_a_one", { columns: ["name"], subtitle: "code" }))]);
    expect(source && searchQuery(source)).toBe(
      "query($q: String!, $limit: Int!) { rows: app_a_one_search(args: { q: $q }, limit: $limit) { id name code } }",
    );
  });
});

describe("searchPath, searchable", () => {
  it("mã hóa câu tìm và bỏ câu quá ngắn", () => {
    expect(searchPath(" trường mầm non ")).toBe("/search?q=tr%C6%B0%E1%BB%9Dng%20m%E1%BA%A7m%20non");
    expect(searchable(" a ")).toBe(false);
    expect(searchable("mn")).toBe(true);
  });
});
