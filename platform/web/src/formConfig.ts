// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Cấu hình của thành phần biểu mẫu (contracts/form.schema.json, ADR 0030): kiểu dữ liệu, lỗi cấu hình kiểm lại lúc
// chạy, cách đổi cấu hình thành JSON Schema và uiSchema cho rjsf, dữ liệu gửi đi, mã Idempotency-Key và câu truy vấn
// của danh sách chọn. Lệnh thêm dòng và lỗi của nó ở formInsert.ts, lệnh sửa dòng ở formUpdate.ts; phần hiển thị ở
// FormFields.tsx, FormPanel.tsx, CatalogForm.tsx và SourceChoice.tsx. Không có React ở đây để kiểm thử được bằng hàm
// thuần.

import type { RJSFSchema, UiSchema } from "@rjsf/utils";
import { widgetsFor } from "./configOverrides";
import { heldRole, roleList } from "./menu";

export type Source = {
  table: string;
  value: string;
  label: string;
  where?: { column: string; field: string };
  limit?: number;
  /** Cột xếp thứ tự tăng dần thay cho nhãn; chỉ danh sách chọn của bước quy trình khai (contracts/workflow.schema.json) */
  order?: string;
};

export type FormField = {
  name: string;
  label: string;
  type: "string" | "number" | "integer" | "boolean" | "date" | "datetime" | "choice";
  required?: boolean;
  min?: number;
  max?: number;
  max_length?: number;
  multiline?: boolean;
  choices?: { value: string; label: string }[];
  source?: Source;
  /** Dòng gợi ý dưới nhãn của trường (ADR 0050) */
  help?: string;
  /** Tên phần chứa trường; các trường liền nhau cùng tên vào một khung có tiêu đề (ADR 0096) */
  section?: string;
  /** Nửa dòng: hai trường nửa dòng liền nhau đứng chung một dòng trên màn hình rộng */
  width?: "full" | "half";
  /** Kiểu ô: text, textarea (string), select, radio (choice có choices) */
  widget?: string;
  /** Vai trò thấy và gửi trường; bỏ trống là mọi vai trò của biểu mẫu. formForRoles bỏ trường với vai trò khác. */
  roles?: string[];
};

/** Cách hiện một trường tùy chỉnh trên biểu mẫu này; lớp ghi đè của org đặt (ADR 0096). */
export type CustomLook = {
  label?: string;
  help?: string;
  section?: string;
  width?: "full" | "half";
  widget?: string;
  required?: boolean;
  hidden?: boolean;
  /** Chỉ số trong danh sách trường chung (trường gói và trường tùy chỉnh) */
  position?: number;
};

export type FormConfig = {
  title: string;
  description?: string;
  /** Một vai trò, hay danh sách theo thứ tự ưu tiên; nơi mở biểu mẫu ghim một vai trò bằng formForRoles */
  role?: string | string[];
  fields: FormField[];
  /** Đúng một đích: process, insert, hay update kèm version (sửa một dòng mở từ danh mục, ADR 0054) */
  submit: { label: string; process?: string; insert?: string; update?: string; version?: string };
  done: { message: string; menu?: string };
  /** Theo mã trường tùy chỉnh của bảng submit.insert */
  custom_fields?: Record<string, CustomLook>;
};

export type Values = Record<string, unknown>;

export const sourceLimit = (source: Source) => source.limit ?? 200;

/**
 * Vai trò Hasura của mọi yêu cầu từ biểu mẫu. Không khai thì là user, đúng vai trò `make check-fast` đã kiểm; để
 * trống header thì Hasura dùng vai trò mặc định của token, có thể là vai trò khác mà check-fast chưa kiểm. Với danh
 * sách, đây là vai trò đầu tiên: nơi mở biểu mẫu đã ghim vai trò token có (formForRoles), nên phần bên trong luôn
 * nhận cấu hình chỉ còn một vai trò.
 */
export const formRole = (config: FormConfig) => roleList(config.role)[0] ?? "user";

