// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Thành phần báo cáo (ADR 0103), phần không có React: kiểu của mẫu (contracts/report.schema.json), câu GraphQL của
// từng nguồn, cách viết số và ngày, và hàm điền mẫu thành một văn bản đã điền. Bản xem trước (ReportPanel.tsx) và tệp
// PDF (reportPdf.ts) cùng vẽ từ văn bản đã điền đó, nên số trên PDF luôn bằng số trên màn hình. Thiếu số nào thì hàm
// điền trả lỗi thay vì văn bản: báo cáo trình ký với ô trống là báo cáo sai.

export type ReportSource = {
  id: string;
  field: string;
  rows: "one" | "many";
  role?: string;
  fields: string[];
  where?: { field: string; equals: string };
  order_by?: { column: string; direction?: "asc" | "desc" }[];
  limit?: number;
};

export type ReportColumn = { field: string; label: string };
export type ReportTable = {
  source: string;
  caption?: string;
  numbered?: boolean;
  columns: ReportColumn[];
  empty: string;
};
export type ReportPart = { paragraph: string } | { table: ReportTable };

export type ReportConfig = {
  title: string;
  description?: string;
  file_name: string;
  issuer_above?: string;
  number_suffix?: string;
  place?: string;
  kind: string;
  subject: string;
  recipients: string[];
  sources: ReportSource[];
  body: ReportPart[];
  signature: { lines: string[] };
  copies: string[];
};

export type Row = Record<string, unknown>;
/** Kết quả đọc một nguồn: các dòng, hoặc lời báo lỗi đã viết cho người xuất. */
export type SourceResult = { rows: Row[] } | { error: string };

/** Ô người xuất điền trên trang: tên đơn vị đọc từ máy chủ, còn lại người xuất gõ. */
export type ReportInputs = { issuer: string; number: string; place: string; date: string };

export type Cell = { text: string; number: boolean };
export type FilledPart =
  | { kind: "paragraph"; text: string }
  | { kind: "table"; caption?: string; header: string[]; rows: Cell[][]; empty?: string };

/** Văn bản đã điền đủ số: bản xem trước và PDF chỉ đọc kiểu này. */
export type FilledReport = {
  title: string;
  issuerAbove?: string;
  issuer: string;
  number: string;
  placeDate: string;
  kind: string;
  subject: string;
  recipients: string[];
  body: FilledPart[];
  signature: string[];
  copies: string[];
};

export const DEFAULT_LIMIT = 200;
export const roleOf = (source: ReportSource) => source.role ?? "user";

/**
 * Câu truy vấn của một nguồn. Nguồn một dòng xin hai dòng để biết nguồn trả thừa; nguồn nhiều dòng xin thừa một dòng
 * để biết bảng bị cắt. Điều kiện nằm trong biến, không ghép vào câu.
 */
export function sourceQuery(source: ReportSource) {
  const { field, where, order_by } = source;
  const limit = source.rows === "one" ? 2 : (source.limit ?? DEFAULT_LIMIT) + 1;
  return {
    query:
      `query($where: ${field}_bool_exp!, $order_by: [${field}_order_by!], $limit: Int!) ` +
      `{ rows: ${field}(where: $where, order_by: $order_by, limit: $limit) { ${source.fields.join(" ")} } }`,
    variables: {
      where: where ? { [where.field]: { _eq: where.equals } } : {},
      order_by: (order_by ?? []).map((order) => ({ [order.column]: order.direction ?? "asc" })),
      limit,
    },
  };
}

const vietnamese = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 3 });

/**
 * Chữ của một ô: số theo kiểu Việt Nam (1.000; 12,5), chữ giữ nguyên. Chỉ đổi giá trị có kiểu số: một mã toàn chữ số
 * như "001" là chữ, đổi sang số sẽ in sai thành "1".
 */
export function formatValue(value: unknown): string {
  if (typeof value === "number" && Number.isFinite(value)) return vietnamese.format(value);
  if (value === null || value === undefined) return "";
  return String(value);
}

const PLACE_BLANK = ".".repeat(12);
const pad = (value: number) => String(value).padStart(2, "0");

/**
 * Nơi và ngày ban hành, ví dụ "Thanh Đông, ngày 02 tháng 12 năm 2026": ngày nhỏ hơn 10 và tháng 1, 2 viết thêm số 0
 * ở trước, theo cách ghi ngày của văn bản hành chính. Mẫu dùng chung cho mọi đơn vị nên không biết địa danh; nơi chưa gõ
 * thì in hàng chấm để điền tay. Ngày không đọc được thì trả rỗng để nơi gọi báo thiếu ngày.
 */
export function placeDateText(place: string, date: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date);
  if (!match) return "";
  const [year, month, day] = match.slice(1).map(Number) as [number, number, number];
  const monthText = month < 3 ? pad(month) : String(month);
  return `${place.trim() || PLACE_BLANK}, ngày ${pad(day)} tháng ${monthText} năm ${year}`;
}

/** "Số: 12/BC-UBND"; số chưa gõ thì để chỗ trống cho văn thư điền tay khi vào sổ. */
export function numberText(number: string, suffix = ""): string {
  const typed = number.trim();
  return `Số: ${typed || " ".repeat(8)}${suffix}`;
}

const PLACEHOLDER = /\{([a-z_][a-z0-9_]*)\.([a-z_][a-z0-9_]*)\}/g;

/**
 * Điền chỗ {nguồn.cột} của một đoạn văn; trả cả lỗi của từng chỗ điền thiếu số. `failed` là nguồn đã báo lỗi riêng,
 * để một nguồn hỏng không thành thêm một lời báo cho mỗi chỗ điền của nó.
 */
