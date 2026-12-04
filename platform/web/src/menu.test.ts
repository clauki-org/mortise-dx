// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm thử menu của gói (menu.ts, menuIcons.tsx): đọc vai trò từ access token, lọc mục theo vai trò, địa chỉ của
// mục, gom mục thành nhóm theo gói, ý nghĩa biểu tượng khớp hợp đồng và có hình.

import { describe, expect, it } from "vitest";
import appSchema from "../../../contracts/app.schema.json?raw";
import {
  findItem,
  heldRole,
  homeGroups,
  isActive,
  isTenantAdmin,
  itemPath,
  MENU_ICONS,
  type MenuGroup,
  type MenuItem,
  menuIcon,
  packageGroups,
  recordPath,
  roleList,
  rolesOf,
  rowPath,
  SAMPLE_OWNER,
  visibleItems,
} from "./menu";
import { MENU_ICON_SHAPES } from "./menuIcons";

const base64url = (value: string) => btoa(value).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const tokenWith = (claims: object) => `header.${base64url(JSON.stringify(claims))}.signature`;

const entry = (item: string, roles: string[] | null, more: Partial<MenuItem> = {}): MenuItem => ({
  app: "example-app",
  app_name: "Gói ví dụ",
  item,
  label: item,
  component: "catalog",
  config: {},
  roles,
  icon: null,
  on_menu: true,
  ...more,
});

describe("rolesOf", () => {
  it("đọc vai trò realm trong access token", () => {
    expect(rolesOf(tokenWith({ realm_access: { roles: ["user", "manager"] } }))).toEqual(["user", "manager"]);
  });

  it("đọc được phần base64url có ký tự - và _", () => {
    // "~~~" mã hóa base64 thành "fn5+", base64url thành "fn5-": một bộ giải base64 thường sẽ không đọc được.
    const claims = { realm_access: { roles: ["user"] }, note: "~~~>>>???" };
    expect(base64url(JSON.stringify(claims))).toMatch(/[-_]/);
    expect(rolesOf(tokenWith(claims))).toEqual(["user"]);
  });

  it("token thiếu, hỏng hay không có vai trò thì coi như không có vai trò", () => {
    expect(rolesOf(undefined)).toEqual([]);
    expect(rolesOf("không-phải-token")).toEqual([]);
    expect(rolesOf("a.@@@.b")).toEqual([]);
    expect(rolesOf(tokenWith({ sub: "x" }))).toEqual([]);
    expect(rolesOf(tokenWith({ realm_access: { roles: "user" } }))).toEqual([]);
  });
});

describe("heldRole", () => {
  it("vai trò đầu tiên trong danh sách khai mà token có; bỏ trống là user", () => {
    expect(heldRole(["manager", "tenant_admin"], ["user", "tenant_admin"])).toBe("tenant_admin");
    expect(heldRole(["manager", "tenant_admin"], ["user", "manager", "tenant_admin"])).toBe("manager");
    expect(heldRole("manager", ["user", "tenant_admin"])).toBeUndefined();
    expect(heldRole(undefined, ["user"])).toBe("user");
  });

  it("role sai dạng không làm trang lỗi; bộ kiểm cấu hình báo vai trò không hợp lệ", () => {
    expect(roleList(5 as unknown as string)).toEqual(["5"]);
  });
});

describe("isTenantAdmin", () => {
  it("chỉ vai trò tenant_admin là quản trị đơn vị", () => {
    expect(isTenantAdmin(tokenWith({ realm_access: { roles: ["user", "tenant_admin"] } }))).toBe(true);
    expect(isTenantAdmin(tokenWith({ realm_access: { roles: ["user", "manager", "rollup_reader"] } }))).toBe(false);
    expect(isTenantAdmin(undefined)).toBe(false);
  });
});

describe("visibleItems", () => {
  const items = [entry("everyone", null), entry("empty", []), entry("managers", ["manager"])];

  it("mục không khai vai trò hay khai rỗng là của mọi người", () => {
    expect(visibleItems(items, ["user"]).map((item) => item.item)).toEqual(["everyone", "empty"]);
  });

  it("mục có khai vai trò hiện khi người dùng có một vai trò trùng", () => {
    expect(visibleItems(items, ["user", "manager"]).map((item) => item.item)).toEqual([
      "everyone",
      "empty",
      "managers",
    ]);
  });
});

describe("địa chỉ của mục", () => {
  it("đặt dưới /apps/<gói>/<mục> và tìm lại được từ hai phần đó", () => {
    const items = [entry("records", null)];
    expect(itemPath(items[0] as MenuItem)).toBe("/apps/example-app/records");
    expect(findItem(items, "example-app", "records")).toBe(items[0]);
    expect(findItem(items, "example-app", "other")).toBeUndefined();
  });

  it("liên kết chung tới chi tiết dòng mã hóa khóa, để khóa có / hay % mở đúng dòng", () => {
    expect(recordPath("example-app", "records", "a/b%")).toBe("/apps/example-app/records/a%2Fb%25");
    expect(rowPath("/apps/x/y", 12)).toBe("/apps/x/y/12");
  });
});

