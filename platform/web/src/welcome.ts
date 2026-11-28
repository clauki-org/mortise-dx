// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Dữ liệu của trang chào cho khách chưa đăng nhập (ADR 0077): mục `welcome` của /branding.json
// (contracts/branding.schema.json) và danh sách gói công khai /welcome/apps.json
// (contracts/welcome-apps.schema.json) do scripts/welcome-apps.sh sinh khi seed, cài hay gỡ gói. Cả hai là tệp tĩnh:
// khách không có token, và mọi API dưới /v1 vẫn đòi token.

export type WelcomeContact = { label: string; value: string };
export type WelcomeLink = { label: string; url: string };
export type Welcome = {
  intro?: string;
  note?: string;
  contacts: WelcomeContact[];
  hours: string[];
  links: WelcomeLink[];
};
// Cùng danh mục với `icon` trong contracts/app.schema.json và welcome-apps.schema.json; welcome.test kiểm không lệch.
export const APP_ICONS = ["building", "box", "checklist", "news", "folder", "tool", "document", "chart"] as const;
export type AppIcon = (typeof APP_ICONS)[number];
export type PublicApp = { name: string; description?: string; icon?: AppIcon };

// Cùng luật với schema: chỉ https, để trang công khai không có liên kết javascript: hay http:.
const HTTPS = /^https:\/\/\S+$/;

const text = (value: unknown, max: number): string | null =>
  typeof value === "string" && value.trim() !== "" && value.length <= max ? value : null;

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const onlyKeys = (value: Record<string, unknown>, keys: string[]) => Object.keys(value).every((k) => keys.includes(k));

// Danh sách không ghi là rỗng; ghi mà sai một phần tử thì cả danh sách sai (null).
function list<T>(value: unknown, max: number, item: (entry: unknown) => T | null): T[] | null {
  if (value === undefined) return [];
  if (!Array.isArray(value) || value.length > max) return null;
  const items = value.map(item);
  return items.every((entry) => entry !== null) ? (items as T[]) : null;
}

// Phần tử có đúng hai khóa label và một khóa giá trị; null khi sai để list() bỏ cả danh sách.
function labelled(entry: unknown, key: string, labelMax: number, valueMax: number): [string, string] | null {
  if (!isRecord(entry) || !onlyKeys(entry, ["label", key])) return null;
  const label = text(entry.label, labelMax);
  const value = text(entry[key], valueMax);
  return label && value ? [label, value] : null;
}

function contact(entry: unknown): WelcomeContact | null {
  const found = labelled(entry, "value", 40, 120);
  return found ? { label: found[0], value: found[1] } : null;
}

function link(entry: unknown): WelcomeLink | null {
  const found = labelled(entry, "url", 60, 300);
  return found && HTTPS.test(found[1]) ? { label: found[0], url: found[1] } : null;
}

// undefined: tệp không có mục welcome; null: mục sai, branding.ts bỏ cả tệp như với trường sai khác.
export function parseWelcome(value: unknown): Welcome | null | undefined {
  if (value === undefined) return undefined;
  if (!isRecord(value) || !onlyKeys(value, ["intro", "note", "contacts", "hours", "links"])) return null;
  const intro = value.intro === undefined ? undefined : text(value.intro, 600);
  const note = value.note === undefined ? undefined : text(value.note, 120);
  const contacts = list(value.contacts, 6, contact);
  const hours = list(value.hours, 4, (line) => text(line, 120));
  const links = list(value.links, 6, link);
  if (intro === null || note === null || !contacts || !hours || !links) return null;
  return { contacts, hours, links, ...(intro === undefined ? {} : { intro }), ...(note === undefined ? {} : { note }) };
}

// Phần tử sai thì bỏ riêng phần tử đó: danh sách do máy sinh từ app.yaml, một gói thiếu mô tả không nên làm mất cả
// danh sách trên trang chào. Biểu tượng lạ (giao diện cũ hơn danh mục) chỉ mất biểu tượng, thẻ dùng hình chung.
export function parsePublicApps(value: unknown): PublicApp[] {
  if (!isRecord(value) || !Array.isArray(value.apps)) return [];
  return value.apps.flatMap((entry: unknown) => {
    if (!isRecord(entry)) return [];
    const name = text(entry.name, 200);
    if (!name) return [];
    const description = text(entry.description, 1000);
    const icon = APP_ICONS.find((known) => known === entry.icon);
    return [{ name, ...(description ? { description } : {}), ...(icon ? { icon } : {}) }];
  });
}

// Không bao giờ ném lỗi: thiếu tệp (máy chủ phát triển của Vite trả index.html với mã 200, nên kiểm loại nội dung),
// hỏng hay chậm thì trang chào chỉ không có phần ứng dụng.
export async function loadPublicApps(fetcher: typeof fetch = fetch): Promise<PublicApp[]> {
  try {
    const response = await fetcher("/welcome/apps.json", { signal: AbortSignal.timeout(5000) });
    if (!response.ok || !response.headers.get("content-type")?.includes("application/json")) return [];
    return parsePublicApps(await response.json());
  } catch {
    return [];
  }
}
