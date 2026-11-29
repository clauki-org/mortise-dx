// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Nguồn dữ liệu của con số (ADR 0081): ghép các cạnh một bước mà view platform.relation_lineage đọc từ catalog của
// PostgreSQL thành cây từ view tính số xuống tới bảng gốc, và lấy nhãn tiếng Việt của bảng từ cấu hình danh mục của
// gói. Phần hiển thị ở LineageDetails.tsx. Không có React ở đây để kiểm thử được bằng hàm thuần, và không có tên bảng
// hay chữ của một lĩnh vực nào.

import type { CatalogConfig, CatalogNode, Child } from "./catalog";
import type { MenuItem } from "./menu";

/** Một quan hệ trong phạm vi của gói: tên GraphQL (<lược đồ>_<quan hệ>), loại, cột, và các quan hệ nó đọc trực tiếp. */
export type LineageRow = {
  source: string;
  schema_name: string;
  relation_name: string;
  kind: string;
  columns: string[];
  reads: string[];
};

export type LineageData = { rows: LineageRow[] };

// Đọc bằng vai trò user: quyền của view chỉ khai cho vai trò đó, khối của bảng điều hành có thể đọc bằng vai trò khác.
export const LINEAGE_QUERY = `query Lineage($app: String!) {
  rows: platform_relation_lineage(where: { app: { _eq: $app } }) { source schema_name relation_name kind columns reads }
}`;

export type LineageNode = {
  source: string;
  /** Nhãn của bảng trong danh mục của gói; không có thì là tên kỹ thuật */
  label: string;
  /** <lược đồ>.<quan hệ>, đúng tên trong migration */
  technical: string;
  kind: string;
  columns: string[];
  children: LineageNode[];
  /** Quan hệ đã có ở nhánh khác của cây (hai view cùng đọc một bảng): không lặp lại các nhánh con */
  repeated: boolean;
};

/**
 * Nhãn của từng bảng theo cấu hình danh mục của gói: tiêu đề của danh mục cho bảng ngoài cùng, nhãn của loại con cho
 * bảng con. Mục danh mục không trên menu của người xem thì không góp nhãn; bảng đó hiện bằng tên kỹ thuật.
 */
export function catalogLabels(items: MenuItem[], app: string): Map<string, string> {
  const labels = new Map<string, string>();
  const visit = (node: CatalogNode, label: string | undefined) => {
    if (label && !labels.has(node.source)) labels.set(node.source, label);
    for (const child of node.detail?.children ?? []) visit(child, (child as Child).label);
  };
  for (const item of items) {
    if (item.app !== app || item.component !== "catalog") continue;
    const config = item.config as Partial<CatalogConfig> | null;
    if (config && typeof config.source === "string") visit(config as CatalogConfig, config.title);
  }
  return labels;
}

/**
 * Cây từ quan hệ `root` xuống các quan hệ nó đọc, rồi tiếp xuống tới bảng gốc. Quan hệ gặp lại ở nhánh khác chỉ ghi
 * một lần, các lần sau đánh dấu repeated: không vậy thì một bảng mà nhiều view cùng đọc làm cây dài gấp nhiều lần.
 * Catalog không có vòng, nhưng vẫn chặn để dữ liệu lạ không làm trang treo. Không có `root` trong các dòng thì null.
 */
export function lineageTree(rows: LineageRow[], root: string, labels: Map<string, string>): LineageNode | null {
  const bySource = new Map(rows.map((row) => [row.source, row]));
  const seen = new Set<string>();
  const build = (source: string): LineageNode | null => {
    const row = bySource.get(source);
    if (!row) return null;
    const repeated = seen.has(source) && row.reads.length > 0;
    seen.add(source);
    const reads = repeated ? [] : [...row.reads].sort();
    return {
      source,
      label: labels.get(source) ?? `${row.schema_name}.${row.relation_name}`,
      technical: `${row.schema_name}.${row.relation_name}`,
      kind: row.kind,
      columns: row.columns,
      children: reads.map(build).filter((node): node is LineageNode => node !== null),
      repeated,
    };
  };
  return build(root);
}

const KIND_TEXT: Record<string, string> = {
  view: "view",
  materialized_view: "view lưu sẵn",
  table: "bảng gốc",
};

/** Loại của quan hệ bằng chữ; loại lạ ghi nguyên văn. */
export const kindText = (kind: string) => KIND_TEXT[kind] ?? kind;

/** Số bảng gốc khác nhau trong cây, để dòng tóm tắt nói được cây dẫn tới bao nhiêu bảng. */
export function baseTables(node: LineageNode): string[] {
  const found = new Set<string>();
  const walk = (current: LineageNode) => {
    if (current.kind === "table") found.add(current.source);
    current.children.forEach(walk);
  };
  walk(node);
  return [...found].sort();
}
