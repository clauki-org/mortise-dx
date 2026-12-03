// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Cấu hình của thành phần danh mục (contracts/catalog.schema.json): kiểu dữ liệu, lỗi cấu hình mà schema không bắt
// được, cách đọc đường dẫn thành các chặng cha → con, và cách hiện từng giá trị. Câu truy vấn sinh từ cấu hình nằm
// ở catalogQuery.ts; phần hiển thị ở Catalog.tsx, CatalogRecord.tsx và CatalogTable.tsx. Không có React ở đây để
// kiểm thử được bằng hàm thuần.

import type { CreateAction } from "./appNav";
import type { Attach } from "./blockContext";
import type { Preset } from "./catalogPresets";
import { type StatusConfig, statusProblems } from "./catalogStatus";
import type { CalendarConfig, KanbanConfig } from "./catalogViews";
import { type DocumentsConfig, documentsProblems } from "./documents";
import { whenProblems } from "./editGate";
import { formatDate, formatDateTime, formatNumber } from "./format";
import { type FormConfig, formProblems } from "./formConfig";
import { TONES, type Tone } from "./tones";

export type Field = {
  /**
   * Tên cột, hoặc <quan hệ>.<cột> để đọc qua quan hệ một-một. Loại sau hiện ở màn hình chi tiết và ở cột của danh sách
   * (không phải cột đầu), không dùng để tìm, lọc hay xếp.
   */
  name: string;
  label: string;
  type?: "text" | "number" | "date" | "datetime";
  choices?: Choice[];
  /**
   * Giá trị là tên đăng nhập của một người (gói ghi từ token): hiện họ tên trong danh bạ đơn vị, không có thì tên đăng
   * nhập. Tìm, lọc, xuất tệp vẫn theo giá trị đã lưu.
   */
  person?: boolean;
  /** Cột dữ liệu cá nhân (ADR 0094): computed field đã che, và vai trò được đọc bản gốc; cách đọc ở catalogMask.ts */
  masked?: { field: string; roles: string[] };
};

/** Một giá trị cố định của trường: giá trị lưu, chữ hiện ra, và nghĩa màu của nhãn nếu gói khai (ADR 0050). */
export type Choice = { value: string; label: string; tone?: Tone };

/** Một loại đối tượng: đọc bảng nào, có trường nào, danh sách hiện gì, và các loại đối tượng con lồng trong nó. */
export type CatalogNode = {
  source: string;
  key?: string;
  /** Bảng mà biểu mẫu sửa, thêm dòng ghi vào khi source là view đọc chéo đơn vị dựng trên bảng đó (ADR 0069) */
  writes?: string;
  fields: Field[];
  list: {
    columns: string[];
    search?: string[];
    filters?: string[];
    sort?: Sort;
    page_size?: number;
    /** Nút tạo mới trên đầu danh sách ngoài cùng, mỗi nút mở một biểu mẫu của gói (ADR 0078) */
    actions?: CreateAction[];
    /** Cột tiến độ hồ sơ của dòng, đọc từ workflow-api (ADR 0110) */
    status?: StatusConfig;
  };
  detail?: {
    title?: string;
    children?: Child[];
    actions?: Action[];
    documents?: DocumentsConfig;
    edit?: Edit;
    blocks?: RecordBlock[];
    text?: TextBlock;
    device?: DeviceBlock;
  };
};

/** Khối trong chi tiết dòng (ADR 0068): mục của chính gói, kiểu, và cách gắn với dòng đang xem. */
export type RecordBlock = { item: string; variant?: string; attach?: Attach };

/**
 * Nút sửa dòng đang xem: biểu mẫu có submit.update trỏ tới bảng của chính loại đối tượng này (ADR 0054); `when` là
 * điều kiện dòng của quyền update, nút chỉ hiện khi dòng đang xem thỏa nó (editGate.ts).
 */
export type Edit = { label: string; form: FormConfig; when?: Record<string, unknown> };

/** Một trường chữ dài hiện nguyên dòng trên màn hình chi tiết, kèm nút tải về thành tệp .txt (tên tệp: download-khóa). */
export type TextBlock = { field: string; title: string; download: string };

/** Số đo mới nhất của thiết bị có mã nằm trong một trường của dòng (ADR 0105). */
export type DeviceBlock = { field: string; title: string; empty?: string };