/**
 * Biểu mẫu ghim vào vai trò đầu tiên trong `role` mà token có; undefined khi token không có vai trò nào, biểu mẫu
 * không hiện. Trường khai `roles` không có vai trò đó bị bỏ: không hiện, không đọc, không gửi, ví dụ trạng thái duyệt
 * trên biểu mẫu cán bộ sửa phiếu của mình. Không có gì để đổi thì trả lại chính đối tượng cũ, để useMemo và truy vấn
 * urql theo cấu hình ở bên trong không chạy lại.
 */
export function formForRoles(config: FormConfig, roles: readonly string[]): FormConfig | undefined {
  const role = heldRole(config.role, roles);
  if (role === undefined) return undefined;
  // Cấu hình hỏng (fields không là danh sách) để nguyên cho formProblems báo.
  const all = Array.isArray(config.fields) ? config.fields : [];
  const fields = all.filter((field) => !Array.isArray(field.roles) || field.roles.includes(role));
  const pinned = config.role === undefined || config.role === role;
  if (pinned && fields.length === all.length) return config;
  return { ...config, ...(pinned ? {} : { role }), fields: Array.isArray(config.fields) ? fields : config.fields };
}

const IDENTIFIER = /^[A-Za-z_][A-Za-z0-9_]*$/;
const SLUG = /^[a-z0-9]+(-[a-z0-9]+)*$/;
const ROLE = /^[a-z][a-z0-9_]*$/;
const TYPES = new Set(["string", "number", "integer", "boolean", "date", "datetime", "choice"]);
// Biến lõi tự đặt (docs/api.md), và tiền tố authority_ lõi dành riêng cho biến chọn nhóm xử lý của bước theo bảng
// phân cấp thẩm quyền. Người lập ghi được các tên này thì giả được người khởi tạo, đơn vị hay nhóm duyệt.
const RESERVED = new Set(["initiator", "initiatorName", "tenant", "idempotencyKey"]);

function fieldProblems(field: FormField, earlier: string[]): string[] {
  const problems: string[] = [];
  const at = `trường "${field.label}"`;
  if (!IDENTIFIER.test(field.name) || RESERVED.has(field.name) || field.name.startsWith("authority_")) {
    problems.push(`${at}: "${field.name}" không dùng làm tên biến hay tên cột được`);
  }
  if (!TYPES.has(field.type)) problems.push(`${at}: kiểu "${field.type}" không có`);
  if (field.type === "choice" && (field.choices === undefined) === (field.source === undefined)) {
    problems.push(`${at}: trường chọn cần đúng một trong choices và source`);
  }
  // Giá trị rỗng bị payloadOf coi là chưa điền: chọn mục đó thì trường bắt buộc vẫn bị bỏ khi gửi, và trường con lọc
  // theo nó bị khóa mãi.
  if (field.choices?.some((choice) => typeof choice?.value !== "string" || choice.value === "")) {
    problems.push(`${at}: mỗi mục của choices cần value khác rỗng`);
  }
  // Gợi ý hiện dạng chữ dưới nhãn; giá trị không phải chữ thì React vẽ thành gì không đoán trước được.
  if (field.help !== undefined && (typeof field.help !== "string" || !/\S/.test(field.help))) {
    problems.push(`${at}: help phải là một dòng chữ`);
  }
  if (field.section !== undefined && (typeof field.section !== "string" || !/\S/.test(field.section))) {
    problems.push(`${at}: section phải là một dòng chữ`);
  }
  if (field.width !== undefined && field.width !== "full" && field.width !== "half") {
    problems.push(`${at}: width phải là full hay half`);
  }
  if (field.widget !== undefined && !widgetsFor(field.type, field.source !== undefined).includes(field.widget)) {
    problems.push(`${at}: kiểu ô "${field.widget}" không hợp với kiểu trường`);
  }
  const source = field.source;
  if (!source) return problems;
  const names = [source.table, source.value, source.label, ...(source.where ? [source.where.column] : [])];
  for (const name of names) {
    if (!IDENTIFIER.test(name)) problems.push(`${at}: "${name}" không phải tên bảng hay cột hợp lệ`);
  }
  if (source.where && !earlier.includes(source.where.field)) {
    problems.push(`${at}: lọc theo "${source.where.field}", không phải trường đứng trước nó`);
  }
  const limit = sourceLimit(source);
  if (!Number.isInteger(limit) || limit < 1 || limit > 500) problems.push(`${at}: limit phải từ 1 tới 500`);
  return problems;
}

