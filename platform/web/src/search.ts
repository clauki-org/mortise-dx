// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Tìm toàn văn chung (ADR 0093): nguồn tìm lấy từ mục danh mục đang thấy trên menu có `global_search` trong cấu hình,
// câu GraphQL gọi hàm <bảng>_search mà gói đăng ký trong Hasura, và địa chỉ trang kết quả. Hàm tìm chạy bằng token
// và vai trò user của người hỏi, như danh mục, nên kết quả chỉ gồm dòng người đó được xem và luôn mở được chi tiết.
// Phần hiển thị ở SearchBox.tsx và SearchPage.tsx.

import { type CatalogConfig, keyOf, titleField } from "./catalog";
import type { MenuItem } from "./menu";

/** Cấu hình tìm chung của một danh mục, theo contracts/catalog.schema.json. */
export type GlobalSearch = { columns: string[]; subtitle?: string };

/** Một nhóm trên trang kết quả: một mục danh mục của một gói. */
export type SearchSource = {
  app: string;
  appName: string;
  item: string;
  label: string;
  source: string;
  key: string;
  title: string;
  subtitle?: string;
};

/** Số dòng tối đa của mỗi nhóm; đủ để nhận ra dòng cần mở, muốn xem thêm thì gõ thêm chữ. */
export const SEARCH_LIMIT = 10;

/** Câu ngắn hơn chừng này không gửi: một chữ cái khớp tiền tố của gần như mọi dòng. */
export const MIN_QUERY_LENGTH = 2;

/** Địa chỉ trang kết quả; câu tìm đi trên đường dẫn để mở lại, gửi cho người khác được. */
export const searchPath = (query: string) => `/search?q=${encodeURIComponent(query.trim())}`;

export const searchable = (query: string) => query.trim().length >= MIN_QUERY_LENGTH;

/**
 * Nguồn tìm từ mục menu đã lọc theo vai trò. Một bảng chỉ thành một nhóm dù nhiều mục cùng đọc nó: mục trên menu
 * được ưu tiên hơn khối chỉ đặt trên trang, để liên kết mở đúng màn hình người dùng quen.
 */
export function searchSources(items: MenuItem[]): SearchSource[] {
  const candidates = items
    .filter((entry) => entry.component === "catalog" && !entry.hidden)
    .sort((a, b) => Number(b.on_menu !== false) - Number(a.on_menu !== false));
  const sources = new Map<string, SearchSource>();
  for (const entry of candidates) {
    const config = entry.config as (CatalogConfig & { global_search?: GlobalSearch }) | null;
    if (!config?.global_search || sources.has(config.source)) continue;
    sources.set(config.source, {
      app: entry.app,
      appName: entry.app_name ?? entry.app,
      item: entry.item,
      label: entry.label,
      source: config.source,
      key: keyOf(config),
      title: titleField(config),
      subtitle: config.global_search.subtitle,
    });
  }
  // Thứ tự của menu (gói rồi vị trí), không theo thứ tự ưu tiên ở trên.
  return items.flatMap((entry) => {
    const found = [...sources.values()].find((source) => source.app === entry.app && source.item === entry.item);
    return found ? [found] : [];
  });
}

/** Câu truy vấn của một nhóm. Tên lấy từ cấu hình đã kiểm; chữ người dùng gõ đi qua biến $q. */
export function searchQuery(source: SearchSource): string {
  const columns = [...new Set([source.key, source.title, ...(source.subtitle ? [source.subtitle] : [])])];
  return (
    `query($q: String!, $limit: Int!) { rows: ${source.source}_search(args: { q: $q }, limit: $limit) ` +
    `{ ${columns.join(" ")} } }`
  );
}
