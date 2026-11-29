// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm trang chào cho khách (Welcome.tsx, ADR 0077) và phần đọc dữ liệu của nó (welcome.ts): tên org, ứng dụng, liên
// hệ hiện đúng; thương hiệu chỉ có tên và logo vẫn có trang đủ phần; mục welcome sai làm bỏ cả tệp thương hiệu như
// trường sai khác; tệp danh sách ứng dụng thiếu hay hỏng thì trang chỉ không có phần ứng dụng.

import { MantineProvider } from "@mantine/core";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import appSchemaText from "../../../contracts/app.schema.json?raw";
import welcomeAppsText from "../../../contracts/welcome-apps.schema.json?raw";
import chinhQuyen from "../../../presets/chinh-quyen/brand/branding.json?raw";
import dienMatTroi from "../../../presets/dien-mat-troi/brand/branding.json?raw";
import { type Branding, BrandingContext, DEFAULT_BRANDING, parseBranding } from "./branding";
import { Welcome } from "./Welcome";
import { APP_ICONS, loadPublicApps, type PublicApp, parsePublicApps } from "./welcome";

const apps: PublicApp[] = [
  { name: "Kho", description: "Kho, mặt hàng, phiếu nhập, phiếu xuất.", icon: "box" },
  { name: "Gói không mô tả" },
];

const render = (branding: Branding, list: PublicApp[] = apps) =>
  renderToStaticMarkup(
    <BrandingContext value={branding}>
      <MantineProvider>
        <Welcome apps={list} onSignIn={() => undefined} />
      </MantineProvider>
    </BrandingContext>,
  ).replace(/<style[^>]*>[^<]*<\/style>/g, "");

const base = { name: "Cổng số Tỉnh Thanh Lam", short_name: "Tỉnh Thanh Lam", color: "blue" };

describe("Welcome", () => {
  it("hiện tên org, ứng dụng và liên hệ của mẫu cài", () => {
    const branding = parseBranding(JSON.parse(chinhQuyen)) as Branding;
    expect(branding.welcome?.contacts.length).toBeGreaterThan(0);
    const html = render(branding);
    expect(html).toContain("Cổng số Tỉnh Thanh Lam");
    expect(html).toContain(branding.welcome?.intro);
    expect(html.match(/<h1[^>]*>/g)).toHaveLength(1);
    expect(html).toContain("Chào mừng đến với Tỉnh Thanh Lam");
    expect(html).toContain("Ứng dụng đang mở");
    expect(html).toContain("tabler-icon-package");
    expect(html).toContain("tabler-icon-apps");
    expect(html).toContain('href="#ung-dung"');
    expect(html).toContain('href="#lien-he"');
    expect(html).toContain("Kho, mặt hàng, phiếu nhập, phiếu xuất.");
    expect(html).toContain("Gói không mô tả");
    expect(html).toContain("vanphong@thanh-lam.example.invalid");
    expect(html).toContain("Giờ làm việc");
    expect(html).toContain("Vận hành trên Mortise DX · Dữ liệu minh họa, hư cấu");
    expect(html).toContain('href="https://thanh-lam.example.invalid/" target="_blank" rel="noopener noreferrer"');
  });

  it("có đúng một nút Đăng nhập", () => {
    const html = render(parseBranding(JSON.parse(dienMatTroi)) as Branding);
    expect(html.match(/<button[^>]*>/g)).toHaveLength(1);
    expect(html.match(/Đăng nhập<\/span>/g)).toHaveLength(1);
  });

  it("thương hiệu chỉ có tên và logo vẫn có đầu trang, câu mời và chân trang, không có khối rỗng", () => {
    const html = render({ ...DEFAULT_BRANDING, logo: "/brand/logo.svg" }, []);
    expect(html).toContain("Mortise DX");
    expect(html).toContain("<header");
    expect(html).toContain("<footer");
    expect(html).toContain("tài khoản do đơn vị cấp");
    expect(html).not.toContain("Ứng dụng đang mở");
    expect(html).not.toContain('href="#');
    expect(html).not.toContain("Liên hệ");
    expect(html).not.toContain("Giờ làm việc");
  });
});

describe("mục welcome của branding.json", () => {
  it("mọi trường tùy chọn, mục rỗng cũng được", () => {
    expect(parseBranding({ ...base, welcome: {} })?.welcome).toEqual({ contacts: [], hours: [], links: [] });
    expect(parseBranding(base)).not.toHaveProperty("welcome");
  });

  it.each([
    ["liên kết javascript:", { links: [{ label: "x", url: "javascript:alert(1)" }] }],
    ["liên kết http", { links: [{ label: "x", url: "http://thanh-lam.example.invalid/" }] }],
    ["liên hệ thiếu giá trị", { contacts: [{ label: "Điện thoại" }] }],
    ["liên hệ có trường lạ", { contacts: [{ label: "a", value: "b", href: "tel:0" }] }],
    ["giờ làm việc rỗng", { hours: [" "] }],
    ["trường lạ", { phone: "0000" }],
    ["giới thiệu quá dài", { intro: "a".repeat(601) }],
    ["dòng chân trang rỗng", { note: " " }],
  ])("bỏ cả tệp khi %s", (_, welcome) => {
    expect(parseBranding({ ...base, welcome })).toBeNull();
  });
});

describe("danh sách ứng dụng công khai", () => {
  it("bỏ riêng phần tử sai, giữ phần còn lại", () => {
    expect(
      parsePublicApps({ apps: [{ name: "Kho", description: "Mô tả" }, { name: "" }, "x", { name: "Giao việc" }] }),
    ).toEqual([{ name: "Kho", description: "Mô tả" }, { name: "Giao việc" }]);
    expect(parsePublicApps(["Kho"])).toEqual([]);
  });

  it("giữ biểu tượng trong danh mục, bỏ riêng biểu tượng lạ", () => {
    expect(
      parsePublicApps({
        apps: [
          { name: "Kho", icon: "box" },
          { name: "Việc", icon: "IconRocket" },
        ],
      }),
    ).toEqual([{ name: "Kho", icon: "box" }, { name: "Việc" }]);
  });

  // ?raw như menu.test.ts: image web dựng từ platform/web, nhập JSON thường thì tsc -b phải đọc tệp ngoài thư mục đó.
  it("danh mục biểu tượng trùng hai hợp đồng", () => {
    const appSchema = JSON.parse(appSchemaText);
    const welcomeAppsSchema = JSON.parse(welcomeAppsText);
    expect(appSchema.properties.icon.enum).toEqual([...APP_ICONS]);
    expect(welcomeAppsSchema.properties.apps.items.properties.icon.enum).toEqual([...APP_ICONS]);
  });

  it("thiếu tệp, trả index.html hay lỗi mạng thì rỗng", async () => {
    const html = vi.fn(async () => new Response("<!doctype html>", { headers: { "content-type": "text/html" } }));
    expect(await loadPublicApps(html)).toEqual([]);
    expect(await loadPublicApps(vi.fn(async () => new Response("", { status: 404 })))).toEqual([]);
    expect(await loadPublicApps(vi.fn(async () => Promise.reject(new Error("mạng"))))).toEqual([]);
    const ok = vi.fn(
      async () =>
        new Response(JSON.stringify({ apps: [{ name: "Kho" }] }), { headers: { "content-type": "application/json" } }),
    );
    expect(await loadPublicApps(ok)).toEqual([{ name: "Kho" }]);
  });
});