/**
 * Lỗi của cấu hình, kiểm lại lúc chạy dù `make check-fast` đã kiểm: cấu hình là dữ liệu của gói đọc từ CSDL, và tên
 * bảng, cột, trường được ghép vào câu GraphQL hay vào header. Một tên chứa dấu ngoặc sẽ đổi nghĩa câu truy vấn. Trả
 * danh sách rỗng khi dùng được.
 */
export function formProblems(config: FormConfig): string[] {
  if (!Array.isArray(config.fields) || config.fields.length === 0) return ["biểu mẫu không có trường nào"];
  const names = config.fields.map((field) => field.name);
  const problems = config.fields.flatMap((field, index) => fieldProblems(field, names.slice(0, index)));
  for (const name of new Set(names.filter((name, index) => names.indexOf(name) !== index))) {
    problems.push(`trường "${name}" được khai hai lần`);
  }
  const { process, insert, update, version } = config.submit ?? {};
  if ([process, insert, update].filter((target) => target !== undefined).length !== 1) {
    problems.push("submit cần đúng một trong process, insert và update");
  }
  if (process !== undefined && !SLUG.test(process)) problems.push(`khóa quy trình "${process}" không hợp lệ`);
  for (const table of [insert, update]) {
    if (table !== undefined && !IDENTIFIER.test(table)) problems.push(`bảng "${table}" không hợp lệ`);
  }
  // Không có cột so thì lệnh sửa ghi đè lần sửa của người khác mà không ai biết; cột lạ thì đổi nghĩa câu truy vấn.
  if (update !== undefined && (version === undefined || !IDENTIFIER.test(version))) {
    problems.push("submit.update cần version là tên cột thời điểm sửa cuối");
  }
  if (version !== undefined && update === undefined) problems.push("submit.version chỉ dùng cùng submit.update");
  // Vai trò đi vào header của yêu cầu; một giá trị lạ có thể là header khác.
  if (Array.isArray(config.role) && config.role.length === 0) problems.push("role là danh sách rỗng");
  for (const role of config.role === undefined ? [] : roleList(config.role)) {
    if (!ROLE.test(role)) problems.push(`vai trò "${role}" không hợp lệ`);
  }
  const declared = roleList(config.role ?? "user");
  for (const field of config.fields) {
    for (const role of Array.isArray(field.roles) ? field.roles : []) {
      if (!declared.includes(role)) problems.push(`trường "${field.label}": vai trò "${role}" không có trong role`);
    }
  }
  return problems;
}

// Bỏ khóa không khai thay vì để giá trị undefined: schema là dữ liệu cho bộ kiểm, một khóa mang undefined có thể bị
// đọc như một luật.
const compact = (schema: RJSFSchema): RJSFSchema =>
  Object.fromEntries(Object.entries(schema).filter(([, value]) => value !== undefined));

function propertyOf(field: FormField): RJSFSchema {
  const title = field.label;
  switch (field.type) {
    case "number":
    case "integer":
      return { type: field.type, title, minimum: field.min, maximum: field.max };
    case "boolean":
      // Ô đánh dấu luôn có giá trị; bắt buộc nghĩa là phải đánh dấu.
      return { type: "boolean", title, default: false, ...(field.required ? { const: true } : {}) };
    case "date":
      return { type: "string", format: "date", title };
    case "datetime":
      return { type: "string", format: "date-time", title };
    case "choice":
      if (field.choices) {
        return { type: "string", title, oneOf: field.choices.map((c) => ({ const: c.value, title: c.label })) };
      }
      return { type: "string", title };
    default:
      return { type: "string", title, maxLength: field.max_length };
  }
}