/** Nút thêm dòng con: biểu mẫu có submit.insert trỏ tới bảng của loại con; cột via nhận khóa của dòng cha. */
export type Add = { label: string; parent?: string; form: FormConfig };

/**
 * Nút nạp nhiều dòng con từ tệp Excel hay CSV (ADR 0064): biểu mẫu có submit.insert trỏ tới bảng của loại con; mỗi
 * trường là một cột của tệp, nhãn là tiêu đề cột. Cột via nhận khóa của dòng cha; unique là trường không được trùng
 * trong tệp và với dòng con đã có.
 */
export type Import = { label: string; max_rows: number; unique?: string; form: FormConfig };

/** Trần số dòng mỗi lần nạp, cùng giá trị với maximum của max_rows trong contracts/catalog.schema.json. */
export const IMPORT_ROWS_CEILING = 1000;

/** Nút khởi tạo quy trình cho dòng đang xem: tên biến của quy trình -> khóa hoặc trường của dòng (ADR 0026). */
export type Action = { id: string; label: string; process: string; variables: Record<string, string> };

/** Loại đối tượng con: khai như cha, thêm tên ngắn dùng trong đường dẫn và cột chứa khóa của cha. */
export type Child = CatalogNode & { id: string; label: string; via: string; add?: Add; import?: Import };

/**
 * Cấu hình gói đưa cho thành phần: loại đối tượng ngoài cùng, kèm tiêu đề, kiểu và mục của Kanban, Lịch (ADR 0066), và
 * điều kiện có tên mà con số của bảng điều hành mở (ADR 0072).
 */
export type CatalogConfig = CatalogNode & {
  title: string;
  description?: string;
  variant?: string;
  kanban?: KanbanConfig;
  calendar?: CalendarConfig;
  presets?: Record<string, Preset>;
};

export type Sort = { field: string; direction?: "asc" | "desc" };

export type Row = Record<string, unknown>;

export const keyOf = (config: CatalogNode) => config.key ?? "id";
/** Bảng mà biểu mẫu của loại đối tượng này ghi vào: writes nếu khai, không thì chính bảng của danh sách. */
export const writesOf = (config: CatalogNode) => config.writes ?? config.source;
export const pageSize = (config: CatalogNode) => config.list.page_size ?? 20;
export const fieldOf = (config: CatalogNode, name: string) => config.fields.find((field) => field.name === name);
// Schema buộc list.columns có ít nhất một cột; khóa chỉ là giá trị dự phòng để kiểu không phải mang undefined.
export const firstColumn = (config: CatalogNode) => config.list.columns[0] ?? keyOf(config);
export const titleField = (config: CatalogNode) => config.detail?.title ?? firstColumn(config);

const IDENTIFIER = /^[A-Za-z_][A-Za-z0-9_]*$/;
const FIELD_PATH = /^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)?$/;
// Cùng luật tên vai trò với điều kiện có tên (catalogPresets.ts).
const MASK_ROLE = /^[a-z][a-z0-9_]*$/;

/** Giá trị của một trường trên dòng Hasura trả; trường qua quan hệ nằm trong đối tượng con cùng tên quan hệ. */
export function fieldValue(row: Row, name: string): unknown {
  const [head = "", tail] = name.split(".");
  const value = row[head];
  if (tail === undefined) return value;
  return typeof value === "object" && value !== null ? (value as Row)[tail] : undefined;
}

/**
 * Lỗi của cấu hình mà schema không diễn đạt được (tên trỏ tới trường chưa khai) và luật tên mà câu truy vấn dựa
 * vào. Cấu hình là dữ liệu của gói chứ không phải mã, nên tên được kiểm lại ở đây trước khi ghép vào câu truy vấn: một tên
 * chứa dấu ngoặc sẽ đổi nghĩa câu truy vấn. Trả danh sách rỗng khi dùng được.
 */
