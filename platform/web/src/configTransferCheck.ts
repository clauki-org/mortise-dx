// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Đọc tệp cấu hình giao diện mà quản trị org chọn ở "Nhập cấu hình" (ADR 0075): ba khóa của preset.yaml, chọn phần
// của một tenant gốc, và kiểm từng dòng theo cùng luật với contracts/preset.schema.json cộng hai luật không trùng của
// scripts/preset_config.py. Viết tay chứ không nạp schema lúc chạy: image của giao diện dựng từ platform/web, không có
// contracts/ trong đó. configTransferCheck.test.ts so bộ kiểm này với chính schema trên các ví dụ của contracts/.

import { LineCounter, parseDocument } from "yaml";
import { OVERRIDE_KINDS, type OverrideKind, valueFits } from "./configOverrides";
import type { FieldRow, OverrideRow } from "./configTransfer";
import { CHOICES_MAX, CODE, KINDS, LABEL_MAX } from "./customFields";
import { YAML_11 } from "./yaml11";

/** Một dòng của tệp: vị trí như bộ cài báo (overrides.dmt[2]), số dòng trong tệp, nội dung. */
export type Located<T> = { where: string; line: number; row: T };
export type Problem = { where: string; line: number; shown: string; reason: string };
export type ConfigFile = {
  /** Tenant gốc mà tệp ghi; khác tenant đang đăng nhập thì vẫn áp cho tenant đang đăng nhập */
  tenant: string;
  ignored: string[];
  overrides: Located<OverrideRow>[];
  custom_fields: Located<FieldRow>[];
  apps: Located<{ app: string; enabled: boolean }>[];
  problems: Problem[];
};

const SECTIONS = ["overrides", "custom_fields", "apps"] as const;
const SLUG = /^[a-z0-9]+(-[a-z0-9]+)*$/;
const SOURCE = /^[a-z_][a-z0-9_]*$/;
const OVERRIDE_KEYS = ["app", "item", "kind", "target", "value"];
const FIELD_KEYS = ["app", "source", "code", "label", "kind", "choices", "required"];

type Json = Record<string, unknown>;
const isObject = (value: unknown): value is Json =>
  typeof value === "object" && value !== null && !Array.isArray(value) && !(value instanceof Date);
const isText = (value: unknown) => typeof value === "string" && /\S/.test(value) && [...value].length <= LABEL_MAX;

/** Lỗi của tệp làm không đọc được dòng nào: sai cú pháp, không phải ba khóa, nhiều org. */
export class FileError extends Error {}

function shapeProblems(row: Json, keys: string[], required: string[]): string[] {
  const extra = Object.keys(row).filter((key) => !keys.includes(key));
  const missing = required.filter((key) => !(key in row));
  return [...extra.map((key) => `khóa lạ "${key}"`), ...missing.map((key) => `thiếu "${key}"`)];
}

/** Lỗi của một phần chỉnh, rỗng là đúng; cùng luật với $defs.override của schema. */
export function overrideProblems(row: unknown): string[] {
  if (!isObject(row)) return ["mỗi phần chỉnh phải là một đối tượng"];
  const found = shapeProblems(row, OVERRIDE_KEYS, ["app", "item", "kind", "value"]);
  if ("app" in row && !(typeof row.app === "string" && SLUG.test(row.app))) found.push("app phải là mã gói");
  if ("item" in row && !(typeof row.item === "string" && SLUG.test(row.item))) found.push("item phải là mã mục");
  const kindOk = (OVERRIDE_KINDS as readonly unknown[]).includes(row.kind);
  if ("kind" in row && !kindOk) found.push(`kind phải là một trong ${OVERRIDE_KINDS.join(", ")}`);
  const target = row.target;
  if ("target" in row && !(typeof target === "string" && target.length >= 1 && [...target].length <= 200))
    found.push("target phải là chữ, từ 1 tới 200 ký tự");
  if (kindOk && "value" in row && !valueFits(row.kind as OverrideKind, row.value))
    found.push(`value không đúng dạng của loại ${row.kind}`);
  return found;
}

