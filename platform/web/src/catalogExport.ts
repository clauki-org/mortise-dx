// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Xuất danh sách của thành phần danh mục (ADR 0052): đọc mọi dòng khớp tìm, lọc và thứ tự đang xem bằng chính câu
// truy vấn của bảng (catalogQuery.ts), dựng một bảng chung (phần đầu, cột, ô đã phân kiểu) rồi ghi ra CSV ở đây; Excel
// và PDF ở catalogExportOffice.ts. Không có React ở đây để kiểm thử được bằng hàm thuần; nút ở CatalogExport.tsx.

import { type CatalogNode, display, type Field, fieldOf, fieldValue, type Row } from "./catalog";
import { type ListState, listVariables, sortOf } from "./catalogQuery";
import { type CustomField, customValue, displayField } from "./customFields";

/** Số dòng tối đa một tệp. Vượt thì không xuất, để không ai nhận một tệp thiếu dòng mà tưởng là đủ. */
export const LIMIT = 5000;

/** Danh sách có nhiều dòng hơn LIMIT khớp điều kiện đang xem. */
export class TooManyRows extends Error {}

/**
 * Đọc mọi dòng khớp điều kiện trong một lần, xin LIMIT + 1 dòng để biết danh sách có vượt giới hạn hay không. Một lần
 * đọc là một câu SQL, tức một ảnh chụp nhất quán: đọc theo lô thì dòng được thêm hay xóa giữa hai lô làm tệp lặp
 * hay sót dòng mà không ai biết.
 */
export async function readAll(fetch: (limit: number) => Promise<Row[]>): Promise<Row[]> {
  const rows = await fetch(LIMIT + 1);
  if (rows.length > LIMIT) {
    throw new TooManyRows(`Danh sách có hơn ${LIMIT} dòng; thu hẹp bằng tìm hay lọc rồi xuất lại.`);
  }
  return rows;
}

/**
 * Biến của lần đọc: cùng điều kiện và thứ tự với bảng đang xem, từ dòng đầu, tối đa `limit` dòng. `fixed` là điều
 * kiện có tên đang áp (ADR 0072): bỏ nó thì tệp có mọi dòng trong khi đầu tệp ghi điều kiện.
 */
export function exportVariables(config: CatalogNode, state: ListState, limit: number, fixed?: Record<string, unknown>) {
  return { ...listVariables(config, state, fixed), offset: 0, limit };
}

// Ô bắt đầu bằng các ký tự này được Excel và LibreOffice hiểu là công thức (CSV injection): tên cơ sở do người dùng
// gõ như "=HYPERLINK(...)" sẽ chạy khi người nhận mở tệp. Thêm dấu ' phía trước để chúng chỉ là chữ.
const FORMULA = /^[=+\-@\t\r]/;
// Số Hasura trả dạng chuỗi cho kiểu numeric của PostgreSQL (để không mất độ chính xác), và cột chữ cũng có thể chứa
// một số như vĩ độ "-21.03". Chuỗi chỉ gồm một số thì không phải công thức, nên không thêm dấu '.
const PLAIN_NUMBER = /^[+-]?\d+(\.\d+)?$/;