function nodeProblems(config: CatalogNode): string[] {
  const problems: string[] = [];
  const names = config.fields.map((field) => field.name);
  const identifiers = [config.source, keyOf(config), ...(config.detail?.children ?? []).map((c) => c.via)];
  for (const name of identifiers) {
    if (!IDENTIFIER.test(name)) problems.push(`"${name}" không phải tên hợp lệ (chỉ chữ không dấu, số, gạch dưới)`);
  }
  for (const name of names) {
    if (!FIELD_PATH.test(name)) problems.push(`"${name}" không phải tên trường hợp lệ (cột, hoặc quan hệ.cột)`);
  }
  for (const name of new Set(names.filter((name, index) => names.indexOf(name) !== index))) {
    problems.push(`trường "${name}" được khai hai lần trong fields`);
  }
  // Tên computed field ghép vào câu truy vấn, vai trò vào header X-Hasura-Role (ADR 0094): kiểm lại theo luật tên.
  for (const field of config.fields) {
    if (!field.masked) continue;
    if (!IDENTIFIER.test(field.name) || !IDENTIFIER.test(field.masked.field))
      problems.push(`trường che "${field.name}" cần tên cột và masked.field hợp lệ`);
    for (const role of field.masked.roles.filter((role) => !MASK_ROLE.test(role)))
      problems.push(`masked.roles của "${field.name}" có vai trò "${role}" không hợp lệ`);
  }
  const [first, ...rest] = config.list.columns;
  for (const name of rest.filter((name) => !IDENTIFIER.test(name))) {
    if (!names.includes(name)) problems.push(`list.columns dùng trường "${name}" chưa khai trong fields`);
  }
  // Cột sau cột đầu được đọc qua quan hệ (catalogQuery.ts gom thành `quan_hệ { cột }`); cột đầu là liên kết tới chi
  // tiết, thứ tự mặc định và tiêu đề, đều cần cột của chính bảng.
  const used: [string, string[]][] = [
    ["list.columns", [first ?? "", ...rest.filter((name) => IDENTIFIER.test(name))]],
    ["list.search", config.list.search ?? []],
    ["list.filters", config.list.filters ?? []],
    ["list.sort", config.list.sort ? [config.list.sort.field] : []],
    ["detail.title", config.detail?.title ? [config.detail.title] : []],
    ["detail.text", config.detail?.text ? [config.detail.text.field] : []],
    ["detail.device", config.detail?.device ? [config.detail.device.field] : []],
  ];
  for (const [where, list] of used) {
    for (const name of list) {
      if (!names.includes(name)) problems.push(`${where} dùng trường "${name}" chưa khai trong fields`);
      // Hasura lọc, xếp theo cột của chính bảng; tìm hay xếp theo trường qua quan hệ thì câu truy vấn bị từ chối.
      else if (!IDENTIFIER.test(name)) problems.push(`${where} chỉ nhận cột của chính bảng, không nhận "${name}"`);
    }
  }
  for (const name of config.list.filters ?? []) {
    if (fieldOf(config, name) && !fieldOf(config, name)?.choices) {
      problems.push(`list.filters dùng trường "${name}" không có choices`);
    }
  }
  for (const field of config.fields) {
    // Cấu hình đọc từ CSDL, không qua schema lúc chạy: nghĩa lạ thì nhãn không có màu nào mà người đọc vẫn tưởng có.
    for (const choice of field.choices ?? []) {
      if (choice.tone !== undefined && !(TONES as readonly string[]).includes(choice.tone)) {
        problems.push(`trường "${field.name}" khai tone "${choice.tone}" ngoài ${TONES.join(", ")}`);
      }
    }
  }
  for (const name of config.list.search ?? []) {
    const field = fieldOf(config, name);
    // Tìm chữ dùng phép so mẫu của CSDL, chỉ có trên cột chữ; trên cột số hay ngày Hasura từ chối cả câu truy vấn.
    if (field && ((field.type ?? "text") !== "text" || field.choices)) {
      problems.push(`list.search dùng trường "${name}" không phải kiểu text`);
    }
  }
  const documents = config.detail?.documents;
  return [
    ...problems,
    ...actionProblems(config, names),
    ...(documents ? documentsProblems(documents) : []),
    ...editProblems(config),
  ];
}

/**
 * Biểu mẫu mở từ danh mục ghi vào đúng bảng của danh sách nó đứng cạnh (hay bảng writes mà view của danh sách dựng
 * trên đó): trỏ sang bảng khác thì danh sách không đổi sau khi lưu, và khóa của dòng đang xem bị so với cột của một
 * bảng khác.
 */
function editProblems(config: CatalogNode): string[] {
  const edit = config.detail?.edit;
  if (!edit) return [];
  const at = `nút "${edit.label}"`;
  const problems = [...formProblems(edit.form), ...whenProblems(edit.when)].map((problem) => `${at}: ${problem}`);
  if (edit.form.submit?.update !== writesOf(config)) {
    problems.push(`${at}: biểu mẫu phải sửa bảng ${writesOf(config)} của danh sách này (submit.update)`);
  }
  return problems;
}

