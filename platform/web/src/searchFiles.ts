// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Nhóm "Văn bản" của trang tìm chung (ADR 0093): tìm tên tệp và chữ nhận dạng (ADR 0092) qua hàm
// <bảng nối>_file_search của từng phần tài liệu đính kèm (detail.documents, ADR 0041) trong các danh mục người xem thấy
// trên menu. Hàm trả dòng nối nên Hasura áp quyền đọc của bảng nối: tệp trong thư mục riêng của người khác không ra,
// kể cả khi gọi thẳng API. Giao diện còn đọc dòng chứa tệp và mọi dòng cha của nó để có đường mở tệp; dòng nào Hasura
// không trả thì tệp không có chỗ đó. Phần không có React; SearchFiles.tsx vẽ.

import { type CatalogNode, type Child, keyOf } from "./catalog";
import type { DocumentsConfig } from "./documents";
import { itemPath, type MenuItem } from "./menu";

/** Một tệp tìm được, kèm đoạn trích quanh chỗ khớp (null khi chỉ khớp tên hay chưa có chữ). */
export type FileHit = { file_id: string; name: string; status: string; snippet?: string | null };

/**
 * Xin thừa so với số dòng hiện: tệp không gắn vào dòng nào người xem mở được bị bỏ sau khi tìm, nên lấy đúng 10 thì có
 * thể không còn dòng nào dù có tệp khớp mà người xem mở được.
 */
export const FILE_FETCH = 50;

/**
 * Câu tìm trên một bảng nối: cột tệp, khóa của dòng chứa tệp và tên, trạng thái qua quan hệ file_text. Không đọc
 * `pages`; đoạn trích hỏi riêng cho các tệp được hiện, vì mỗi đoạn tách mọi trang chữ của tệp.
 */
export const fileSearchQuery = (documents: DocumentsConfig) =>
  `query($q: String!, $limit: Int!) { rows: ${documents.source}_file_search(args: { q: $q }, limit: $limit) ` +
  `{ ${documents.file} ${documents.via} file_text { file_id name status } } }`;

/** Đoạn trích của các tệp được hiện, đọc qua cùng bảng nối nên cùng quyền. */
export const snippetQuery = (documents: DocumentsConfig) =>
  `query($where: ${documents.source}_bool_exp!, $q: String!) { rows: ${documents.source}(where: $where) ` +
  "{ file_text { file_id snippet(args: { q: $q }) } } }";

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

/**
 * Câu đọc các dòng của một loại đối tượng theo khóa, kèm khóa của dòng cha nếu là loại con. Điều kiện đi qua biến kiểu
 * bool_exp của bảng như phần tài liệu đính kèm, để khóa kiểu uuid hay số không phải khai kiểu trong câu.
 */
export function rowQuery(node: CatalogNode, via?: string): string {
  const columns = [keyOf(node), ...(via ? [via] : [])].join(" ");
  return `query($where: ${node.source}_bool_exp!) { rows: ${node.source}(where: $where) { ${columns} } }`;
}

export type Row = Record<string, unknown>;
/** Đọc một câu GraphQL bằng token người xem; trả dòng hay ném lỗi. */
export type Fetch = (query: string, variables: Record<string, unknown>) => Promise<Row[]>;

const text = (value: unknown) => String(value);
const last = <T>(values: T[]) => values[values.length - 1] as T;

/**
 * Mã tệp -> địa chỉ chi tiết của dòng gắn tệp ở chỗ `place`, từ các dòng nối hàm tìm đã trả. Mỗi chặng từ trong ra
 * ngoài là một truy vấn bằng quyền người xem; dòng nào không đọc được thì đường tới tệp đứt và tệp không có địa chỉ ở
 * chỗ này. Khóa giữ nguyên kiểu Hasura trả để gửi lại đúng kiểu.
 */
