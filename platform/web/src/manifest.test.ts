// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm phần dựng manifest của manifest.js (module njs của nginx, ADR 0090) trên Node: nginx chỉ thêm việc đọc tệp.

import { DEFAULT_THEME } from "@mantine/core";
import { describe, expect, it, vi } from "vitest";
import manifest from "../manifest.js";
import { BRAND_COLORS } from "./branding";
import { PRIMARY_SHADE } from "./theme";

const shipped = JSON.stringify({ name: "Mortise DX", short_name: "Mortise", color: "blue" });
const none = () => false;

describe("manifest theo branding.json", () => {
  it("lấy tên, tên ngắn, màu chính và mở thẳng Việc của tôi", () => {
    // Sắc 8 viết hoa để thấy manifest đổi về chữ thường như giao diện.
    const color = ["#000000", "#000001", "#000002", "#000003", "#000004", "#000005", "#000006", "#000007", "#0F6637"];
    const result = manifest.build(
      JSON.stringify({ name: "Công ty A", short_name: "A", color: [...color, "#000009"] }),
      shipped,
      none,
    );
    expect(result).toMatchObject({
      name: "Công ty A",
      short_name: "A",
      start_url: "/tasks",
      display: "standalone",
      theme_color: "#0f6637",
    });
  });

  it("màu có tên trùng sắc độ giao diện dùng làm màu chính", () => {
    for (const color of BRAND_COLORS) {
      const result = manifest.build(JSON.stringify({ name: "A", short_name: "A", color }), shipped, none);
      expect(result.theme_color, color).toBe(DEFAULT_THEME.colors[color][PRIMARY_SHADE]);
    }
  });

  it("tệp thiếu hay hỏng thì dùng thương hiệu mặc định của image", () => {
    expect(manifest.build(null, shipped, none).name).toBe("Mortise DX");
    expect(manifest.build("{hỏng", shipped, none).name).toBe("Mortise DX");
    expect(manifest.build(null, null, none).name).toBe("Mortise DX");
  });

  it("biểu tượng PNG có tệp mới ghi, logo SVG ghi cỡ any", () => {
    const branding = JSON.stringify({ name: "A", short_name: "A", color: "blue", logo: "/brand/logo.svg" });
    const result = manifest.build(branding, shipped, (path) => path.endsWith("icon-512.png"));
    expect(result.icons).toEqual([
      { src: "/brand/icon-512.png", sizes: "512x512", type: "image/png" },
      { src: "/brand/logo.svg", sizes: "any", type: "image/svg+xml" },
    ]);
  });

  it("bản ghi chỉnh trên giao diện thắng tệp; API không trả lời thì vẫn trả manifest", async () => {
    const served = async (reply: () => Promise<unknown>) => {
      vi.stubGlobal("ngx", { fetch: vi.fn(reply) });
      let body = "";
      const request = {
        variables: { branding_api: "http://workflow-api.invalid/v1/branding" },
        headersOut: {} as Record<string, string>,
        return: (_status: number, text: string) => {
          body = text;
        },
      };
      await manifest.serve(request);
      return JSON.parse(body) as { name: string };
    };
    const record = JSON.stringify({ name: "Công ty Điện lạnh Bắc Hà", short_name: "Bắc Hà", color: "indigo" });
    expect((await served(async () => ({ status: 200, text: async () => record }))).name).toBe(
      "Công ty Điện lạnh Bắc Hà",
    );
    // Không có tệp của bản cài trong môi trường kiểm thử, nên rơi về mặc định; điều cần kiểm là không ném lỗi.
    expect((await served(async () => ({ status: 404, text: async () => "{}" }))).name).toBe("Mortise DX");
    expect(
      (
        await served(async () => {
          throw new Error("timeout");
        })
      ).name,
    ).toBe("Mortise DX");
    vi.unstubAllGlobals();
  });

  it("bản ghi giữ trong vùng nhớ chung, lần xin sau không gọi workflow-api", async () => {
    const store = new Map<string, string>();
    const record = JSON.stringify({ name: "Bắc Hà", short_name: "Bắc Hà", color: "indigo" });
    const fetch = vi.fn(async () => ({ status: 200, text: async () => record }));
    vi.stubGlobal("ngx", {
      fetch,
      shared: {
        branding: { get: (key: string) => store.get(key), set: (key: string, value: string) => store.set(key, value) },
      },
    });
    const names: string[] = [];
    const request = {
      variables: { branding_api: "http://workflow-api.invalid/v1/branding" },
      headersOut: {} as Record<string, string>,
      return: (_status: number, text: string) => {
        names.push((JSON.parse(text) as { name: string }).name);
      },
    };
    await manifest.serve(request);
    await manifest.serve(request);
    expect(names).toEqual(["Bắc Hà", "Bắc Hà"]);
    expect(fetch).toHaveBeenCalledTimes(1);
    // Không có bản ghi cũng được giữ, để org chưa chỉnh không bị hỏi CSDL mỗi lần.
    store.clear();
    fetch.mockImplementation(async () => ({ status: 404, text: async () => "{}" }));
    await manifest.serve(request);
    await manifest.serve(request);
    expect(fetch).toHaveBeenCalledTimes(2);
    vi.unstubAllGlobals();
  });
});
