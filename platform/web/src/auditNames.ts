// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Chữ cho người đọc trên trang "Nhật ký thay đổi" (ADR 0089): nhật ký ghi tên bảng của CSDL ("lược_đồ.bảng"), khóa
// của dòng và mã tài khoản, đều là mã kỹ thuật. Bảng của gói lấy nhãn từ danh mục mà gói khai trên menu (nguồn
// Hasura là "lược_đồ_bảng"), bảng của lõi và platform lấy nhãn cố định ở đây; bảng không có nhãn thì giữ tên gốc.
// Người sửa lấy họ tên từ danh bạ đơn vị (directory.ts). Không có React ở đây để kiểm thử bằng hàm thuần.

import type { Child } from "./catalog";
import type { Directory } from "./directory";
import type { MenuItem } from "./menu";
import { roleLabel } from "./roleLabels";

// Bảng của lõi và platform có gắn nhật ký (core.audit_attach); không có từ nghiệp vụ nào ở đây.
const CORE_TABLES: Record<string, string> = {
  "core.case_deadlines": "Hạn xử lý hồ sơ",
  "core.case_seals": "Niêm phong hồ sơ",
  "core.files": "Tệp tải lên",
  "core.login_policy_changes": "Cách đăng nhập",
  "core.notifications": "Thông báo",
  "core.notification_settings": "Cài đặt thông báo",
  "core.org_branding": "Thương hiệu",
  "core.process_designs": "Thiết kế quy trình",
  "core.push_subscriptions": "Đăng ký thông báo đẩy",
  "core.setup_state": "Thiết lập lần đầu",
  "core.step_authorities": "Phân cấp thẩm quyền",
  "core.tenants": "Đơn vị",
  "core.threshold_rules": "Luật ngưỡng thiết bị",
  "core.user_admin_changes": "Sửa tài khoản",
  "core.users": "Danh bạ người dùng",
  "platform.app_states": "Bật, tắt ứng dụng",
  "platform.assistant_package_drafts": "Bản nháp ứng dụng của trợ lý",
  "platform.assistant_questions": "Câu hỏi gửi trợ lý",
  "platform.config_overrides": "Phần chỉnh giao diện",
  "platform.custom_fields": "Trường tùy chỉnh",
  "platform.file_texts": "Chữ nhận dạng từ tệp",
  "platform.knowledge_documents": "Văn bản của trợ lý",
  "platform.knowledge_passages": "Đoạn văn bản của trợ lý",
  "platform.menu_items": "Menu của ứng dụng",
  "platform.workflow_steps": "Bước của quy trình",
};

// Cột chung của mọi bảng; cột riêng lấy nhãn từ trường của danh mục.
const COMMON_FIELDS: Record<string, string> = {
  tenant_id: "Đơn vị",
  created_at: "Ngày tạo",
  updated_at: "Ngày sửa",
  created_by: "Người tạo",
  created_by_name: "Người tạo",
};

type Node = {
  source?: unknown;
  writes?: unknown;
  fields?: unknown;
  detail?: { children?: Child[]; documents?: { source?: unknown; title?: unknown; fields?: unknown } };
};
export type TableInfo = { label: string; fields: Map<string, string> };
export type TableNames = Map<string, TableInfo>;

/** Nhãn của các bảng mà danh mục trên menu đọc hay ghi, theo tên nguồn Hasura, kèm nhãn các trường của bảng đó. */
export function tableNames(items: MenuItem[]): TableNames {
  const found: TableNames = new Map();
  const visit = (node: Node, label: string) => {
    const fields = new Map<string, string>();
    for (const field of Array.isArray(node.fields) ? node.fields : []) {
      const { name, label: text } = field as { name?: unknown; label?: unknown };
      if (typeof name === "string" && typeof text === "string" && !name.includes(".")) fields.set(name, text);
    }
    for (const source of [node.source, node.writes]) {
      if (typeof source === "string" && !found.has(source)) found.set(source, { label, fields });
    }
    for (const child of node.detail?.children ?? []) visit(child, child.label);
    const documents = node.detail?.documents;
    if (documents && typeof documents.title === "string") visit(documents, documents.title);
  };
  for (const item of items) {
    // Bảng của gói mà không danh mục nào đọc: ít nhất nói được nó thuộc ứng dụng nào. Lược đồ của gói là app_<mã gói>.
    const schema = `app_${item.app.replaceAll("-", "_")}`;
    if (item.app_name && !found.has(schema))
      found.set(schema, { label: `Dữ liệu của ${item.app_name}`, fields: new Map() });
    if (item.component === "catalog" && item.config && typeof item.config === "object") {
      const label = item.app_name ? `${item.label} (${item.app_name})` : item.label;
      visit(item.config as Node, label);
    }
  }
  return found;
}

/** Tên nguồn Hasura của một bảng trong nhật ký: "lược_đồ.bảng" thành "lược_đồ_bảng". */
const sourceOf = (table: string) => table.replace(".", "_");

/** Nhãn của một bảng trong nhật ký; bảng không có nhãn thì giữ tên gốc để vẫn tra được. */
export function tableLabel(names: TableNames, table: string): string {
  const schema = table.split(".")[0] ?? "";
  return CORE_TABLES[table] ?? names.get(sourceOf(table))?.label ?? names.get(schema)?.label ?? table;
}

/** Nhãn của một cột: trường của danh mục, rồi cột chung, không thì tên cột. */
export function fieldLabel(names: TableNames, table: string, field: string): string {
  return names.get(sourceOf(table))?.fields.get(field) ?? COMMON_FIELDS[field] ?? field;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Mã ngẫu nhiên dài không giúp người đọc: chỉ giữ 8 ký tự đầu, đủ để so hai dòng với nhau. */
const shortValue = (value: unknown) => {
  const text = typeof value === "string" ? value : JSON.stringify(value);
  return UUID.test(text) ? `${text.slice(0, 8)}…` : text;
};

/** Khóa của dòng cho người đọc: bỏ đơn vị (trang chỉ có dòng của đơn vị mình), chỉ giữ giá trị. */
export function rowKeyLabel(key: Record<string, unknown> | null): string {
  if (!key) return "";
  return Object.entries(key)
    .filter(([name]) => name !== "tenant_id")
    .map(([, value]) => shortValue(value))
    .join(", ");
}

/**
 * Người sửa: họ tên trong danh bạ nếu là tài khoản của đơn vị; mã tài khoản không có trong danh bạ (đơn vị khác, đã
 * rời) thì rút gọn; dòng do dịch vụ của hệ thống ghi (tên tài khoản CSDL, không phải mã tài khoản) là "Hệ thống".
 */
export function actorLabel(directory: Directory, actor: string, role: string | null): string {
  const name = directory.bySub.get(actor) ?? (UUID.test(actor) ? `Tài khoản ${shortValue(actor)}` : "Hệ thống");
  return role ? `${name} (${roleLabel(role)})` : name;
}
