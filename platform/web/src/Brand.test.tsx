// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm tên và logo của bản cài (Brand.tsx) trên thanh trên và màn hình chờ đăng nhập: logo của mẫu cài hiện cạnh tên
// với alt rỗng, bản cài không khai logo thì chỉ có tên. Dựng ra HTML bằng react-dom/server.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
// ?raw: image web dựng với ngữ cảnh platform/web, không có presets/; tsc không mở tệp ?raw nên build vẫn qua.
import chinhQuyen from "../../../presets/chinh-quyen/brand/branding.json?raw";
import dienMatTroi from "../../../presets/dien-mat-troi/brand/branding.json?raw";
import { Brand } from "./Brand";
import { type Branding, BrandingContext, DEFAULT_BRANDING, parseBranding } from "./branding";

const render = (branding: Branding, compact = false) =>
  renderToStaticMarkup(
    <BrandingContext value={branding}>
      <MantineProvider>
        <Brand compact={compact} />
      </MantineProvider>
    </BrandingContext>,
  );

describe("Brand", () => {
  it.each([
    ["chinh-quyen", chinhQuyen],
    ["dien-mat-troi", dienMatTroi],
  ])("mẫu cài %s đọc được và hiện logo cạnh tên", (_, file) => {
    const branding = parseBranding(JSON.parse(file));
    expect(branding?.logo).toBe("/brand/logo.svg");
    const html = render(branding as Branding, true);
    // alt rỗng: tên đã đứng ngay cạnh, trình đọc màn hình không đọc tên hai lần.
    expect(html).toMatch(/<img src="\/brand\/logo.svg" alt=""/);
    expect(html).toContain(branding?.shortName);
    expect(html).toContain(branding?.name);
  });

  it("bản cài không khai logo thì chỉ có tên", () => {
    const html = render(DEFAULT_BRANDING);
    expect(html).not.toContain("<img");
    expect(html).toContain(DEFAULT_BRANDING.name);
  });
});