/**
 * Gợi ý của gói đi qua ui:description chứ không qua ui:help: ô của rjsf-mantine đưa nó vào description của Mantine,
 * Mantine tự gắn aria-describedby của ô vào dòng đó. ui:help vẽ một dòng riêng mà aria-describedby của Mantine đè mất.
 */
const helpOf = (field: FormField): UiSchema => (field.help ? { "ui:description": field.help } : {});

function uiOf(field: FormField, config: FormConfig): UiSchema {
  // Kiểu ô của phần chỉnh thắng multiline của gói; select là ô mặc định của trường chọn.
  const widget = field.widget ?? (field.multiline ? "textarea" : undefined);
  if (widget === "textarea" || widget === "radio") return { "ui:widget": widget, ...helpOf(field) };
  // Ô ngày giờ riêng (DateTimeField.tsx): nhập và hiện theo giờ Việt Nam, gửi mốc có độ lệch +07:00.
  if (field.type === "datetime") return { "ui:widget": "vnDateTime", ...helpOf(field) };
  // Ô ngày của rjsf-mantine mặc định hiện "2026-12-01"; trang hiện "01/12/2026" (format.ts), ô sửa cũng vậy. Giá trị
  // gửi đi vẫn là ngày ISO (valueFormat mặc định của ô).
  if (field.type === "date") return { "ui:options": { displayFormat: "DD/MM/YYYY" }, ...helpOf(field) };
  if (!field.source) return helpOf(field);
  const parent = config.fields.find((candidate) => candidate.name === field.source?.where?.field);
  return {
    "ui:widget": "sourceChoice",
    "ui:options": { source: field.source, parentLabel: parent?.label },
    ...helpOf(field),
  };
}

/**
 * JSON Schema và uiSchema mà rjsf vẽ. Chỉ dựng từ các khóa đã biết của cấu hình, không chép phần nào của cấu hình
 * vào uiSchema nguyên văn: rjsf có tùy chọn hiện chữ dạng HTML, gói không bật được chúng qua đây.
 */
export function formSchema(config: FormConfig): { schema: RJSFSchema; uiSchema: UiSchema } {
  const required = config.fields.filter((f) => f.required && f.type !== "boolean").map((f) => f.name);
  return {
    schema: {
      type: "object",
      required,
      properties: Object.fromEntries(config.fields.map((field) => [field.name, compact(propertyOf(field))])),
    },
    uiSchema: {
      ...Object.fromEntries(config.fields.map((field) => [field.name, uiOf(field, config)])),
      ...(hasLayout(config) ? { "ui:options": { layout: formLayout(config) } } : {}),
    },
  };
}

export type LayoutSection = { title?: string; rows: string[][] };

/** Có phần hay nửa dòng nào không; không có thì biểu mẫu vẽ một cột như trước (ADR 0050). */
export const hasLayout = (config: FormConfig) =>
  config.fields.some((field) => field.section !== undefined || field.width === "half");

/**
 * Bề rộng tối đa của biểu mẫu (px). Biểu mẫu có phần hay hai trường một dòng rộng theo khung nội dung tới mức trần, để
 * màn hình rộng không còn một cột hẹp giữa trang; biểu mẫu một cột giữ cột hẹp (ADR 0050), vì ô nhập kéo dài hết màn
 * hình làm mắt phải đi ngang xa giữa nhãn và ô mà không thêm chỗ cho trường nào.
 */
export const formMaxWidth = (config: FormConfig) => (hasLayout(config) ? 1040 : 640);

/**
 * Bố cục vẽ: các trường liền nhau cùng tên phần vào một phần, trong phần thì hai trường nửa dòng liền nhau chung một
 * dòng. Hai đoạn cùng tên mà không liền nhau là hai phần: thứ tự trường là thứ tự người điền, không xếp lại.
 */
