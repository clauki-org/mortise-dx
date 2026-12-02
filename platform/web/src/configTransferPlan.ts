// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// So tệp cấu hình đã kiểm (configTransferCheck.ts) với ba bảng của org đang đăng nhập, ra phần xem trước và các lệnh
// ghi. Cùng nghĩa với `scripts/preset-config.py apply` (ADR 0075): chỉ thêm dòng chưa có; dòng đã có giữ nguyên kể cả
// khi tệp ghi giá trị khác, dòng có trong CSDL mà không có trong tệp cũng không bị xóa. Thứ tự ghi như steps() của
// scripts/preset_config.py. Mục của gói chưa cài ở bản cài này bị bỏ qua. Gửi lệnh ở ConfigTransfer.tsx.

import { byCode, CORE_APP, type ConfigRows, type FieldRow, type Installed, type OverrideRow } from "./configTransfer";
import type { ConfigFile, Located } from "./configTransferCheck";

export type Table = "custom_fields" | "config_overrides" | "app_states";
/** Một lệnh ghi: bảng, vị trí trong tệp, cột gửi đi (tenant gốc do Hasura đặt từ token). */
export type Step = { table: Table; where: string; line: number; columns: Record<string, unknown>; text: string };
export type Entry = { where: string; line: number; text: string };
export type Plan = { steps: Step[]; kept: Entry[]; skipped: Entry[]; same: number };

const KIND_TEXT: Record<string, string> = {
  label: "nhãn",
  hidden: "ẩn hiện",
  order: "thứ tự",
  variant: "kiểu",
  block: "khối",
  threshold: "ngưỡng",
  section: "phần",
  width: "độ rộng",
  required: "bắt buộc",
  help: "gợi ý",
  widget: "kiểu ô",
};

const equal = (a: unknown, b: unknown): boolean => {
  if (typeof a !== "object" || typeof b !== "object" || a === null || b === null) return a === b;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  return [...keys].every((key) => equal((a as Record<string, unknown>)[key], (b as Record<string, unknown>)[key]));
};

const nameOf = (installed: Installed[], app: string) =>
  app === CORE_APP ? "Lõi" : (installed.find((row) => row.app === app)?.name ?? app);
const value = (v: unknown) => (typeof v === "string" ? `"${v}"` : JSON.stringify(v));

/** Câu mô tả một phần chỉnh trên phần xem trước, viết bằng tên gói chứ không bằng mã. */
export function overrideText(row: OverrideRow, installed: Installed[]): string {
  const place = `${nameOf(installed, row.app)}, mục ${row.item}`;
  const what = row.target ? `${KIND_TEXT[row.kind] ?? row.kind} của ${row.target}` : (KIND_TEXT[row.kind] ?? row.kind);
  if (row.kind === "block") return `${place}: ${row.value ? "thêm" : "gỡ"} khối ${row.target}`;
  if (row.kind === "required") return `${place}: đặt ${row.target} là bắt buộc`;
  if (row.kind === "hidden") return `${place}: ${row.value ? "ẩn" : "hiện"} ${row.target || "mục trên menu"}`;
  return `${place}: ${what} thành ${value(row.value)}`;
}

const fieldText = (row: FieldRow, installed: Installed[]) =>
  `${nameOf(installed, row.app)}, bảng ${row.source}: trường "${row.label}" (${row.code}, ${row.kind}${row.required ? ", bắt buộc" : ""})`;

const appText = (app: string, enabled: boolean, installed: Installed[]) =>
  `${enabled ? "Bật" : "Tắt"} ứng dụng ${nameOf(installed, app)}`;

/**
 * Gói cần trước, gói dùng sau (dependency_order() của scripts/preset_config.py): trigger app_states_guard từ chối bật
 * gói khi gói nó cần chưa bật, và tắt gói khi gói đang bật khác cần nó.
 */
export function dependencyOrder(apps: string[], installed: Installed[]): string[] {
  const ordered: string[] = [];
  const visit = (app: string, path: string[]) => {
    if (ordered.includes(app) || path.includes(app)) return;
    for (const needed of installed.find((row) => row.app === app)?.requires ?? []) {
      if (apps.includes(needed)) visit(needed, [...path, app]);
    }
    ordered.push(app);
  };
  for (const app of [...apps].sort(byCode)) visit(app, []);
  return ordered;
}

