// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần không vẽ của trang "Thương hiệu" (BrandingPage.tsx, ADR 0108): gọi /v1/workflow/branding theo
// contracts/workflow-api.openapi.json, sửa bản nháp (nội dung đúng contracts/branding.schema.json), sinh mười sắc độ từ
// một màu tự chọn, kiểm bản nháp như giao diện sẽ đọc nó (branding.ts, themeContrast.ts) trước khi gửi. workflow-api
// giữ khóa quản trị Keycloak, kiểm quyền và kiểm lại; trang chỉ gửi nội dung thương hiệu.

import { callApi } from "./api";
import { BRAND_COLORS, type BrandColor, parseBranding, parseTokens, type ThemeTokens } from "./branding";
import { mix } from "./contrast";
import { contrastProblems, lightTheme, resolveValue } from "./themeContrast";

/** Nội dung branding.json như trong tệp: khóa của hợp đồng, chưa đọc thành Branding. */
export type BrandingJson = Record<string, unknown>;

export type BrandingRecord = { branding: BrandingJson; updated_by: string; updated_at: string };

export type BrandingAdmin = {
  org_tenant: string;
  record: BrandingRecord | null;
  /** Tên trong branding.json của bản cài; null khi máy chủ không đọc được tệp */
  file_name: string | null;
  logo_max_bytes: number;
  /** Lần ghi vừa rồi có đổi được tên trên trang đăng nhập không */
  login_name: "ok" | "not_configured" | "failed";
};

const PATH = "/v1/workflow/branding";

export const fetchBrandingAdmin = (token: string | undefined) => callApi<BrandingAdmin>(PATH, token);

export const saveBranding = (token: string | undefined, branding: BrandingJson) =>
  callApi<BrandingAdmin>(PATH, token, { method: "PUT", body: JSON.stringify(branding) });

/** Bỏ bản ghi: giao diện và trang đăng nhập dùng lại branding.json của bản cài. */
export const resetBranding = (token: string | undefined) => callApi<BrandingAdmin>(PATH, token, { method: "DELETE" });

/** Nội dung /branding.json của bản cài làm điểm xuất phát khi org chưa có bản ghi; null khi không đọc được. */
export async function fetchFileBranding(fetcher: typeof fetch = fetch): Promise<BrandingJson | null> {
  try {
    const response = await fetcher("/branding.json");
    if (!response.ok || !response.headers.get("content-type")?.includes("application/json")) return null;
    const body: unknown = await response.json();
    return typeof body === "object" && body !== null && !Array.isArray(body) ? (body as BrandingJson) : null;
  } catch {
    return null;
  }
}

// Logo tải lên chỉ là PNG hay WebP: SVG chạy được script khi mở thẳng, và quét mã độc không làm SVG an toàn. Máy chủ
// và CSDL kiểm lại cả kiểu lẫn cỡ.
export const LOGO_TYPES: Record<string, "png" | "webp"> = { "image/png": "png", "image/webp": "webp" };

export function logoProblem(file: { type: string; size: number }, maxBytes: number): string | null {
  if (!LOGO_TYPES[file.type]) return "Logo phải là ảnh PNG hay WebP.";
  if (file.size > maxBytes) return `Logo lớn quá ${Math.floor(maxBytes / 1024)} KB; thu nhỏ ảnh rồi chọn lại.`;
  return null;
}

/** Đường của logo tải lên: route brand-logo của cổng chuyển tới files-api, vẫn đúng mẫu /brand/<tệp> của hợp đồng. */
export const uploadedLogoPath = (id: string, type: string) => `/brand/org-logo-${id}.${LOGO_TYPES[type]}`;

const WHITE = "#ffffff";
const BLACK = "#000000";
// Màu chọn làm sắc 6; sắc nhạt hơn pha với trắng, sắc đậm hơn pha với đen. Nút chính dùng sắc 8, nên màu tươi vẫn cho
// nút đủ đậm; màu quá nhạt thì kiểm tương phản bên dưới báo trước khi lưu.
const SHADE_MIX: readonly [string, number][] = [
  [WHITE, 0.08],
  [WHITE, 0.16],
  [WHITE, 0.32],
  [WHITE, 0.5],
  [WHITE, 0.7],
  [WHITE, 0.88],
  [WHITE, 1],
  [BLACK, 0.82],
  [BLACK, 0.66],
  [BLACK, 0.52],
];

