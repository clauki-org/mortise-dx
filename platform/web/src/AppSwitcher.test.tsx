// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm cách ô chuyển app vẽ lúc đầu (AppSwitcher.tsx, ADR 0078): nút có chữ "Chọn ứng dụng" kèm tên app đang hiện làm
// tên truy cập, báo trạng thái đóng bằng aria-expanded, danh sách app chưa có trong trang; hình trên nút là biểu
// tượng của gói, gói không khai thì hình chung. Dựng ra HTML bằng
// react-dom/server, không cần trình duyệt; mở danh sách và tiêu điểm kiểm ở e2e (keyboard.spec.ts).

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { AppSwitcher } from "./AppSwitcher";
import type { AppEntry } from "./appNav";

const apps: AppEntry[] = [
  { app: "kho", name: "Kho", to: "/apps/kho/stores", icon: "box" },
  { app: "xa", name: "Cơ sở", to: "/apps/xa/overview" },
  { app: "tin", name: "Tin", to: "/apps/tin/posts", icon: "news" },
];

const html = (current: string | null, list = apps) =>
  renderToStaticMarkup(
    <MantineProvider>
      <MemoryRouter>
        <AppSwitcher apps={list} current={current} />
      </MemoryRouter>
    </MantineProvider>,
  ).replace(/<style[^>]*>[^<]*<\/style>/g, "");

describe("AppSwitcher", () => {
  it("nút đóng lúc đầu, chữ trên nút nêu app đang hiện, danh sách chưa vẽ", () => {
    const page = html("kho");
    expect(page).toContain('aria-expanded="false"');
    expect(page).toMatch(/aria-controls="[^"]+"/);
    expect(page).toContain("Chọn ứng dụng");
    expect(page).toContain(">Kho<");
    expect(page).not.toContain("Ứng dụng đang bật");
  });

  it("hình trên nút là biểu tượng của gói đang hiện; gói không khai biểu tượng thì hình chung", () => {
    // Tabler ghi tên hình vào class của svg: tabler-icon-package là box, tabler-icon-news là news.
    expect(html("kho")).toContain("tabler-icon-package");
    expect(html("tin")).toContain("tabler-icon-news");
    expect(html("xa")).toContain("tabler-icon-apps");
  });

  it("chưa có app đang hiện thì nói chưa chọn; không có app nào thì không có ô", () => {
    expect(html(null)).toContain("Chưa chọn");
    expect(html(null, [])).toBe("");
  });
});