export function fillText(
  text: string,
  values: Record<string, Row | undefined>,
  failed: ReadonlySet<string> = new Set(),
): { text: string; problems: string[] } {
  const problems: string[] = [];
  const filled = text.replace(PLACEHOLDER, (whole, source: string, column: string) => {
    const row = values[source];
    if (!row) {
      if (!failed.has(source)) problems.push(`Chỗ điền ${whole} nhắc nguồn "${source}" mà mẫu không khai một dòng.`);
      return whole;
    }
    const value = row[column];
    if (value === null || value === undefined || value === "") {
      problems.push(`Nguồn "${source}" không có giá trị ở cột ${column} cho chỗ điền ${whole}.`);
      return whole;
    }
    return formatValue(value);
  });
  return { text: filled, problems };
}

/** Dòng của một nguồn, hoặc lời báo vì sao nguồn không dùng được cho mẫu. */
function sourceRows(source: ReportSource, result: SourceResult | undefined): Row[] | string {
  if (!result) return `Chưa đọc được số liệu của báo cáo. Tải lại trang rồi thử lại. Chi tiết: nguồn "${source.id}".`;
  if ("error" in result) return result.error;
  if (source.rows === "one" && result.rows.length !== 1) {
    return result.rows.length === 0
      ? `Chưa có số liệu của đơn vị bạn để điền vào báo cáo. Nhập số liệu trước; đã nhập mà vẫn báo thì báo bộ phận kỹ thuật. Chi tiết: nguồn "${source.id}" không có dòng nào.`
      : `Mẫu báo cáo cần đúng một dòng số liệu mà nhận được nhiều dòng. Báo bộ phận kỹ thuật sửa mẫu báo cáo. Chi tiết: nguồn "${source.id}".`;
  }
  const limit = source.limit ?? DEFAULT_LIMIT;
  if (source.rows === "many" && result.rows.length > limit) {
    return `Số liệu có hơn ${limit} dòng nên chưa lập được báo cáo đủ dòng. Báo bộ phận kỹ thuật tăng số dòng của mẫu báo cáo. Chi tiết: nguồn "${source.id}", limit ${limit}.`;
  }
  return result.rows;
}

function fillTable(table: ReportTable, rows: Row[]): FilledPart {
  const header = [...(table.numbered ? ["STT"] : []), ...table.columns.map((column) => column.label)];
  const cells = rows.map((row, index) => [
    ...(table.numbered ? [{ text: String(index + 1), number: false }] : []),
    ...table.columns.map((column) => ({
      text: formatValue(row[column.field]),
      number: typeof row[column.field] === "number",
    })),
  ]);
  return {
    kind: "table",
    ...(table.caption ? { caption: table.caption } : {}),
    header,
    rows: cells,
    ...(rows.length === 0 ? { empty: table.empty } : {}),
  };
}

/** Lỗi của ô người xuất phải điền; số văn bản và nơi ban hành được để trống cho văn thư điền tay. */
function inputProblems(inputs: ReportInputs): string[] {
  const problems: string[] = [];
  if (!inputs.issuer.trim()) problems.push("Chưa đọc được tên đơn vị của bạn.");
  if (!placeDateText("x", inputs.date)) problems.push("Chưa chọn ngày ban hành.");
  return problems;
}

/**
 * Điền mẫu bằng dòng đã đọc của từng nguồn và ô người xuất gõ. Một nguồn lỗi, nguồn một dòng không đúng một dòng, ô
 * của chỗ điền trống hay ô bắt buộc chưa điền đều làm hàm trả problems, không trả văn bản: không có đường nào ra PDF
 * với số trống.
 */
export function fillReport(
  config: ReportConfig,
  results: Record<string, SourceResult | undefined>,
  inputs: ReportInputs,
): { report: FilledReport; problems: [] } | { report?: undefined; problems: string[] } {
  const problems = inputProblems(inputs);
  const rows: Record<string, Row[]> = {};
  for (const source of config.sources) {
    const found = sourceRows(source, results[source.id]);
    if (typeof found === "string") problems.push(found);
    else rows[source.id] = found;
  }
  const failed = new Set(config.sources.filter((source) => !rows[source.id]).map((source) => source.id));
  const single = Object.fromEntries(
    config.sources.filter((source) => source.rows === "one").map((source) => [source.id, rows[source.id]?.[0]]),
  );
  const body: FilledPart[] = [];
  for (const part of config.body) {
    if ("paragraph" in part) {
      const filled = fillText(part.paragraph, single, failed);
      problems.push(...filled.problems);
      body.push({ kind: "paragraph", text: filled.text });
    } else {
      const tableRows = rows[part.table.source];
      if (tableRows) body.push(fillTable(part.table, tableRows));
      else if (!config.sources.some((source) => source.id === part.table.source))
        problems.push(`Bảng nhắc nguồn "${part.table.source}" mà mẫu không khai.`);
    }
  }
  if (problems.length > 0) return { problems };
  return {
    problems: [],
    report: {
      title: config.title,
      ...(config.issuer_above ? { issuerAbove: config.issuer_above } : {}),
      issuer: inputs.issuer.trim(),
      number: numberText(inputs.number, config.number_suffix),
      placeDate: placeDateText(inputs.place, inputs.date),
      kind: config.kind,
      subject: config.subject,
      recipients: config.recipients,
      body,
      signature: config.signature.lines,
      copies: config.copies,
    },
  };
}

/** Tên tệp PDF: phần đầu của mẫu và ngày ban hành, ví dụ bao-cao-ra-soat-dien-tich-2026-12-02.pdf. */
export const reportFileName = (config: ReportConfig, date: string) => `${config.file_name}-${date}.pdf`;
