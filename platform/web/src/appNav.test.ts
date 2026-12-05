// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm ô chuyển app và thanh bên theo app (appNav.ts, ADR 0078): danh sách app và mục mở đầu, app hiện tại suy từ
// đường dẫn hay app mở gần nhất, nhóm theo loại thành phần giữ thứ tự sau phần chỉnh, và nút tạo mới theo vai trò.

import { describe, expect, it } from "vitest";
import {
  appEntries,
  appFromPath,
  appIcons,
  createLinks,
  kindGroups,
  kindPositions,
  shownApp,
  sidebarGroups,
} from "./appNav";
import { type MenuGroup, type MenuItem, SAMPLE_OWNER } from "./menu";

const entry = (app: string, item: string, component: string, more: Partial<MenuItem> = {}): MenuItem => ({
  app,
  app_name: `Tên ${app}`,
  item,
  label: item,
  component,
  config: {},
  roles: null,
  icon: null,
  on_menu: true,
  ...more,
});

const store = [
  entry("kho", "stores", "catalog", { icon: "list" }),
  entry("kho", "receipts", "catalog"),
  entry("kho", "receipt", "form", { on_menu: false }),
  entry("kho", "requests", "cases"),
  entry("kho", "ask", "assistant"),
  entry("kho", "rules", "rules"),
  entry("kho", "overview", "page", { icon: "home" }),
  entry("kho", "summary", "dashboard", { on_menu: false }),
];
const summary = (groups: MenuGroup[]) => groups.map((group) => [group.label, group.links.map((link) => link.label)]);

describe("nhóm theo loại thành phần", () => {
  it("trang đứng đầu, rồi danh mục, theo dõi, trợ lý; loại khác vào nhóm cuối; khối và biểu mẫu đã thành nút thì không", () => {
    expect(summary(kindGroups(store, "kho"))).toEqual([
      ["Trang", ["overview"]],
      ["Danh mục", ["stores", "receipts"]],
      ["Theo dõi", ["requests"]],
      ["Trợ lý", ["ask"]],
      ["Khác", ["rules"]],
    ]);
  });

  it("trong nhóm giữ thứ tự của menu sau phần chỉnh, bỏ mục org đã ẩn, đổi nhãn theo phần chỉnh", () => {
    const items = [
      entry("kho", "issues", "catalog", { label: "Phiếu xuất (đổi tên)" }),
      entry("kho", "stores", "catalog", { hidden: true }),
      entry("kho", "receipts", "catalog"),
    ];
    expect(summary(kindGroups(items, "kho"))).toEqual([["Danh mục", ["Phiếu xuất (đổi tên)", "receipts"]]]);
  });

  it("biểu mẫu còn trên menu có nhóm riêng, không biến mất", () => {
    expect(summary(kindGroups([entry("x", "new", "form")], "x"))).toEqual([["Biểu mẫu", ["new"]]]);
  });

  it("thanh bên: mục của app thành một nhóm không in tên, xếp theo loại; mục dùng chung cuối", () => {
    const shared: MenuGroup = { id: "", label: "Chung", links: [], collapsible: false };
    expect(sidebarGroups(shared, store, null)).toEqual([shared]);
    const groups = sidebarGroups(shared, store, "kho");
    expect(groups).toHaveLength(2);
    expect(groups.at(-1)).toBe(shared);
    expect(groups[0]?.unlabelled).toBe(true);
    expect(groups[0]?.links.map((link) => link.label)).toEqual(
      kindGroups(store, "kho").flatMap((group) => group.links.map((link) => link.label)),
    );
    expect(sidebarGroups(shared, store, "khong-co")).toEqual([shared]);
  });
});

describe("ô chuyển app", () => {
  const items = [
    entry(SAMPLE_OWNER, "ask-example", "assistant"),
    ...store,
    entry("only-blocks", "b", "map", { on_menu: false }),
    entry("zeta", "z", "catalog", { app_name: null }),
  ];

  it("mỗi gói có mục trên menu một ô, nhóm mẫu của lõi cuối; mở app là mở mục đầu trên thanh bên", () => {
    const apps = appEntries(items);
    expect(apps.map((a) => [a.app, a.name, a.to, a.icon])).toEqual([
      ["kho", "Tên kho", "/apps/kho/overview", undefined],
      ["zeta", "zeta", "/apps/zeta/z", undefined],
      [SAMPLE_OWNER, "Tên core", "/apps/core/ask-example", undefined],
    ]);
  });

  it("biểu tượng là của gói, không phải của mục đầu; giá trị ngoài danh mục bị bỏ", () => {
    const icons = appIcons({
      platform_app_icons: [
        { app: "kho", icon: "box" },
        { app: "zeta", icon: "rocket" },
      ],
    });
    expect([...icons]).toEqual([["kho", "box"]]);
    expect(appEntries(items, icons).map((a) => [a.app, a.icon])).toEqual([
      ["kho", "box"],
      ["zeta", undefined],
      [SAMPLE_OWNER, undefined],
    ]);
    expect(appIcons(undefined).size).toBe(0);
  });

  it("app hiện tại lấy từ đường dẫn; trang dùng chung lấy app mở gần nhất nếu còn trên ô chuyển app", () => {
    const apps = appEntries(items);
    expect(appFromPath("/apps/kho/stores/12")).toBe("kho");
    expect(appFromPath("/tasks")).toBeNull();
    expect(appFromPath("/apps/%E0")).toBeNull();
    expect(shownApp("/apps/zeta/z", "kho", apps)).toBe("zeta");
    expect(shownApp("/", "kho", apps)).toBe("kho");
    // Gói vừa bị tắt hay chỉ có khối: thanh bên không giữ menu của nó.
    expect(shownApp("/", "gone", apps)).toBeNull();
    expect(shownApp("/apps/only-blocks/b", null, apps)).toBeNull();
    expect(shownApp("/packages", null, apps)).toBeNull();
  });
});

describe("nút tạo mới", () => {
  it("chỉ trỏ tới biểu mẫu có trong menu người xem đọc được, của chính gói, chưa bị org ẩn", () => {
    const items = [
      entry("kho", "receipt", "form", { on_menu: false }),
      entry("kho", "hidden-form", "form", { hidden: true }),
      entry("kho", "stores", "catalog"),
      entry("other", "issue", "form"),
    ];
    const actions = [
      { form: "receipt", label: "Lập phiếu nhập" },
      { form: "hidden-form", label: "Ẩn" },
      { form: "stores", label: "Không phải biểu mẫu" },
      { form: "issue", label: "Gói khác" },
      { form: "missing", label: "Vai trò khác" },
    ];
    expect(createLinks(items, "kho", actions)).toEqual([{ to: "/apps/kho/receipt", label: "Lập phiếu nhập" }]);
    expect(createLinks(items, "kho", undefined)).toEqual([]);
  });
});

describe("đưa mục lên, xuống ở chế độ Chỉnh sửa", () => {
  it("chỉ tới mục cùng nhóm loại, nhảy qua mục khác loại", () => {
    const components = ["catalog", "form", "cases", "catalog", "rules", "tasks"];
    expect(kindPositions(components, 0)).toEqual([0, 3]);
    expect(kindPositions(components, 3)).toEqual([0, 3]);
    expect(kindPositions(components, 2)).toEqual([2]);
    // Loại không có nhóm riêng cùng vào nhóm "Khác".
    expect(kindPositions(components, 4)).toEqual([4, 5]);
  });
});
