// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Biểu tượng không lặp trong một nhóm của thanh bên: nhóm "Chung" của lõi khi mọi mục cùng hiện (sharedMenu.ts), và
// menu của từng gói trong apps/ cùng mục mẫu của lõi (scripts/core-menu.yaml). Mục `on_menu: false` không lên thanh
// bên nên không tính. Hai mục cùng hình thì người dùng phải đọc nhãn mới phân biệt được; bài này chặn trước khi gói
// lên bản cài. Gói mới thêm vào apps/ được kiểm mà không phải sửa bài.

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

describe("biểu tượng không lặp trong một nhóm", () => {
  it("nhóm Chung khi mọi mục cùng hiện", () => {
    const group = sharedGroup({ orgAdmin: true, tenantAdmin: true, authorities: true, simulator: true });
    expect(group.links.every((link) => link.icon)).toBe(true);
    expect(repeated(group.links.map((link) => ({ id: link.label, icon: link.icon })))).toEqual([]);
  });

  it.each(Object.keys(MENUS))("%s", (path) => {
    const menu = (parseYaml(MENUS[path] ?? "") as { menu?: Entry[] }).menu ?? [];
    expect(repeated(menu.filter((entry) => entry.on_menu !== false))).toEqual([]);
  });

  it("tìm thấy menu của các gói", () => {
    expect(Object.keys(MENUS).length).toBeGreaterThan(1);
  });
});
