// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần không có React của màn hình "Nhật ký thay đổi" (ADR 0089): truy vấn GraphQL đọc view core.audit_entries bằng
// vai trò tenant_admin (Hasura chỉ trả dòng của đơn vị trong token), điều kiện lọc, so trước và sau thành các trường
// đổi, và lời gọi kiểm của workflow-api (/v1/workflow/audit/verify, /v1/workflow/cases/{id}/seal-check theo
// contracts/workflow-api.openapi.json). AuditPage.tsx và CaseSeal.tsx vẽ.

import { callApi } from "./api";
import { rolesOf } from "./menu";

const ADMIN_ROLE = "tenant_admin";
// Nhật ký luôn có dòng mới: mở lại trang thì hỏi lại máy chủ, không chỉ hiện bản đã nhớ.
export const AUDIT_CONTEXT = { role: ADMIN_ROLE, requestPolicy: "cache-and-network" as const };

/** Mọi quản trị đơn vị đọc được nhật ký của đơn vị mình, kể cả đơn vị con; không cần là quản trị org. */
export const canReadAudit = (accessToken: string | undefined) => rolesOf(accessToken).includes(ADMIN_ROLE);
export const AUDIT_PAGE_SIZE = 50;

export type AuditEntry = {
  id: number;
  at: string;
  table_name: string;
  op: "INSERT" | "UPDATE" | "DELETE";
  row_key: Record<string, unknown> | null;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  /** Bảng có dòng riêng (core.audit_concealed): chỉ biết ai sửa, lúc nào */
  values_hidden: boolean;
  actor: string;
  actor_role: string | null;
  hash: string;
};

export type AuditData = {
  core_audit_entries: AuditEntry[];
  core_audit_entries_aggregate: { aggregate: { count: number } };
};

export type AuditChoicesData = {
  tables: { table_name: string }[];
  actors: { actor: string }[];
};

export const AUDIT_QUERY = `query Audit($where: core_audit_entries_bool_exp!, $limit: Int!, $offset: Int!) {
  core_audit_entries(where: $where, order_by: { id: desc }, limit: $limit, offset: $offset) {
    id at table_name op row_key before after values_hidden actor actor_role hash
  }
  core_audit_entries_aggregate(where: $where) { aggregate { count } }
}`;

// Danh sách cho hai ô lọc: bảng và người sửa đã có trong nhật ký của đơn vị.
export const AUDIT_CHOICES_QUERY = `query AuditChoices {
  tables: core_audit_entries(distinct_on: table_name, order_by: { table_name: asc }) { table_name }
  actors: core_audit_entries(distinct_on: actor, order_by: { actor: asc }, limit: 200) { actor }
}`;

export type AuditFilter = { table: string | null; actor: string | null; from: string | null; to: string | null };

/** Điều kiện `where` của Hasura từ bộ lọc; `from`, `to` là ngày YYYY-MM-DD theo giờ của trình duyệt, tính cả ngày `to`. */
export function auditWhere(filter: AuditFilter): Record<string, unknown> {
  const and: Record<string, unknown>[] = [];
  if (filter.table) and.push({ table_name: { _eq: filter.table } });
  if (filter.actor) and.push({ actor: { _eq: filter.actor } });
  if (filter.from) and.push({ at: { _gte: new Date(`${filter.from}T00:00:00`).toISOString() } });
  if (filter.to) {
    const end = new Date(`${filter.to}T00:00:00`);
    end.setDate(end.getDate() + 1);
    and.push({ at: { _lt: end.toISOString() } });
  }
  return { _and: and };
}

export type FieldChange = { field: string; before: string | null; after: string | null };

/** Giá trị một trường để đọc: chuỗi giữ nguyên, null là không có, còn lại viết dạng JSON. */
export function valueText(value: unknown): string | null {
  if (value === undefined || value === null) return null;
  return typeof value === "string" ? value : JSON.stringify(value);
}

/**
 * Các trường khác nhau giữa trước và sau, theo tên trường. Thêm dòng thì mọi trường có giá trị là "mới"; xóa dòng thì
 * mọi trường có giá trị là "bỏ". Sửa dòng chỉ trả trường đã đổi, để người đọc không phải dò cả dòng.
 */
export function changedFields(entry: Pick<AuditEntry, "before" | "after">): FieldChange[] {
  const before = entry.before ?? {};
  const after = entry.after ?? {};
  const fields = [...new Set([...Object.keys(before), ...Object.keys(after)])].sort();
  return fields
    .map((field) => ({ field, before: valueText(before[field]), after: valueText(after[field]) }))
    .filter((change) => change.before !== change.after);
}

export const OP_LABEL: Record<AuditEntry["op"], string> = { INSERT: "Thêm", UPDATE: "Sửa", DELETE: "Xóa" };

/** Khóa của dòng để đọc, ví dụ "id=5" hay "tenant_id=xa-a, code=CS01". */
export const rowKeyText = (key: AuditEntry["row_key"]) =>
  key
    ? Object.entries(key)
        .map(([name, value]) => `${name}=${valueText(value) ?? ""}`)
        .join(", ")
    : "";

export type AuditCheck = {
  intact: boolean;
  rows: number;
  first: { id: number | null; problem: string; own: boolean } | null;
  checked_at: string;
};

export type SealCheck = { intact: boolean; hash: string; problems: string[]; checked_at: string };

export const verifyAudit = (token: string | undefined) => callApi<AuditCheck>("/v1/workflow/audit/verify", token);

export const checkSeal = (token: string | undefined, id: string) =>
  callApi<SealCheck>(`/v1/workflow/cases/${encodeURIComponent(id)}/seal-check`, token);
