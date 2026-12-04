// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Bố cục chung ở hai cỡ màn hình máy tính: tên nhóm trên thanh bên ("CHUNG", "DANH MỤC") hiện đủ chữ, không bị cắt ở
// mép trái do vùng cuộn của thanh bên rộng hơn thanh bên và cuộn ngang (Shell.tsx). Bài mở app đầu tiên trên ô chuyển
// app để có cả nhóm dùng chung lẫn nhóm của app; không biết tên app hay từ ngữ của lĩnh vực nào.

import { expect, test } from "@playwright/test";
import { appList, appSwitcher, sidebar, signIn } from "./support.ts";

for (const width of [1280, 1920]) {
  test(`tên nhóm trên thanh bên hiện đủ chữ ở bề rộng ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await signIn(page, "user.a");
    const nav = sidebar(page);
    await expect(nav).toHaveAttribute("aria-busy", "false");
    await appSwitcher(page).click();
    await appList(page).getByRole("link").first().click();
    // Nhóm dùng chung và ít nhất một nhóm của app vừa chọn.
    await expect.poll(() => nav.getByRole("group").count()).toBeGreaterThan(1);

    const problems = await nav.evaluate((element) => {
      const found: string[] = [];
      const viewport = element.querySelector(".mantine-ScrollArea-viewport");
      if (viewport && viewport.scrollLeft !== 0) found.push(`thanh bên đang cuộn ngang ${viewport.scrollLeft}px`);
      if (viewport && viewport.scrollWidth > viewport.clientWidth)
        found.push(`nội dung thanh bên rộng ${viewport.scrollWidth}px, hơn thanh bên ${viewport.clientWidth}px`);
      const box = (viewport ?? element).getBoundingClientRect();
      for (const group of element.querySelectorAll('[role="group"]')) {
        const id = group.getAttribute("aria-labelledby");
        const heading = id ? element.ownerDocument.getElementById(id) : null;
        // Tên nhóm của app chỉ dành cho trình đọc màn hình (MenuNav.tsx): nó cố ý thu về 1px, không phải bị cắt.
        if (!heading || heading.closest(".mantine-VisuallyHidden-root")) continue;
        const rect = heading.getBoundingClientRect();
        if (rect.left < box.left || rect.right > box.right || heading.scrollWidth > heading.clientWidth)
          found.push(`tên nhóm "${heading.textContent}" bị cắt`);
      }
      return found;
    });
    expect(problems).toEqual([]);
  });
}