/** Lỗi của nút thêm dòng con; cột via do danh mục đặt từ dòng cha nên không được là trường người dùng sửa. */
function addProblems(parent: CatalogNode, child: Child): string[] {
  const add = child.add;
  if (!add) return [];
  const at = `nút "${add.label}"`;
  const problems = formProblems(add.form).map((problem) => `${at}: ${problem}`);
  if (add.form.submit?.insert !== writesOf(child)) {
    problems.push(`${at}: biểu mẫu phải thêm dòng vào bảng ${writesOf(child)} (submit.insert)`);
  }
  if (add.form.fields?.some((field) => field.name === child.via)) {
    problems.push(`${at}: cột ${child.via} nhận khóa của dòng cha, không khai thành trường`);
  }
  const shown = add.parent;
  if (shown !== undefined && shown !== keyOf(parent) && !fieldOf(parent, shown)) {
    problems.push(`${at}: parent "${shown}" không phải khóa hay trường đã khai của dòng cha`);
  }
  return problems;
}

/**
 * Lỗi của nút nạp từ tệp. Trường chọn từ bảng (source) cần đọc bảng cho từng dòng, ô đúng/sai không có cách gõ chung
 * trong bảng tính; cả hai không nạp được nên bị từ chối ngay thay vì để mọi dòng của tệp cùng lỗi.
 */
function importProblems(child: Child): string[] {
  const load = child.import;
  if (!load) return [];
  const at = `nút "${load.label}"`;
  const problems = formProblems(load.form).map((problem) => `${at}: ${problem}`);
  if (load.form.submit?.insert !== child.source) {
    problems.push(`${at}: biểu mẫu phải thêm dòng vào bảng ${child.source} (submit.insert)`);
  }
  const fields = Array.isArray(load.form.fields) ? load.form.fields : [];
  if (fields.some((field) => field.name === child.via)) {
    problems.push(`${at}: cột ${child.via} nhận khóa của dòng cha, không khai thành trường`);
  }
  for (const field of fields) {
    if (field.source || field.type === "boolean") {
      problems.push(`${at}: trường "${field.label}" không nạp từ tệp được (source hay boolean)`);
    }
  }
  if (!Number.isInteger(load.max_rows) || load.max_rows < 1 || load.max_rows > IMPORT_ROWS_CEILING) {
    problems.push(`${at}: max_rows phải từ 1 tới ${IMPORT_ROWS_CEILING}`);
  }
  if (load.unique !== undefined && !fields.some((field) => field.name === load.unique)) {
    problems.push(`${at}: unique "${load.unique}" không phải trường của biểu mẫu`);
  }
  return problems;
}

/** Nút trỏ tới trường chưa khai thì biến của quy trình nhận giá trị trống; báo ngay thay vì đợi người dùng bấm. */
function actionProblems(config: CatalogNode, names: string[]): string[] {
  const problems: string[] = [];
  const actions = config.detail?.actions ?? [];
  const ids = actions.map((action) => action.id);
  for (const id of new Set(ids.filter((id, index) => ids.indexOf(id) !== index))) {
    problems.push(`hai nút cùng tên ngắn "${id}"`);
  }
  for (const action of actions) {
    for (const [variable, source] of Object.entries(action.variables)) {
      if (source !== keyOf(config) && !names.includes(source)) {
        problems.push(
          `nút "${action.label}" lấy biến "${variable}" từ "${source}", không phải khóa hay trường đã khai`,
        );
      }
    }
  }
  return problems;
}

const SLUG = /^[a-z0-9]+(-[a-z0-9]+)*$/;

/** Lỗi của một loại đối tượng và của mọi loại đối tượng con lồng trong nó; lỗi của con mang tên bảng con ở đầu. */
export function configProblems(config: CatalogNode): string[] {
  const children = config.detail?.children ?? [];
  const problems = [...nodeProblems(config), ...statusProblems(config.list.status)];
  const ids = children.map((child) => child.id);
  for (const id of new Set(ids)) {
    if (!SLUG.test(id))
      problems.push(`"${id}" không dùng làm tên ngắn của đối tượng con được (chữ thường, số, gạch ngang)`);
    // Tên ngắn nằm trong đường dẫn; hai loại con trùng tên thì đường dẫn tới loại thứ hai mở ra loại thứ nhất.
    if (ids.indexOf(id) !== ids.lastIndexOf(id)) problems.push(`hai loại đối tượng con cùng tên ngắn "${id}"`);
  }
  const nested = children.flatMap((child) =>
    [...addProblems(config, child), ...importProblems(child), ...configProblems(child)].map(
      (p) => `${child.label}: ${p}`,
    ),
  );
  return [...problems, ...nested];
}

