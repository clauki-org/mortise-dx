// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Nhóm "Văn bản" của trang tìm chung (ADR 0093): tìm tên tệp và chữ nhận dạng (platform.file_texts, ADR 0092) bằng hàm
// platform_file_texts_search, rồi tìm chỗ của từng tệp trong các danh mục người xem thấy trên menu có phần tài liệu
// đính kèm (detail.documents, ADR 0041). Tệp chỉ hiện khi Hasura cho người xem đọc dòng gắn tệp đó và mọi dòng cha của
// nó: quyền của gói (thư mục riêng chẳng hạn) quyết định, không phải chỉ tenant. Phần không có React; SearchFiles.tsx vẽ.

import { type CatalogNode, type Child, keyOf } from "./catalog";
import type { DocumentsConfig } from "./documents";
import { itemPath, type MenuItem } from "./menu";

/** Một dòng kết quả của hàm tìm, kèm đoạn trích quanh chỗ khớp (null khi chỉ khớp tên hay chưa có chữ). */
export type FileHit = { file_id: string; name: string; status: string; snippet: string | null };

/**
 * Xin thừa so với số dòng hiện: tệp không gắn vào dòng nào người xem thấy bị bỏ sau khi tìm, nên lấy đúng 10 thì có
 * thể không còn dòng nào dù có tệp khớp mà người xem mở được.
 */
export const FILE_FETCH = 50;

export const FILE_SEARCH_QUERY =
  "query($q: String!, $limit: Int!) { rows: platform_file_texts_search(args: { q: $q }, limit: $limit) " +
  "{ file_id name status snippet(args: { q: $q }) } }";

/** Chỗ có phần tài liệu đính kèm: một mục danh mục và các loại đối tượng từ ngoài cùng vào tới loại có `documents`. */
export type FilePlace = { entry: MenuItem; chain: CatalogNode[]; documents: DocumentsConfig };

/** Mọi chỗ có tài liệu đính kèm trong các mục danh mục người xem thấy (mục bị quản trị org ẩn thì không tìm). */
export function filePlaces(items: MenuItem[]): FilePlace[] {
  const walk = (entry: MenuItem, chain: CatalogNode[]): FilePlace[] => {
    const node = chain[chain.length - 1] as CatalogNode;
    const own = node.detail?.documents ? [{ entry, chain, documents: node.detail.documents }] : [];
    return [...own, ...(node.detail?.children ?? []).flatMap((child) => walk(entry, [...chain, child]))];
  };
  return items
    .filter((entry) => entry.component === "catalog" && !entry.hidden && entry.config)
    .flatMap((entry) => walk(entry, [entry.config as CatalogNode]));
}

/** Câu đọc dòng nối có các tệp trong danh sách: chỉ hai cột, tệp và khóa của dòng chứa nó. */
export function linkQuery(documents: DocumentsConfig): string {
  return (
    `query($where: ${documents.source}_bool_exp!) { rows: ${documents.source}(where: $where) ` +
    `{ ${documents.file} ${documents.via} } }`
  );
}

/**
 * Câu đọc khóa của dòng cha của các dòng thuộc loại con `child`. Điều kiện đi qua biến kiểu bool_exp của bảng như
 * phần tài liệu đính kèm, để khóa kiểu uuid hay số không phải khai kiểu trong câu.
 */
export function parentQuery(child: Child): string {
  return `query($where: ${child.source}_bool_exp!) { rows: ${child.source}(where: $where) { ${keyOf(child)} ${child.via} } }`;
}

export type Row = Record<string, unknown>;
/** Đọc một câu GraphQL bằng token người xem; trả dòng hay ném lỗi. */
export type Fetch = (query: string, variables: Record<string, unknown>) => Promise<Row[]>;

const text = (value: unknown) => String(value);
const last = <T>(values: T[]) => values[values.length - 1] as T;

/**
 * Mã tệp -> địa chỉ chi tiết của dòng gắn tệp ở chỗ `place`. Mỗi chặng từ trong ra ngoài là một truy vấn bằng quyền
 * người xem; dòng nào không đọc được thì đường tới tệp đứt và tệp không có địa chỉ ở chỗ này. Khóa giữ nguyên kiểu
 * Hasura trả để gửi lại đúng kiểu.
 */
export async function placePaths(place: FilePlace, ids: string[], fetch: Fetch): Promise<Map<string, string>> {
  const { file, via } = place.documents;
  const links = await fetch(linkQuery(place.documents), { where: { [file]: { _in: ids } } });
  // Mã tệp -> khóa của các chặng, từ trong ra ngoài.
  const trails = new Map<string, unknown[]>();
  for (const row of links) {
    const id = text(row[file]);
    if (!trails.has(id) && row[via] != null) trails.set(id, [row[via]]);
  }
  for (let level = place.chain.length - 1; level > 0 && trails.size > 0; level -= 1) {
    const child = place.chain[level] as Child;
    const keys = [...new Map([...trails.values()].map((trail) => [text(last(trail)), last(trail)])).values()];
    const rows = await fetch(parentQuery(child), { where: { [keyOf(child)]: { _in: keys } } });
    const parents = new Map(rows.map((row) => [text(row[keyOf(child)]), row[child.via]]));
    for (const [id, trail] of trails) {
      const parent = parents.get(text(last(trail)));
      if (parent == null) trails.delete(id);
      else trail.push(parent);
    }
  }
  const paths = new Map<string, string>();
  for (const [id, trail] of trails) {
    const segments = [...trail].reverse().flatMap((key, level) => {
      const child = level === 0 ? [] : [(place.chain[level] as Child).id];
      return [...child, encodeURIComponent(text(key))];
    });
    paths.set(id, `${itemPath(place.entry)}/${segments.join("/")}`);
  }
  return paths;
}

export type FileResult = FileHit & { path: string; place: string };

/**
 * Tệp có chỗ người xem mở được, giữ thứ tự của hàm tìm, tối đa `limit`. Chỗ đọc lỗi được trả riêng để giao diện báo,
 * không làm mất các chỗ khác.
 */
export async function placedFiles(
  hits: FileHit[],
  places: FilePlace[],
  fetch: Fetch,
  limit: number,
): Promise<{ files: FileResult[]; failed: string[] }> {
  const ids = hits.map((hit) => hit.file_id);
  const failed: string[] = [];
  const found = new Map<string, { path: string; place: string }>();
  if (ids.length === 0) return { files: [], failed };
  const results = await Promise.allSettled(places.map((place) => placePaths(place, ids, fetch)));
  results.forEach((result, index) => {
    const place = places[index] as FilePlace;
    if (result.status === "rejected") {
      failed.push(place.entry.label);
      return;
    }
    for (const [id, path] of result.value) {
      if (!found.has(id)) found.set(id, { path, place: place.entry.label });
    }
  });
  const files = hits.flatMap((hit) => {
    const at = found.get(hit.file_id);
    return at ? [{ ...hit, ...at }] : [];
  });
  return { files: files.slice(0, limit), failed: [...new Set(failed)] };
}
