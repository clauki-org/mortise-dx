// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm phần dựng manifest của manifest.js (module njs của nginx, ADR 0090) trên Node: nginx chỉ thêm việc đọc tệp.

import { DEFAULT_THEME } from "@mantine/core";
import { describe, expect, it } from "vitest";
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
});
