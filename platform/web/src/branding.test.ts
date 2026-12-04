// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm thử thương hiệu theo bản cài (branding.ts): đọc tệp đúng, bỏ cả tệp khi sai một trường, và mọi kiểu hỏng của
// /branding.json đều rơi về thương hiệu mặc định thay vì chặn lần vẽ đầu.

import { afterEach, describe, expect, it, vi } from "vitest";
import { applyFavicon, DEFAULT_BRANDING, loadBranding, parseBranding } from "./branding";
import { ROLE_LABEL_DEFAULTS } from "./roleLabels";

const valid = {
  name: "Cổng số Tỉnh Thanh Lam",
  short_name: "Tỉnh Thanh Lam",
  logo: "/brand/logo.svg",
  color: "indigo",
};

const respond = (body: string, contentType: string, status = 200): typeof fetch =>
  vi.fn(async () => new Response(body, { status, headers: { "content-type": contentType } }));

describe("parseBranding", () => {
  it("đọc tệp đúng hợp đồng, logo không bắt buộc", () => {
    expect(parseBranding(valid)).toEqual({
      name: "Cổng số Tỉnh Thanh Lam",
      shortName: "Tỉnh Thanh Lam",
      assistantName: "ClauKi",
      logo: "/brand/logo.svg",
      theme: { color: "indigo", radius: 6, font: "be-vietnam-pro", background: "gray" },
      roleLabels: ROLE_LABEL_DEFAULTS,
    });
    expect(
      parseBranding({ ...valid, secondary_color: "grape", radius: 4, font: "system", background: "white" })?.theme,
    ).toEqual({ color: "indigo", secondaryColor: "grape", radius: 4, font: "system", background: "white" });
    const { logo: _, ...noLogo } = valid;
    expect(parseBranding(noLogo)).not.toHaveProperty("logo");
    expect(parseBranding({ ...valid, assistant_name: "Trợ lý Lam" })?.assistantName).toBe("Trợ lý Lam");
  });

  it.each([
    ["logo ở origin khác", { ...valid, logo: "https://cdn.example.org/logo.svg" }],
    ["logo không có máy chủ nhưng khác origin", { ...valid, logo: "//cdn.example.org/brand/logo.svg" }],
    ["logo ngoài /brand/", { ...valid, logo: "/assets/logo.svg" }],
    ["logo thoát khỏi /brand/", { ...valid, logo: "/brand/../index.html" }],
    ["màu không đạt tương phản", { ...valid, color: "teal" }],
    ["thiếu tên ngắn", { name: valid.name, color: "blue" }],
    ["tên trợ lý chỉ có khoảng trắng", { ...valid, assistant_name: "  " }],
    ["tên chỉ có khoảng trắng", { ...valid, name: "   " }],
    ["trường lạ", { ...valid, theme: "dark" }],
    ["bo góc ngoài danh sách", { ...valid, radius: 5 }],
    ["phông không đóng gói", { ...valid, font: "Comic Sans MS" }],
    ["nền là mã màu", { ...valid, background: "#ffffff" }],
    ["màu phụ không đạt tương phản", { ...valid, secondary_color: "teal" }],
    ["không phải đối tượng", ["Mortise"]],
    ["null", null],
  ])("bỏ cả tệp khi %s", (_, value) => {
    expect(parseBranding(value)).toBeNull();
  });
});

describe("loadBranding", () => {
  afterEach(() => vi.restoreAllMocks());

  it("dùng tệp của bản cài khi đúng", async () => {
    const branding = await loadBranding(respond(JSON.stringify(valid), "application/json"));
    expect(branding.name).toBe("Cổng số Tỉnh Thanh Lam");
    expect(branding.theme.color).toBe("indigo");
  });

  it("bản ghi chỉnh trên giao diện thắng tệp; chưa có bản ghi (404) hay bản ghi sai thì đọc tệp", async () => {
    const answers: Record<string, () => Response> = {
      "/v1/branding": () => Response.json({ ...valid, name: "Công ty Điện lạnh Bắc Hà" }),
      "/branding.json": () => Response.json(valid),
    };
    const fetcher = vi.fn(async (path: string) => answers[path]?.() ?? new Response("", { status: 404 }));
    expect((await loadBranding(fetcher as unknown as typeof fetch)).name).toBe("Công ty Điện lạnh Bắc Hà");

    answers["/v1/branding"] = () => Response.json({ error: "Org chưa chỉnh thương hiệu" }, { status: 404 });
    expect((await loadBranding(fetcher as unknown as typeof fetch)).name).toBe("Cổng số Tỉnh Thanh Lam");

    vi.spyOn(console, "warn").mockImplementation(() => {});
    answers["/v1/branding"] = () => Response.json({ ...valid, color: Array(10).fill("#ffffff") });
    expect((await loadBranding(fetcher as unknown as typeof fetch)).name).toBe("Cổng số Tỉnh Thanh Lam");
  });

  it("thương hiệu mặc định đọc từ brand/branding.json", () => {
    expect(DEFAULT_BRANDING.name).toBe("Mortise DX");
  });

  it.each([
    // Máy chủ phát triển (và nginx nếu thiếu location riêng) trả index.html với mã 200 cho tệp không có.
    ["trang HTML với mã 200", respond("<!doctype html><html></html>", "text/html")],
    ["404", respond("not found", "text/plain", 404)],
    ["JSON hỏng", respond("{ name: ", "application/json")],
    ["sai hợp đồng", respond(JSON.stringify({ ...valid, color: "yellow" }), "application/json")],
    [
      "lỗi mạng",
      vi.fn(async () => {
        throw new TypeError("Failed to fetch");
      }),
    ],
  ])("rơi về mặc định khi %s", async (_, fetcher) => {
    vi.spyOn(console, "warn").mockImplementation(() => {});
    expect(await loadBranding(fetcher as typeof fetch)).toEqual(DEFAULT_BRANDING);
  });
});

describe("applyFavicon", () => {
  // Môi trường kiểm thử không có DOM; chỉ cần head và createElement, đúng phần hàm dùng.
  const fakeDocument = () => {
    const added: Record<string, string>[] = [];
    const doc = {
      head: { appendChild: (node: Record<string, string>) => added.push(node) },
      createElement: () => ({}),
    } as unknown as Pick<Document, "head" | "createElement">;
    return { doc, added };
  };

  it("gắn logo SVG của bản cài làm biểu tượng tab", () => {
    const { doc, added } = fakeDocument();
    applyFavicon(doc, "/brand/logo.svg");
    expect(added).toEqual([{ rel: "icon", href: "/brand/logo.svg", type: "image/svg+xml" }]);
  });

  it("ảnh PNG không ghi loại SVG", () => {
    const { doc, added } = fakeDocument();
    applyFavicon(doc, "/brand/logo.png");
    expect(added).toEqual([{ rel: "icon", href: "/brand/logo.png" }]);
  });

  it("không có logo thì không gắn gì", () => {
    const { doc, added } = fakeDocument();
    applyFavicon(doc, undefined);
    expect(added).toEqual([]);
  });
});