/** Mười sắc độ (0 sáng nhất, 9 tối nhất) từ một màu #rrggbb. */
export const shadesFrom = (hex: string): string[] =>
  SHADE_MIX.map(([other, weight]) => mix(hex.toLowerCase(), other, weight));

export const isPalette = (value: unknown): value is BrandColor => BRAND_COLORS.includes(value as BrandColor);

/** Màu đại diện của một lựa chọn màu, để ô chọn màu hiện đúng màu đang dùng: sắc 6 của mười sắc tự khai. */
export const baseOf = (color: unknown): string | null =>
  Array.isArray(color) && typeof color[6] === "string" ? color[6] : null;

const welcomeOf = (draft: BrandingJson): Record<string, unknown> =>
  typeof draft.welcome === "object" && draft.welcome !== null ? (draft.welcome as Record<string, unknown>) : {};

export const taglineOf = (draft: BrandingJson): string => {
  const tagline = welcomeOf(draft).tagline;
  return typeof tagline === "string" ? tagline : "";
};

/** Đặt một khóa của bản nháp; giá trị undefined là bỏ khóa, vì hợp đồng không nhận null. */
export function withField(draft: BrandingJson, key: string, value: unknown): BrandingJson {
  const { [key]: _old, ...rest } = draft;
  return value === undefined ? rest : { ...rest, [key]: value };
}

/** Khẩu hiệu nằm trong mục welcome; bỏ trống thì bỏ khóa, và welcome rỗng thì bỏ cả mục. */
export function withTagline(draft: BrandingJson, tagline: string): BrandingJson {
  const welcome = withField(welcomeOf(draft), "tagline", tagline.trim() === "" ? undefined : tagline);
  return withField(draft, "welcome", Object.keys(welcome).length > 0 ? welcome : undefined);
}

const tooLong = (value: unknown, label: string, max: number, required: boolean): string | null => {
  if (value === undefined && !required) return null;
  if (typeof value !== "string" || value.trim() === "") return `${label}: không được để trống.`;
  return value.length > max ? `${label}: tối đa ${max} ký tự.` : null;
};

/**
 * Lý do bản nháp chưa lưu được, đọc theo đúng cách giao diện đọc thương hiệu: sai một chỗ là giao diện bỏ cả bản ghi và
 * dùng branding.json, nên trang không cho lưu. Rỗng là lưu được.
 */
export function draftProblems(draft: BrandingJson): string[] {
  const problems = [
    tooLong(draft.name, "Tên đầy đủ", 80, true),
    tooLong(draft.short_name, "Tên ngắn", 24, true),
    tooLong(welcomeOf(draft).tagline, "Khẩu hiệu", 80, false),
  ].filter((problem): problem is string => problem !== null);
  if (problems.length > 0) return problems;
  const tokens = parseTokens(draft);
  if (!tokens) return ["Màu, bo góc, phông hay nền trang không đúng hợp đồng."];
  const contrast = contrastProblems(tokens);
  if (contrast.length > 0) return contrast.map((problem) => `Độ tương phản chưa đạt: ${problem}.`);
  return parseBranding(draft) ? [] : ["Thương hiệu chưa đúng contracts/branding.schema.json."];
}

export type PreviewColors = {
  page: string;
  button: string;
  buttonHover: string;
  buttonText: string;
  link: string;
  cover: string;
  coverText: string;
};

/** Màu của bản xem trước, đọc bằng đúng cách đo tương phản (themeContrast.ts): xem gì thì đo đúng cái đó. */
export function previewColors(tokens: ThemeTokens): PreviewColors {
  const { theme, variables } = lightTheme(tokens);
  const at = (value: string) => resolveValue(theme, variables, value);
  const filled = theme.variantColorResolver({ color: theme.primaryColor, theme, variant: "filled" });
  return {
    page: at("var(--mortise-page-background)"),
    button: at(filled.background ?? ""),
    buttonHover: at(filled.hover ?? ""),
    buttonText: at(filled.color ?? ""),
    link: at("var(--mantine-color-anchor)"),
    cover: at("var(--mantine-primary-color-9)"),
    coverText: at("var(--mantine-primary-color-0)"),
  };
}
