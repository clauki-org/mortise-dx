// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Kiểm phần không vẽ của trang "Thương hiệu" (ADR 0108): sửa bản nháp không để lại khóa rỗng, màu tự chọn ra mười sắc
// mà giao diện đọc được, bản nháp mà giao diện sẽ bỏ (sai hay dưới AA) thì trang không cho lưu, logo chỉ PNG hay WebP.

import { DEFAULT_THEME } from "@mantine/core";
import { describe, expect, it, vi } from "vitest";
import { parseBranding, parseTokens } from "./branding";
import {
  baseOf,
  draftProblems,
  fetchFileBranding,
  logoProblem,
  previewColors,
  shadesFrom,
  taglineOf,
  uploadedLogoPath,
  withField,
  withTagline,
} from "./brandingAdmin";

const draft = { name: "Công ty Điện lạnh Bắc Hà", short_name: "Bắc Hà", color: "blue" };

describe("bản nháp", () => {
  it("khẩu hiệu nằm trong welcome; bỏ trống thì bỏ khóa và mục welcome rỗng", () => {
    const withLine = withTagline(draft, "Lạnh nhanh, bền lâu");
    expect(withLine).toEqual({ ...draft, welcome: { tagline: "Lạnh nhanh, bền lâu" } });
    expect(taglineOf(withLine)).toBe("Lạnh nhanh, bền lâu");
    expect(withTagline(withLine, "  ")).toEqual(draft);
    const rich = { ...draft, welcome: { tagline: "A", intro: "Giới thiệu" } };
    expect(withTagline(rich, "")).toEqual({ ...draft, welcome: { intro: "Giới thiệu" } });
  });

  it("giá trị undefined là bỏ khóa, vì hợp đồng không nhận null", () => {
    expect(withField({ ...draft, logo: "/brand/logo.svg" }, "logo", undefined)).toEqual(draft);
  });

  it("bản nháp đúng thì giao diện đọc được, không có lý do chặn", () => {
    expect(draftProblems(draft)).toEqual([]);
    expect(parseBranding(draft)?.name).toBe("Công ty Điện lạnh Bắc Hà");
  });

  it("tên trống, quá dài hay màu dưới AA thì không lưu được", () => {
    expect(draftProblems({ ...draft, name: " " })).toEqual(["Tên đầy đủ: không được để trống."]);
    expect(draftProblems({ ...draft, short_name: "x".repeat(25) })).toEqual(["Tên ngắn: tối đa 24 ký tự."]);
    expect(draftProblems(withTagline(draft, "x".repeat(81)))).toEqual(["Khẩu hiệu: tối đa 80 ký tự."]);
    expect(draftProblems({ ...draft, color: "yellow" })).toHaveLength(1);
    const pale = draftProblems({ ...draft, color: shadesFrom("#fff3bf") });
    expect(pale.length).toBeGreaterThan(0);
    expect(pale[0]).toMatch(/^Độ tương phản chưa đạt: /);
  });
});

describe("màu tự chọn", () => {
  it("ra mười sắc từ sáng tới tối, màu chọn là sắc 6", () => {
    const shades = shadesFrom("#2F9E44");
    expect(shades).toHaveLength(10);
    expect(shades[6]).toBe("#2f9e44");
    expect(baseOf(shades)).toBe("#2f9e44");
    expect(shades[0]).toMatch(/^#[0-9a-f]{6}$/);
  });

  it("xanh lá đậm vừa đạt AA, nên có màu mà bảng màu có tên không có", () => {
    expect(draftProblems({ ...draft, color: shadesFrom("#2f9e44") })).toEqual([]);
  });
});

describe("xem trước", () => {
  it("nút chính là sắc 8 của màu chính, như theme của giao diện", () => {
    const tokens = parseTokens({ color: "indigo" });
    if (!tokens) throw new Error("tokens");
    expect(previewColors(tokens).button).toBe(DEFAULT_THEME.colors.indigo[8]);
  });
});

describe("logo", () => {
  it("chỉ PNG hay WebP, không quá cỡ", () => {
    expect(logoProblem({ type: "image/png", size: 1000 }, 2048)).toBeNull();
    expect(logoProblem({ type: "image/webp", size: 2048 }, 2048)).toBeNull();
    expect(logoProblem({ type: "image/svg+xml", size: 10 }, 2048)).toBe("Logo phải là ảnh PNG hay WebP.");
    expect(logoProblem({ type: "image/png", size: 4096 }, 2048)).toMatch(/lớn quá 2 KB/);
  });

  it("đường của logo tải lên đúng mẫu /brand/<tệp> của hợp đồng", () => {
    const path = uploadedLogoPath("0b5c3a52-8f43-4f5e-9d0c-3c2a1f7e9b10", "image/webp");
    expect(path).toBe("/brand/org-logo-0b5c3a52-8f43-4f5e-9d0c-3c2a1f7e9b10.webp");
    expect(parseBranding({ ...draft, logo: path })?.logo).toBe(path);
  });
});

describe("tệp của bản cài", () => {
  it("đọc nội dung thô; trang HTML hay lỗi thì null", async () => {
    const json = vi.fn(async () => Response.json(draft));
    expect(await fetchFileBranding(json as unknown as typeof fetch)).toEqual(draft);
    const html = vi.fn(async () => new Response("<html>", { headers: { "content-type": "text/html" } }));
    expect(await fetchFileBranding(html as unknown as typeof fetch)).toBeNull();
  });
});
