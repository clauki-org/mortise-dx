// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Biểu tượng không lặp trên thanh bên: nhóm "Chung" của lõi khi mọi mục cùng hiện (sharedMenu.ts), và menu của từng
// gói trong apps/ cùng mục mẫu của lõi (scripts/core-menu.yaml), tính cả nhóm "Chung" vì thanh bên hiện nhóm đó ngay
// dưới mục của app đang mở (ADR 0078). Mục `on_menu: false` không lên thanh bên nên không tính. Hai mục cùng hình thì
// người dùng phải đọc nhãn mới phân biệt được; bài này chặn trước khi gói lên bản cài. Gói mới thêm vào apps/ được
// kiểm mà không phải sửa bài. Biểu tượng của gói (`icon` ở đầu app.yaml) cũng không lặp giữa các gói.

import { describe, expect, it } from "vitest";
import { parse as parseYaml } from "yaml";
import { sharedGroup } from "./sharedMenu";

type Entry = { id: string; icon?: string; on_menu?: boolean };

const MENUS: Record<string, string> = import.meta.glob(
  ["../../../apps/*/app.yaml", "../../../scripts/core-menu.yaml"],
  {
    query: "?raw",
    import: "default",
    eager: true,
  },
);

/** Biểu tượng xuất hiện ở hơn một mục, kèm các mục đó. */
function repeated(entries: { id: string; icon?: string | null }[]): string[] {
  const byIcon = new Map<string, string[]>();
  for (const { id, icon } of entries) {
    if (icon) byIcon.set(icon, [...(byIcon.get(icon) ?? []), id]);
  }
  return [...byIcon.entries()].filter(([, ids]) => ids.length > 1).map(([icon, ids]) => `${icon}: ${ids.join(", ")}`);
}

// Nhóm Chung với mọi mục cùng hiện: quản trị org thấy đủ, nên đó là trường hợp dễ trùng nhất.
const SHARED = sharedGroup({ orgAdmin: true, tenantAdmin: true, authorities: true, simulator: true }).links.map(
  (link) => ({ id: `Chung: ${link.label}`, icon: link.icon }),
);

describe("biểu tượng không lặp trên thanh bên", () => {
  it("nhóm Chung khi mọi mục cùng hiện", () => {
    expect(SHARED.every((link) => link.icon)).toBe(true);
    expect(repeated(SHARED)).toEqual([]);
  });

  it.each(Object.keys(MENUS))("%s, kể cả với nhóm Chung", (path) => {
    const menu = (parseYaml(MENUS[path] ?? "") as { menu?: Entry[] }).menu ?? [];
    expect(repeated([...menu.filter((entry) => entry.on_menu !== false), ...SHARED])).toEqual([]);
  });

  // Ô chuyển app và trang chào hiện biểu tượng của gói (`icon` trong app.yaml) cạnh tên: hai gói cùng hình thì danh
  // sách app trông như có hai mục giống nhau.
  it("mỗi gói trong apps/ một biểu tượng của gói riêng", () => {
    const apps = Object.entries(MENUS)
      .filter(([path]) => path.includes("/apps/"))
      .map(([path, text]) => ({
        id: path.split("/").at(-2) ?? path,
        icon: (parseYaml(text) as { icon?: string }).icon,
      }));
    expect(repeated(apps)).toEqual([]);
  });

  it("tìm thấy menu của các gói", () => {
    expect(Object.keys(MENUS).length).toBeGreaterThan(1);
  });
});
