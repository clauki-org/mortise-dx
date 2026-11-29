// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Xuất cấu hình giao diện của org từ trang "Ứng dụng" (ADR 0075): đọc ba bảng (phần chỉnh, trường tùy chỉnh, gói bật
// tắt) qua GraphQL bằng vai trò tenant_admin rồi ghi ra ba khóa của preset.yaml, cùng dạng và thứ tự với
// sections() trong scripts/preset_config.py, để tệp dán thẳng vào mẫu cài được. Đọc tệp ở configTransferCheck.ts,
// so với CSDL và thứ tự ghi ở configTransferPlan.ts, giao diện ở ConfigTransfer.tsx. Không có React ở đây.

import { stringify } from "yaml";
import { PACKAGE_STATE_TYPENAME } from "./apps";
import { CUSTOM_FIELDS_TYPENAME } from "./customFields";
import { YAML_11 } from "./yaml11";

export type OverrideRow = { app: string; item: string; kind: string; target: string; value: unknown };
export type FieldRow = {
  app: string;
  source: string;
  code: string;
  label: string;
  kind: string;
  choices: string[] | null;
  required: boolean;
};
/** Ba bảng của tenant gốc, cùng dạng dòng mà scripts/preset-config.py đọc từ CSDL. */
export type ConfigRows = { overrides: OverrideRow[]; custom_fields: FieldRow[]; apps: Record<string, boolean> };
export type Installed = { app: string; name: string; requires: string[] };

export type ExportData = {
  platform_config_overrides: OverrideRow[];
  platform_custom_fields: FieldRow[];
  platform_app_states: { app: string; enabled: boolean }[];
  platform_apps_by_tenant: Installed[];
};

// Bảng gốc, không phải view: quyền tenant_admin chỉ trả dòng của tenant gốc trong token. Trạng thái gói đọc từ
// app_states chứ không từ apps_by_tenant, vì view coi gói không có dòng là đang bật; bộ xuất chỉ ghi dòng có thật.
// Trường tùy chỉnh xếp theo bảng, lúc tạo, mã như câu EXPORT của scripts/preset-config.py.
export const EXPORT_QUERY = `query ConfigExport {
  platform_config_overrides { app item kind target value }
  platform_custom_fields(order_by: [{ source: asc }, { created_at: asc }, { code: asc }]) {
    app source code label kind choices required
  }
  platform_app_states { app enabled }
  platform_apps_by_tenant(order_by: { name: asc }) { app name requires }
}`;

// Kiểu mà lệnh ghi trả về; menu, danh sách gói và trường tùy chỉnh đọc lại sau khi nhập, không phải tải lại trang.
export const TRANSFER_CONTEXT = {
  role: "tenant_admin",
  requestPolicy: "network-only" as const,
  additionalTypenames: ["platform_config_overrides", CUSTOM_FIELDS_TYPENAME, PACKAGE_STATE_TYPENAME],
};

/** Mục mẫu của lõi (scripts/core-menu.yaml) không có trong platform.apps mà vẫn nhận phần chỉnh. */
export const CORE_APP = "core";

// Dòng chú thích scripts/preset_config.py viết trước ba khóa; tệp mở đầu bằng đúng dòng này thì dán vào cuối
// preset.yaml ra đúng văn bản `make preset-export` ghi.
export const MARKER = "# Cấu hình giao diện của org; `make preset-export` ghi lại các khóa dưới đây (ADR 0075).";

export const rowsOf = (data: ExportData): ConfigRows => ({
  overrides: data.platform_config_overrides,
  custom_fields: data.platform_custom_fields,
  apps: Object.fromEntries(data.platform_app_states.map((row) => [row.app, row.enabled])),
});

/** So theo mã ký tự như sorted() của Python; localeCompare xếp khác và làm tệp lệch với bộ xuất của máy chủ. */
export const byCode = (a: string, b: string) => (a < b ? -1 : a > b ? 1 : 0);

const byKeys = (a: OverrideRow, b: OverrideRow) =>
  byCode(a.app, b.app) || byCode(a.item, b.item) || byCode(a.kind, b.kind) || byCode(a.target, b.target);

/** Khóa của đối tượng xếp theo tên (canonical() của Python): cùng dòng trong CSDL luôn ra cùng văn bản. */
export function canonical(value: unknown): unknown {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return value;
  const entries = Object.entries(value as Record<string, unknown>).sort(([a], [b]) => byCode(a, b));
  return Object.fromEntries(entries.map(([key, item]) => [key, canonical(item)]));
}

/** Gói có dòng cấu hình mà bản cài này không còn cài; bộ xuất bỏ các dòng đó như make preset-export. */
export function uninstalled(rows: ConfigRows, installed: Installed[]): string[] {
  const known = new Set([CORE_APP, ...installed.map((row) => row.app)]);
  const apps = [...rows.overrides, ...rows.custom_fields].map((row) => row.app).concat(Object.keys(rows.apps));
  return [...new Set(apps.filter((app) => !known.has(app)))].sort(byCode);
}

/** Ba khóa của preset.yaml cho một tenant gốc; khóa rỗng bị bỏ như sections() của Python. */
export function sectionsOf(rows: ConfigRows, tenant: string, installed: Installed[]): Record<string, unknown> {
  const skipped = new Set(uninstalled(rows, installed));
  const overrides = rows.overrides
    .filter((row) => !skipped.has(row.app))
    .sort(byKeys)
    .map((row) => ({
      app: row.app,
      item: row.item,
      kind: row.kind,
      ...(row.target ? { target: row.target } : {}),
      value: canonical(row.value),
    }));
  // Thứ tự do câu truy vấn đặt (bảng, lúc tạo, mã): đó là thứ tự trường hiện trên giao diện.
  const fields = rows.custom_fields
    .filter((row) => !skipped.has(row.app))
    .map((row) => ({
      app: row.app,
      source: row.source,
      code: row.code,
      label: row.label,
      kind: row.kind,
      ...(row.choices !== null ? { choices: row.choices } : {}),
      ...(row.required ? { required: true } : {}),
    }));
  const names = Object.keys(rows.apps)
    .filter((app) => !skipped.has(app))
    .sort(byCode);
  const apps = Object.fromEntries(names.map((app) => [app, rows.apps[app]]));
  const result: Record<string, unknown> = {};
  if (overrides.length > 0) result.overrides = { [tenant]: overrides };
  if (fields.length > 0) result.custom_fields = { [tenant]: fields };
  if (names.length > 0) result.apps = { [tenant]: apps };
  return result;
}

/**
 * Văn bản của tệp xuất. YAML 1.1 như PyYAML của bộ xuất (yaml11.ts): chữ `yes`, `on` được đặt trong nháy để đọc lại
 * vẫn là chữ.
 * Không gập dòng: PyYAML gập chuỗi dài hơn khoảng 110 cột ở chỗ khác thư viện này, nên nhãn rất dài có thể xuống
 * dòng khác `make preset-export`; giá trị đọc ra như nhau.
 */
export function exportText(sections: Record<string, unknown>): string {
  const body = Object.keys(sections).length > 0 ? stringify(sections, YAML_OUT) : "{}\n";
  return `${MARKER}\n${body}`;
}

const YAML_OUT = { ...YAML_11, lineWidth: 0, singleQuote: true };

export const exportName = (tenant: string) => `cau-hinh-${tenant}.yaml`;