describe("nhóm trên menu", () => {
  const summary = (groups: MenuGroup[]) =>
    groups.map((group) => [group.label, group.collapsible, group.links.map((link) => link.label)]);

  it("gom theo gói dưới tên gói, theo thứ tự câu truy vấn; nhóm mẫu của lõi đánh dấu là nhóm phụ", () => {
    const items = [
      entry("a1", null, { app: "alpha", app_name: "Gói Một" }),
      entry("a2", null, { app: "alpha", app_name: "Gói Một" }),
      entry("s1", null, { app: SAMPLE_OWNER, app_name: "Mẫu thử" }),
      entry("z1", null, { app: "zeta", app_name: "Gói Hai" }),
    ];
    expect(summary(packageGroups(items))).toEqual([
      ["Gói Một", false, ["a1", "a2"]],
      ["Mẫu thử", true, ["s1"]],
      ["Gói Hai", false, ["z1"]],
    ]);
  });

  it("bản cài tắt nhóm mẫu (MORTISE_SAMPLE_MENU=hidden) thì không có nhóm Mẫu thử, mục vẫn tìm được theo địa chỉ", () => {
    const items = [
      entry("a1", null, { app: "alpha", app_name: "Gói Một" }),
      entry("s1", null, { app: SAMPLE_OWNER, app_name: "Mẫu thử", on_menu: false }),
      entry("s2", null, { app: SAMPLE_OWNER, app_name: "Mẫu thử", on_menu: false }),
    ];
    // Nhóm không có mục nào lên menu thì không có, nên ô chuyển app (appNav.ts) cũng không có app Mẫu thử.
    expect(summary(packageGroups(items))).toEqual([["Gói Một", false, ["a1"]]]);
    expect(findItem(items, SAMPLE_OWNER, "s1")?.label).toBe("s1");
  });

  it("giữ thứ tự mục như câu truy vấn trả về", () => {
    const items = [entry("c", null), entry("a", null), entry("b", null)];
    expect(packageGroups(items)[0]?.links.map((link) => link.label)).toEqual(["c", "a", "b"]);
  });

  it("dòng chưa có tên gói (nạp trước khi bảng có cột) dùng mã gói làm tên nhóm", () => {
    expect(packageGroups([entry("x", null, { app_name: null })])[0]?.label).toBe("example-app");
    expect(packageGroups([entry("x", null, { app_name: "  " })])[0]?.label).toBe("example-app");
  });

  it("trang chủ có ô cho nhóm của gói theo thứ tự của menu, không có ô cho nhóm mẫu của lõi", () => {
    const items = [
      entry("s1", null, { app: SAMPLE_OWNER, app_name: "Mẫu thử" }),
      entry("a1", null, { app: "alpha", app_name: "Gói Một" }),
      entry("z1", null, { app: "zeta", app_name: "Gói Hai" }),
    ];
    expect(summary(homeGroups(items))).toEqual([
      ["Gói Một", false, ["a1"]],
      ["Gói Hai", false, ["z1"]],
    ]);
  });

  it("khối chỉ đặt trên trang (on_menu false) không lên thanh bên hay trang chủ nhưng vẫn tìm được theo địa chỉ", () => {
    const items = [entry("page", null), entry("block", null, { on_menu: false })];
    expect(summary(packageGroups(items))).toEqual([["Gói ví dụ", false, ["page"]]]);
    expect(summary(homeGroups(items))).toEqual([["Gói ví dụ", false, ["page"]]]);
    expect(findItem(items, "example-app", "block")?.item).toBe("block");
  });

  it("liên kết mang địa chỉ và biểu tượng của mục; ý nghĩa lạ thì không có biểu tượng", () => {
    const [group] = packageGroups([entry("r", null, { icon: "map" }), entry("q", null, { icon: "nope" })]);
    expect(group?.links).toEqual([
      { to: "/apps/example-app/r", label: "r", icon: "map" },
      { to: "/apps/example-app/q", label: "q", icon: null },
    ]);
  });
});

describe("mục đang mở", () => {
  it("là địa chỉ của mục hay trang bên dưới, không phải mục có tên bắt đầu giống", () => {
    expect(isActive("/apps/a/items", "/apps/a/items")).toBe(true);
    expect(isActive("/apps/a/items/42", "/apps/a/items")).toBe(true);
    expect(isActive("/apps/a/items-old", "/apps/a/items")).toBe(false);
  });

  it("trang chủ (/) chỉ là mục đang mở khi ở đúng /, không phải ở mọi trang", () => {
    expect(isActive("/", "/")).toBe(true);
    expect(isActive("/tasks", "/")).toBe(false);
    expect(isActive("/apps/a/items", "/")).toBe(false);
  });
});

describe("biểu tượng", () => {
  it("danh mục ý nghĩa trùng `icon` trong contracts/app.schema.json", () => {
    const schema = JSON.parse(appSchema);
    expect(schema.properties.menu.items.properties.icon.enum).toEqual([...MENU_ICONS]);
  });

  it("mỗi ý nghĩa có một hình riêng", () => {
    const shapes = MENU_ICONS.map((icon) => MENU_ICON_SHAPES[icon]);
    expect(shapes.every(Boolean)).toBe(true);
    expect(new Set(shapes).size).toBe(MENU_ICONS.length);
  });

  it("chỉ nhận giá trị trong danh mục", () => {
    expect(menuIcon("chart")).toBe("chart");
    expect(menuIcon("constructor")).toBeNull();
    expect(menuIcon(null)).toBeNull();
  });
});