/** Lỗi của một định nghĩa trường tùy chỉnh; cùng luật với $defs.custom_field của schema. */
export function fieldProblems(row: unknown): string[] {
  if (!isObject(row)) return ["mỗi trường tùy chỉnh phải là một đối tượng"];
  const found = shapeProblems(row, FIELD_KEYS, ["app", "source", "code", "label", "kind"]);
  if ("app" in row && !(typeof row.app === "string" && SLUG.test(row.app))) found.push("app phải là mã gói");
  if ("source" in row && !(typeof row.source === "string" && SOURCE.test(row.source)))
    found.push("source phải là tên GraphQL của bảng");
  if ("code" in row && !(typeof row.code === "string" && CODE.test(row.code)))
    found.push("code gồm chữ thường không dấu, số, gạch dưới, tối đa 40 ký tự");
  if ("label" in row && !isText(row.label)) found.push(`label phải là chữ, tối đa ${LABEL_MAX} ký tự`);
  if ("kind" in row && !(KINDS as readonly unknown[]).includes(row.kind))
    found.push(`kind phải là một trong ${KINDS.join(", ")}`);
  if ("required" in row && typeof row.required !== "boolean") found.push("required phải là true hay false");
  const choices = row.choices;
  if ("choices" in row) {
    const ok =
      Array.isArray(choices) &&
      choices.length >= 1 &&
      choices.length <= CHOICES_MAX &&
      choices.every(isText) &&
      new Set(choices).size === choices.length;
    if (!ok) found.push(`choices là 1 tới ${CHOICES_MAX} lựa chọn khác nhau, mỗi lựa chọn là chữ`);
  }
  if (row.kind === "choice" && !("choices" in row)) found.push("kiểu choice cần choices");
  if (row.kind !== "choice" && "choices" in row) found.push("chỉ kiểu choice có choices");
  return found;
}

/**
 * Tenant gốc mà tệp ghi cho mọi khóa; ưu tiên tenant đang đăng nhập, không thì tệp chỉ được có một tenant. Tệp không có
 * tenant nào là tệp xuất từ org chưa chỉnh gì (`{}`): đọc như tệp của tenant đang đăng nhập, không có dòng nào.
 */
function pickTenant(data: Json, current: string): string {
  const tenants = new Set<string>();
  for (const section of SECTIONS) {
    const value = data[section];
    if (value === undefined || value === null) continue;
    if (!isObject(value))
      throw new FileError(`Khóa ${section} phải xếp theo mã tenant gốc (ví dụ ${section}.${current}).`);
    for (const key of Object.keys(value)) tenants.add(key);
  }
  if (tenants.has(current) || tenants.size === 0) return current;
  if (tenants.size === 1) return [...tenants][0] as string;
  throw new FileError(
    `Tệp có cấu hình của nhiều org (${[...tenants].sort().join(", ")}) mà không có ${current}; chỉ giữ phần của một org.`,
  );
}

const shown = (value: unknown) => JSON.stringify(value) ?? String(value);

/**
 * Đọc và kiểm tệp. YAML 1.1 như PyYAML của bộ cài, nên `yes`, `on` là true ở cả hai nơi. Lỗi cú pháp hay hình dạng
 * của cả tệp ném FileError; lỗi của từng dòng nằm trong problems, kèm vị trí và số dòng để sửa đúng chỗ.
 */