/** Một ô CSV theo RFC 4180, đã chặn công thức: chữ có dấu phẩy, nháy kép hay xuống dòng thì bọc trong nháy kép. */
export function csvCell(text: string): string {
  const safe = FORMULA.test(text) && !PLAIN_NUMBER.test(text) ? `'${text}` : text;
  return /[",\r\n]/.test(safe) ? `"${safe.replaceAll('"', '""')}"` : safe;
}

const isNumber = (value: unknown) =>
  (typeof value === "number" && Number.isFinite(value)) || (typeof value === "string" && PLAIN_NUMBER.test(value));

/** Một ô đã phân kiểu: số giữ nguyên dạng máy đọc được, mọi thứ khác là chữ như trên màn hình. */
export type Cell = { kind: "number"; value: string } | { kind: "text"; value: string };

/**
 * Giá trị của một trường trong tệp: chữ của choices và ngày giờ như trên màn hình (giờ của máy người xuất, múi giờ
 * ghi ở đầu tệp); số không có dấu ngăn hàng nghìn, để bảng tính cộng trừ được.
 */
export function cellOf(field: Field, value: unknown): Cell {
  if (field.type === "number" && !field.choices && isNumber(value)) return { kind: "number", value: String(value) };
  return { kind: "text", value: display(field, value) };
}

/**
 * Điều kiện đang áp, viết thành chữ cho phần đầu tệp: người nhận biết tệp là một phần hay toàn bộ danh sách. Chỉ ghi
 * điều kiện mà listVariables thật sự áp: tham số lọc lạ trên đường dẫn không lọc gì thì không được ghi như đã lọc.
 */
export function describeConditions(config: CatalogNode, state: ListState, preset?: string): string {
  const parts: string[] = preset ? [`Điều kiện: ${preset}`] : [];
  if (state.search.trim() !== "" && (config.list.search?.length ?? 0) > 0) parts.push(`Tìm "${state.search.trim()}"`);
  for (const name of config.list.filters ?? []) {
    const field = fieldOf(config, name);
    const value = state.filters[name];
    if (field && value) parts.push(`${field.label}: ${display(field, value)}`);
  }
  const sort = sortOf(config, state);
  const sortField = fieldOf(config, sort.field);
  parts.push(`Sắp xếp theo ${sortField?.label ?? sort.field} ${sort.direction === "asc" ? "tăng dần" : "giảm dần"}`);
  return parts.join("; ");
}

export type ExportInfo = {
  title: string;
  source: string;
  tenant: string;
  user: string;
  exportedAt: Date;
  timeZone: string;
  conditions: string;
};

const pad = (value: number) => String(value).padStart(2, "0");

/** Ngày theo giờ của máy người xuất, YYYY-MM-DD: xuất lúc sáng sớm ở Việt Nam không mang ngày hôm trước như UTC. */
export function localDate(time: Date): string {
  return `${time.getFullYear()}-${pad(time.getMonth() + 1)}-${pad(time.getDate())}`;
}

/** Thời điểm theo giờ của máy người xuất, ISO 8601 kèm độ lệch múi giờ, ví dụ 2026-11-24T21:40:05+07:00. */
export function localTimestamp(time: Date): string {
  const offset = -time.getTimezoneOffset();
  const sign = offset >= 0 ? "+" : "-";
  const zone = `${sign}${pad(Math.floor(Math.abs(offset) / 60))}:${pad(Math.abs(offset) % 60)}`;
  return `${localDate(time)}T${pad(time.getHours())}:${pad(time.getMinutes())}:${pad(time.getSeconds())}${zone}`;
}

/** Bảng chung cho mọi định dạng: các cặp nhãn–giá trị của phần đầu, tiêu đề cột, rồi các dòng ô. */
export type ExportTable = { meta: [string, string][]; columns: string[]; rows: Cell[][] };

/**
 * Phần đầu ghi tên danh sách, nguồn, đơn vị, thời điểm, múi giờ, người xuất, điều kiện và số dòng; cột là các trường
 * trong list.columns theo nhãn, rồi các trường tùy chỉnh (ADR 0059), đúng thứ tự trên màn hình.
 */
export function exportTable(
  config: CatalogNode,
  info: ExportInfo,
  rows: Row[],
  custom: CustomField[] = [],
): ExportTable {
  const fields = config.list.columns.map((name) => fieldOf(config, name)).filter((field) => field !== undefined);
  const extra = custom.map((field) => ({ field: displayField(field), code: field.code }));
  return {
    meta: [
      ["Danh sách", info.title],
      ["Nguồn", info.source],
      ["Đơn vị", info.tenant],
      ["Thời điểm xuất", localTimestamp(info.exportedAt)],
      ["Múi giờ", info.timeZone],
      ["Người xuất", info.user],
      ["Điều kiện", info.conditions],
      ["Số dòng", String(rows.length)],
    ],
    columns: [...fields.map((field) => field.label), ...extra.map(({ field }) => field.label)],
    rows: rows.map((row) => [
      ...fields.map((field) => cellOf(field, fieldValue(row, field.name))),
      ...extra.map(({ field, code }) => cellOf(field, customValue(row, code))),
    ]),
  };
}

const BOM = "\uFEFF";

/**
 * CSV: BOM UTF-8 để bảng tính nhận đúng chữ có dấu; phần đầu, một dòng trống, rồi bảng. Xuống dòng CRLF theo RFC
 * 4180. Ô chữ đi qua csvCell để chặn công thức; ô số ghi nguyên.
 */
export function buildCsv(table: ExportTable): string {
  const header = table.meta.map((pair) => pair.map((text) => csvCell(text)).join(","));
  const lines = [
    table.columns.map((text) => csvCell(text)).join(","),
    ...table.rows.map((row) =>
      row.map((cell) => (cell.kind === "number" ? cell.value : csvCell(cell.value))).join(","),
    ),
  ];
  return `${BOM}${[...header, "", ...lines].join("\r\n")}\r\n`;
}

/** Tên tệp: tiêu đề bỏ dấu, chỉ còn chữ, số và gạch nối, kèm ngày xuất theo giờ địa phương và phần mở rộng. */
export function fileName(title: string, exportedAt: Date, extension: string): string {
  const slug = title
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .replaceAll("đ", "d")
    .replaceAll("Đ", "D")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
  return `${slug || "danh-sach"}-${localDate(exportedAt)}.${extension}`;
}