/** Câu báo lỗi cấu hình cho người dùng: họ không sửa được, nên câu nói rõ phải báo ai. */
export const problemText = (problems: string[]) =>
  `Danh mục này chưa dùng được vì cấu hình của ứng dụng có lỗi. Báo bộ phận kỹ thuật sửa. Chi tiết: ${problems.join("; ")}.`;

/** Một chặng trên đường từ đối tượng ngoài cùng tới dòng đang xem. */
export type Step = {
  node: CatalogNode;
  /** Giá trị khóa của dòng ở chặng này, lấy từ đường dẫn */
  key: string;
  /** Cột của dòng này chứa khóa của dòng ở chặng trước; chặng đầu không có */
  via?: string;
  /** Đường dẫn tới dòng này, tính từ địa chỉ gốc của thành phần, đã mã hóa */
  path: string;
};

/**
 * Đọc phần đường dẫn sau địa chỉ gốc, dạng <khóa>/<con>/<khóa>/<con>/<khóa>..., thành các chặng từ đối tượng ngoài
 * cùng vào trong. Trả undefined khi đường dẫn không khớp cấu hình (tên loại con không có, hoặc thiếu khóa).
 */
export function resolvePath(config: CatalogNode, segments: string[]): Step[] | undefined {
  if (segments.length % 2 === 0) return undefined;
  const steps: Step[] = [];
  let node = config;
  let via: string | undefined;
  for (let index = 0; index < segments.length; index += 2) {
    const key = segments[index];
    if (key === undefined) return undefined;
    const path = segments
      .slice(0, index + 1)
      .map(encodeURIComponent)
      .join("/");
    steps.push({ node, key, via, path });
    const next = segments[index + 1];
    if (next === undefined) break;
    const child = node.detail?.children?.find((candidate) => candidate.id === next);
    if (!child) return undefined;
    node = child;
    via = child.via;
  }
  return steps;
}

/** Chữ hiện ra cho một giá trị, theo kiểu và choices của trường; giá trị trống hiện thành chuỗi rỗng. */
export function display(field: Field, value: unknown): string {
  if (value === null || value === undefined || value === "") return "";
  const choice = field.choices?.find((candidate) => candidate.value === String(value));
  if (choice) return choice.label;
  if (field.type === "number") return typeof value === "number" ? formatNumber(value) : String(value);
  if (field.type === "date") return formatDate(String(value));
  if (field.type === "datetime") return formatDateTime(String(value));
  return String(value);
}

/** Nghĩa màu của một giá trị khi gói khai tone cho lựa chọn đó; còn lại hiện chữ thường, không thành nhãn. */
export function toneOf(field: Field, value: unknown): Tone | undefined {
  if (value === null || value === undefined) return undefined;
  return field.choices?.find((candidate) => candidate.value === String(value))?.tone;
}

/** Một giá trị mà nút sẽ gửi, kèm nhãn của trường để hộp xác nhận cho người bấm thấy trước. */
export type Sent = { label: string; text: string };

/**
 * Biến gửi khi bấm nút, lấy từ dòng đang xem với kiểu Hasura trả (số vẫn là số, để cổng rẽ nhánh của BPMN so được).
 * `shown` là các giá trị lấy từ trường đã khai; khóa của dòng là mã kỹ thuật nên không hiện. `missing` là nhãn của
 * trường còn trống: gửi giá trị trống thì quy trình đi nhánh mặc định hoặc hồ sơ thiếu thông tin, nên không cho gửi.
 */
export function actionVariables(config: CatalogNode, action: Action, row: Row) {
  const variables: Record<string, unknown> = {};
  const shown: Sent[] = [];
  const missing: string[] = [];
  for (const [variable, source] of Object.entries(action.variables)) {
    const value = fieldValue(row, source);
    const field = fieldOf(config, source);
    if (value === null || value === undefined || value === "") missing.push(field?.label ?? source);
    else variables[variable] = value;
    if (field) shown.push({ label: field.label, text: display(field, value) });
  }
  return { variables, shown, missing };
}
