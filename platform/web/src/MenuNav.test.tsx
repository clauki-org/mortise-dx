// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm cách thanh bên vẽ nhóm (MenuNav.tsx): mỗi nhóm có tên làm nhãn, liên kết mang nhãn của mục và biểu tượng ẩn
// khỏi trình đọc màn hình, mục của trang đang mở được đánh dấu. Dựng ra HTML bằng react-dom/server, không cần trình
// duyệt.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { MenuNav } from "./MenuNav";
import type { MenuGroup } from "./menu";

const groups: MenuGroup[] = [
  { id: "", label: "Chung", links: [{ to: "/tasks", label: "Việc", icon: "inbox" }], collapsible: false },
  { id: "x:Danh mục", label: "Danh mục", links: [{ to: "/apps/x/one", label: "Một", icon: null }], collapsible: false },
];

// Bỏ thẻ <style> mà Mantine chèn: trong đó có sẵn `display: none` của các lớp ẩn theo bề rộng.
const html = (pathname: string) =>
  renderToStaticMarkup(
    <MantineProvider>
      <MemoryRouter>
        <MenuNav groups={groups} pathname={pathname} onNavigate={() => {}} />
      </MemoryRouter>
    </MantineProvider>,
  ).replace(/<style[^>]*>[^<]*<\/style>/g, "");

describe("MenuNav", () => {
  it("nhóm có nhãn, liên kết có biểu tượng ẩn với trình đọc màn hình", () => {
    const page = html("/tasks");
    expect(page.match(/role="group"/g)).toHaveLength(2);
    expect(page).toMatch(/aria-labelledby="[^"]+"/);
    expect(page).toContain('href="/tasks"');
    expect(page).toMatch(/<svg[^>]*aria-hidden="true"/);
  });

  it("mọi nhóm mở, không có nút thu gọn; mục của trang đang mở được đánh dấu", () => {
    const page = html("/apps/x/one/12");
    expect(page).not.toContain("aria-expanded");
    expect(page).toContain('href="/apps/x/one"');
    expect(page).toMatch(/data-active="true"[^>]*href="\/apps\/x\/one"|href="\/apps\/x\/one"[^>]*data-active="true"/);
  });
});