type Sorted<T> = { found: T | undefined; entry: Located<unknown>; now?: string };

/** Xếp một dòng của tệp vào: thêm (trả true), đã có giống hệt, đã có khác (giữ nguyên), hay gói chưa cài. */
function classify<T>(
  plan: Plan,
  { found, entry, now }: Sorted<T>,
  installed: boolean,
  fresh: T,
  text: string,
): boolean {
  if (!installed) plan.skipped.push({ where: entry.where, line: entry.line, text });
  else if (found === undefined) return true;
  else if (equal(found, fresh)) plan.same += 1;
  else plan.kept.push({ where: entry.where, line: entry.line, text: `${text}; đang dùng: ${now}` });
  return false;
}

/** Lệnh ghi và phần xem trước của một tệp không có dòng sai. */
export function planImport(file: ConfigFile, current: ConfigRows, installed: Installed[]): Plan {
  const plan: Plan = { steps: [], kept: [], skipped: [], same: 0 };
  const known = (app: string) => app === CORE_APP || installed.some((row) => row.app === app);
  for (const entry of file.custom_fields) {
    const { row } = entry;
    const found = current.custom_fields.find((f) => f.source === row.source && f.code === row.code);
    const text = fieldText(row, installed);
    const pick = (f: FieldRow) => [f.label, f.kind, f.choices, f.required];
    const now = found && `"${found.label}"${found.required ? ", bắt buộc" : ""}`;
    if (classify(plan, { found: found && pick(found), entry, now }, known(row.app), pick(row), text)) {
      const columns = {
        app: row.app,
        source: row.source,
        code: row.code,
        label: row.label,
        kind: row.kind,
        choices: row.choices,
        required: row.required,
      };
      plan.steps.push({ table: "custom_fields", where: entry.where, line: entry.line, columns, text });
    }
  }
  // Phần chỉnh block trước, giữ thứ tự khai: kiểu, thứ tự của khối thêm chỉ nhận khi khối đã có.
  const overrides = [...file.overrides].sort((a, b) => Number(a.row.kind !== "block") - Number(b.row.kind !== "block"));
  for (const entry of overrides) {
    const { row } = entry;
    const found = current.overrides.find(
      (o) => o.app === row.app && o.item === row.item && o.kind === row.kind && o.target === row.target,
    );
    const text = overrideText(row, installed);
    const now = found && value(found.value);
    if (classify(plan, { found: found?.value, entry, now }, known(row.app), row.value, text)) {
      const columns = { app: row.app, item: row.item, kind: row.kind, target: row.target, value: row.value };
      plan.steps.push({ table: "config_overrides", where: entry.where, line: entry.line, columns, text });
    }
  }
  planApps(plan, file, current, installed);
  return plan;
}

function planApps(plan: Plan, file: ConfigFile, current: ConfigRows, installed: Installed[]) {
  const entries = new Map(file.apps.map((entry) => [entry.row.app, entry]));
  const order = dependencyOrder([...entries.keys()], installed);
  const enabled = (app: string) => entries.get(app)?.row.enabled === true;
  const sequence = [...order.filter(enabled), ...[...order].reverse().filter((app) => !enabled(app))];
  for (const app of sequence) {
    const entry = entries.get(app) as Located<{ app: string; enabled: boolean }>;
    const { enabled: wanted } = entry.row;
    const text = appText(app, wanted, installed);
    const isInstalled = installed.some((row) => row.app === app);
    const now = current.apps[app] ? "bật" : "tắt";
    if (classify(plan, { found: current.apps[app], entry, now }, isInstalled, wanted, text)) {
      // Không có dòng là đang bật; ghi true khi chưa có dòng không đổi gì trên menu, chỉ lưu lựa chọn như bộ cài.
      const note = wanted ? " (đang bật, chỉ lưu lựa chọn)" : "";
      plan.steps.push({
        table: "app_states",
        where: entry.where,
        line: entry.line,
        columns: { app, enabled: wanted },
        text: text + note,
      });
    }
  }
}