export function formLayout(config: FormConfig): LayoutSection[] {
  const sections: LayoutSection[] = [];
  for (const field of config.fields) {
    let section = sections.at(-1);
    if (!section || section.title !== field.section) {
      section = { ...(field.section !== undefined ? { title: field.section } : {}), rows: [] };
      sections.push(section);
    }
    const row = section.rows.at(-1);
    const previous = row?.length === 1 ? config.fields.find((f) => f.name === row[0]) : undefined;
    if (row && field.width === "half" && previous?.width === "half") row.push(field.name);
    else section.rows.push([field.name]);
  }
  return sections;
}

const empty = (value: unknown) => value === undefined || value === null || value === "";

/**
 * Đổi trường cha thì xóa trường con lọc theo nó (và con của con, vì trường con luôn đứng sau): giá trị cũ của con
 * thuộc danh sách của cha cũ, giữ lại thì gửi đi một cặp không khớp nhau.
 */
export function clearDependents(config: FormConfig, previous: Values, next: Values): Values {
  const result = { ...next };
  for (const field of config.fields) {
    const parent = field.source?.where?.field;
    if (parent !== undefined && previous[parent] !== result[parent]) delete result[field.name];
  }
  return result;
}

/** Dữ liệu gửi đi theo thứ tự khai của trường, bỏ trường trống; 0 và false là giá trị. */
export function payloadOf(config: FormConfig, data: Values): Values {
  return Object.fromEntries(config.fields.filter((f) => !empty(data[f.name])).map((f) => [f.name, data[f.name]]));
}

/** Mã Idempotency-Key và dữ liệu lần cuối gửi kèm mã đó; chưa gửi lần nào thì sent trống. */
export type KeyState = { key: string; sent?: string };

/**
 * Mã cho lần gửi này. Cùng dữ liệu (bấm đúp, gửi lại sau lỗi mạng) dùng lại mã nên workflow-api trả quy trình đã tạo
 * thay vì tạo thêm. Dữ liệu đã đổi thì là một hồ sơ khác: dùng lại mã sẽ làm workflow-api trả hồ sơ cũ và nội dung
 * mới bị mất mà người gửi tưởng đã gửi.
 */
export function keyFor(state: KeyState, payload: string, newKey: () => string): KeyState {
  if (state.sent === undefined || state.sent === payload) return { key: state.key, sent: payload };
  return { key: newKey(), sent: payload };
}

/**
 * Câu truy vấn của một danh sách chọn, xếp theo nhãn rồi giá trị để thứ tự ổn định giữa các lần tải. Giá trị lọc đi
 * qua biến của câu truy vấn, không ghép vào chuỗi. Xin thừa một dòng so với trần để biết danh sách còn mục chưa hiện.
 */
export function sourceQuery(source: Source, parent: unknown): { query: string; variables: Values } {
  const where = source.where ? { [source.where.column]: { _eq: parent } } : {};
  const columns = [...new Set([source.label, source.value])];
  return {
    query:
      `query($where: ${source.table}_bool_exp!, $order_by: [${source.table}_order_by!], $limit: Int!) ` +
      `{ rows: ${source.table}(where: $where, order_by: $order_by, limit: $limit) { ${columns.join(" ")} } }`,
    variables: {
      where,
      // Thứ tự gói khai (ví dụ thứ tự ưu tiên do view tính) phải giữ nguyên; không khai thì xếp theo nhãn.
      order_by: source.order ? [{ [source.order]: "asc" }] : columns.map((column) => ({ [column]: "asc" })),
      limit: sourceLimit(source) + 1,
    },
  };
}

/** Mục của danh sách chọn: giá trị gửi đi dạng chữ, bỏ dòng không có giá trị và giá trị trùng. */
export function sourceOptions(source: Source, rows: Values[]): { value: string; label: string }[] {
  const seen = new Set<string>();
  return rows.slice(0, sourceLimit(source)).flatMap((row) => {
    const raw = row[source.value];
    if (empty(raw) || seen.has(String(raw))) return [];
    seen.add(String(raw));
    const label = row[source.label];
    return [{ value: String(raw), label: empty(label) ? String(raw) : String(label) }];
  });
}