export function readConfigFile(text: string, current: string): ConfigFile {
  const lines = new LineCounter();
  const doc = parseDocument(text, { ...YAML_11, lineCounter: lines, uniqueKeys: true });
  const syntax = doc.errors[0];
  if (syntax)
    throw new FileError(`Tệp không phải YAML hợp lệ, dòng ${syntax.linePos?.[0].line ?? "?"}: ${syntax.message}`);
  // Tệp chỉ có chú thích đọc ra null; coi như không khóa nào.
  const data: unknown = doc.toJS() ?? {};
  if (!isObject(data)) throw new FileError("Tệp phải là các khóa overrides, custom_fields, apps của preset.yaml.");
  const tenant = pickTenant(data, current);
  if (!SLUG.test(tenant)) throw new FileError(`Mã tenant gốc "${tenant}" phải là chữ thường, số, gạch ngang.`);
  const lineOf = (path: (string | number)[]) => {
    const node = doc.getIn(path, true) as { range?: [number, number, number] } | undefined;
    return node?.range ? lines.linePos(node.range[0]).line : 0;
  };
  const result: ConfigFile = {
    tenant,
    ignored: Object.keys(data).filter((key) => !(SECTIONS as readonly string[]).includes(key)),
    overrides: [],
    custom_fields: [],
    apps: [],
    problems: [],
  };
  const fail = (where: string, line: number, value: unknown, reasons: string[]) => {
    if (reasons.length > 0) result.problems.push({ where, line, shown: shown(value), reason: reasons.join("; ") });
    return reasons.length === 0;
  };
  readList(data, "overrides", tenant, lineOf, fail, overrideProblems, (where, line, row) =>
    result.overrides.push({ where, line, row: { target: "", ...(row as Json) } as OverrideRow }),
  );
  readList(data, "custom_fields", tenant, lineOf, fail, fieldProblems, (where, line, row) =>
    result.custom_fields.push({ where, line, row: { choices: null, required: false, ...(row as Json) } as FieldRow }),
  );
  readApps(data, tenant, lineOf, fail, result);
  markDuplicates(result);
  return result;
}

type LineOf = (path: (string | number)[]) => number;
type Fail = (where: string, line: number, value: unknown, reasons: string[]) => boolean;

function readList(
  data: Json,
  section: "overrides" | "custom_fields",
  tenant: string,
  lineOf: LineOf,
  fail: Fail,
  check: (row: unknown) => string[],
  keep: (where: string, line: number, row: unknown) => void,
) {
  const rows = (data[section] as Json | undefined)?.[tenant];
  if (rows === undefined || rows === null) return;
  if (!Array.isArray(rows)) {
    fail(`${section}.${tenant}`, lineOf([section, tenant]), rows, ["phải là danh sách"]);
    return;
  }
  rows.forEach((row, i) => {
    const where = `${section}.${tenant}[${i}]`;
    const line = lineOf([section, tenant, i]);
    if (fail(where, line, row, check(row))) keep(where, line, row);
  });
}

function readApps(data: Json, tenant: string, lineOf: LineOf, fail: Fail, result: ConfigFile) {
  const states = (data.apps as Json | undefined)?.[tenant];
  if (states === undefined || states === null) return;
  if (!isObject(states)) {
    fail(`apps.${tenant}`, lineOf(["apps", tenant]), states, ["phải là các cặp <gói>: true hay false"]);
    return;
  }
  for (const [app, enabled] of Object.entries(states)) {
    const where = `apps.${tenant}.${app}`;
    const line = lineOf(["apps", tenant, app]);
    const reasons = [
      ...(SLUG.test(app) ? [] : ["mã gói phải là chữ thường, số, gạch ngang"]),
      ...(typeof enabled === "boolean" ? [] : ["phải là true hay false"]),
    ];
    if (fail(where, line, enabled, reasons))
      result.apps.push({ where, line, row: { app, enabled: enabled as boolean } });
  }
}

/** Hai luật của problems() trong scripts/preset_config.py: một phần chỉnh, một mã trường chỉ khai một lần. */
function markDuplicates(result: ConfigFile) {
  const seen = new Set<string>();
  for (const { where, line, row } of result.overrides) {
    const key = JSON.stringify([row.app, row.item, row.kind, row.target]);
    if (seen.has(key)) {
      result.problems.push({
        where,
        line,
        shown: shown(row),
        reason: `trùng phần chỉnh ${row.app}/${row.item}/${row.kind} "${row.target}" ở trên`,
      });
    }
    seen.add(key);
  }
  seen.clear();
  for (const { where, line, row } of result.custom_fields) {
    const key = JSON.stringify([row.source, row.code]);
    if (seen.has(key))
      result.problems.push({ where, line, shown: shown(row), reason: `trùng mã ${row.code} của ${row.source} ở trên` });
    seen.add(key);
  }
}
