// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm phần vẽ của trang "Thương hiệu" (BrandingParts.tsx, ADR 0108): bản xem trước mang tên, khẩu hiệu, logo và màu
// nút của bản nháp; kết quả kiểm tương phản và lời báo sau khi lưu ghi bằng chữ. Dựng ra HTML bằng react-dom/server.

import { DEFAULT_THEME, MantineProvider } from "@mantine/core";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { BrandPreview, DraftCheck, SavedNotice } from "./BrandingParts";
import type { BrandingAdmin } from "./brandingAdmin";

const html = (node: ReactNode) =>
  renderToStaticMarkup(<MantineProvider>{node}</MantineProvider>).replace(/<style[^>]*>[^<]*<\/style>/g, "");

const draft = {
  name: "Công ty Điện lạnh Bắc Hà",
  short_name: "Bắc Hà",
  color: "grape",
  welcome: { tagline: "Lạnh nhanh, bền lâu" },
};

describe("trang Thương hiệu", () => {
  it("xem trước có tên, khẩu hiệu, logo và nút sắc 8 của màu chính", () => {
    const out = html(<BrandPreview draft={draft} logoSrc="/brand/logo.svg" />);
    expect(out).toContain("Công ty Điện lạnh Bắc Hà");
    expect(out).toContain("Lạnh nhanh, bền lâu");
    expect(out).toContain('src="/brand/logo.svg"');
    expect(out.toLowerCase()).toContain(DEFAULT_THEME.colors.grape[8]);
  });

  it("bản nháp có màu sai thì không vẽ xem trước", () => {
    expect(html(<BrandPreview draft={{ ...draft, color: "yellow" }} logoSrc={null} />)).not.toContain("Bắc Hà");
  });

  it("kiểm tương phản ghi lý do bằng chữ", () => {
    expect(html(<DraftCheck problems={[]} />)).toContain("Đạt độ tương phản AA");
    expect(html(<DraftCheck problems={["Tên ngắn: tối đa 24 ký tự."]} />)).toContain("Tên ngắn: tối đa 24 ký tự.");
  });

  it("sau khi lưu báo cả trang đăng nhập có đổi tên được không", () => {
    const result: BrandingAdmin = {
      org_tenant: "dmt",
      record: null,
      file_name: "Tên trong tệp",
      logo_max_bytes: 524288,
      login_name: "not_configured",
    };
    const out = html(<SavedNotice result={result} reset={false} />);
    expect(out).toContain("Đã lưu");
    expect(out).toContain("make env");
  });
});