export async function placePaths(place: FilePlace, links: Row[], fetch: Fetch): Promise<Map<string, string>> {
  const { file, via } = place.documents;
  // Mã tệp -> khóa của các chặng, từ trong ra ngoài.
  const trails = new Map<string, unknown[]>();
  for (const row of links) {
    const id = text(row[file]);
    if (!trails.has(id) && row[via] != null) trails.set(id, [row[via]]);
  }
  // Đọc cả dòng ngoài cùng: quyền của bảng nối có thể rộng hơn quyền của dòng chứa tệp.
  for (let level = place.chain.length - 1; level >= 0 && trails.size > 0; level -= 1) {
    const node = place.chain[level] as CatalogNode;
    const via = level > 0 ? (node as Child).via : undefined;
    const keys = [...new Map([...trails.values()].map((trail) => [text(last(trail)), last(trail)])).values()];
    const rows = await fetch(rowQuery(node, via), { where: { [keyOf(node)]: { _in: keys } } });
    const found = new Map(rows.map((row) => [text(row[keyOf(node)]), row]));
    for (const [id, trail] of trails) {
      const row = found.get(text(last(trail)));
      if (!row || (via && row[via] == null)) trails.delete(id);
      else if (via) trail.push(row[via]);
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

export type FileResult = FileHit & { path: string; place: string; documents: DocumentsConfig };

/** Dòng nối khớp câu tìm của mỗi bảng nối; hai danh mục cùng một bảng nối (ổ đĩa, sổ đăng ký) chỉ tìm một lần. */
async function searchSources(places: FilePlace[], q: string, fetch: Fetch) {
  const sources = [...new Map(places.map((place) => [place.documents.source, place.documents])).values()];
  const results = await Promise.allSettled(
    sources.map((documents) => fetch(fileSearchQuery(documents), { q, limit: FILE_FETCH })),
  );
  const links = new Map<string, Row[]>();
  results.forEach((result, index) => {
    if (result.status === "fulfilled") links.set((sources[index] as DocumentsConfig).source, result.value);
  });
  return links;
}

/** Tệp tìm được theo thứ tự chỗ trên menu rồi thứ tự của hàm tìm, mỗi tệp một lần. */
function hitsOf(places: FilePlace[], links: Map<string, Row[]>): FileHit[] {
  const hits = new Map<string, FileHit>();
  for (const place of places) {
    for (const row of links.get(place.documents.source) ?? []) {
      const found = row.file_text as FileHit | null | undefined;
      if (found && !hits.has(found.file_id)) hits.set(found.file_id, found);
    }
  }
  return [...hits.values()];
}

/**
 * Tệp có chỗ người xem mở được, tối đa `limit`. Chỗ đọc lỗi (gói cài từ bản cũ chưa có hàm tìm chẳng hạn) được trả
 * riêng để giao diện báo, không làm mất các chỗ khác.
 */
export async function placedFiles(
  places: FilePlace[],
  q: string,
  fetch: Fetch,
  limit: number,
): Promise<{ files: FileResult[]; failed: string[] }> {
  const links = await searchSources(places, q, fetch);
  const failed = places.filter((place) => !links.has(place.documents.source)).map((place) => place.entry.label);
  const hits = hitsOf(places, links);
  const found = new Map<string, { path: string; place: string; documents: DocumentsConfig }>();
  if (hits.length === 0) return { files: [], failed: [...new Set(failed)] };
  const usable = places.filter((place) => links.has(place.documents.source));
  const results = await Promise.allSettled(
    usable.map((place) => placePaths(place, links.get(place.documents.source) ?? [], fetch)),
  );
  results.forEach((result, index) => {
    const place = usable[index] as FilePlace;
    if (result.status === "rejected") {
      failed.push(place.entry.label);
      return;
    }
    for (const [id, path] of result.value) {
      if (!found.has(id)) found.set(id, { path, place: place.entry.label, documents: place.documents });
    }
  });
  const files = hits.flatMap((hit) => {
    const at = found.get(hit.file_id);
    return at ? [{ ...hit, ...at }] : [];
  });
  return { files: files.slice(0, limit), failed: [...new Set(failed)] };
}

/** Thêm đoạn trích cho các tệp sẽ hiện; đọc lỗi thì tệp vẫn hiện, không có đoạn trích, và `failed` để giao diện báo. */
export async function withSnippets(
  files: FileResult[],
  q: string,
  fetch: Fetch,
): Promise<{ files: FileResult[]; failed: boolean }> {
  if (files.length === 0) return { files, failed: false };
  const groups = new Map<string, FileResult[]>();
  for (const file of files) groups.set(file.documents.source, [...(groups.get(file.documents.source) ?? []), file]);
  try {
    const snippets = new Map<string, unknown>();
    for (const group of groups.values()) {
      const documents = (group[0] as FileResult).documents;
      const where = { [documents.file]: { _in: group.map((file) => file.file_id) } };
      for (const row of await fetch(snippetQuery(documents), { where, q })) {
        const found = row.file_text as { file_id: string; snippet: unknown } | null;
        if (found) snippets.set(found.file_id, found.snippet);
      }
    }
    return {
      files: files.map((file) => {
        const snippet = snippets.get(file.file_id);
        return { ...file, snippet: typeof snippet === "string" ? snippet : null };
      }),
      failed: false,
    };
  } catch {
    return { files, failed: true };
  }
}
