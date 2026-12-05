// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Điều kiện có tên của danh mục (presets, ADR 0072): con số trên bảng điều hành mở danh sách ngoài cùng với
// ?preset=<tên>, và danh sách chỉ có các dòng tạo nên số đó. Ở đây chọn điều kiện đang áp từ trạng thái danh sách,
// kiểm cấu hình mà schema không bắt được lúc chạy, và dựng đường dẫn; nhãn trên danh sách ở CatalogPreset.tsx.
// Điều kiện là dữ liệu của gói đi qua biến của truy vấn (catalogQuery.ts), không ghép vào câu; vai trò đi vào header
// X-Hasura-Role nên được kiểm lại theo luật tên.

import type { CatalogConfig } from "./catalog";
import type { ListState } from "./catalogQuery";
import { heldRole, roleList } from "./menu";

export type Preset = { label: string; role?: string; where: Record<string, unknown> };

/** Điều kiện đang áp: tên, nhãn, vai trò đọc danh sách và bool_exp gửi cho Hasura. */
export type Drill = { id: string; label: string; role: string; where: Record<string, unknown> };

/** Vai trò mà Hasura dùng khi giao diện không gửi header (compose.yaml, x-hasura-default-role). */
export const DEFAULT_ROLE = "user";

const ROLE = /^[a-z][a-z0-9_]*$/;
const SLUG = /^[a-z0-9]+(-[a-z0-9]+)*$/;

const isObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

/**
 * Điều kiện mà đường dẫn chọn. Tên lạ thì không áp gì: đường dẫn cũ sau khi gói bỏ một điều kiện mở cả danh sách
 * thay vì trang lỗi. Object.hasOwn để tên như "constructor" không trỏ vào thuộc tính có sẵn của đối tượng.
 */
export function activePreset(config: CatalogConfig, state: ListState): Drill | undefined {
  const id = state.preset;
  const presets = config.presets;
  if (!id || !presets || !Object.hasOwn(presets, id)) return undefined;
  const preset = presets[id];
  if (!preset || !isObject(preset.where)) return undefined;
  return { id, label: preset.label, role: preset.role ?? DEFAULT_ROLE, where: preset.where };
}

/**
 * Vai trò đọc danh sách, màn hình chi tiết và bảng con: vai trò đầu tiên trong `role` của danh mục mà token có, như
 * khối của bảng điều hành. Gói khai [manager, tenant_admin, user] thì lãnh đạo và quản trị đơn vị thấy mọi dòng mà
 * quyền của vai trò đó cho, cán bộ chỉ thấy dòng của mình. Không có vai trò nào thì undefined và danh mục không đọc.
 * Danh mục không khai role đọc bằng vai trò mặc định như trước, không đòi token mang vai trò user.
 */
export const readRole = (config: CatalogConfig, roles: readonly string[]): string | undefined =>
  config.role === undefined ? DEFAULT_ROLE : heldRole(config.role, roles);

/**
 * Ngữ cảnh urql cho vai trò đọc: vai trò mặc định không gửi header, như danh mục không khai role; vai trò khác gửi
 * header, và bộ nhớ đệm của urql không phân biệt vai trò nên cùng câu đọc bằng hai vai trò không lẫn kết quả.
 */
export const readContext = (role: string | undefined) => (role && role !== DEFAULT_ROLE ? { role } : undefined);

/** Lỗi của presets mà giao diện phải biết trước khi gửi: tên, nhãn, vai trò, where là một bảng khóa. */
export function presetProblems(config: CatalogConfig): string[] {
  const problems: string[] = [];
  // Vai trò đọc đi vào header của yêu cầu; một giá trị lạ có thể là header khác.
  for (const role of config.role === undefined ? [] : roleList(config.role)) {
    if (!ROLE.test(role)) problems.push(`vai trò đọc "${role}" không hợp lệ`);
  }
  for (const [id, preset] of Object.entries(config.presets ?? {})) {
    if (!SLUG.test(id)) problems.push(`"${id}" không dùng làm tên của điều kiện được (chữ thường, số, gạch ngang)`);
    if (!isObject(preset) || typeof preset.label !== "string" || preset.label.trim() === "") {
      problems.push(`điều kiện "${id}" cần nhãn`);
      continue;
    }
    if (preset.role !== undefined && !ROLE.test(preset.role)) {
      problems.push(`điều kiện "${id}" khai vai trò "${preset.role}" không hợp lệ`);
    }
    if (!isObject(preset.where) || Object.keys(preset.where).length === 0) {
      problems.push(`điều kiện "${id}" cần where là một điều kiện của Hasura`);
    }
  }
  return problems;
}

/** Đường dẫn của danh sách với một điều kiện; bảng điều hành dựng liên kết của con số bằng hàm này. */
export const presetPath = (listPath: string, id: string) => `${listPath}?preset=${encodeURIComponent(id)}`;
