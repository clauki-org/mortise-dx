// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Trang "Phân cấp thẩm quyền" (ADR 0086): câu đọc, câu ghi core.step_authorities qua Hasura với vai trò tenant_admin,
// và các hàm thuần để nhóm dòng theo đơn vị, theo bước, và viết câu xác nhận. Hasura chỉ trả dòng của tenant con của
// người hỏi và chỉ cho ghi role, above; CSDL từ chối vai trò ngoài `choices` mà gói khai. Phần vẽ ở AuthoritiesPage.tsx.

import type { CombinedError } from "urql";
import { formatNumber } from "./format";

/** Một dòng của bảng phân cấp ở một tenant con. Hasura trả numeric dạng số hay chuỗi tùy cấu hình, nên đọc qua Number. */
export type AuthorityRow = {
  tenant_id: string;
  app: string;
  process: string;
  step: string;
  title: string | null;
  rule: string;
  variable: string | null;
  above: number | string | null;
  role: string;
  scope: "tenant" | "parent";
  default_role: string | null;
  default_above: number | string | null;
  choices: string[] | null;
  tenant: { name: string } | null;
};

export type AuthoritiesData = { core_step_authorities: AuthorityRow[] };

// Khai ở mức module: urql so context theo tham chiếu, một đối tượng mới mỗi lần vẽ thì truy vấn chạy lại mãi.
export const AUTHORITY_CONTEXT = { role: "tenant_admin", additionalTypenames: ["core_step_authorities"] };

export const AUTHORITIES_QUERY = `query {
  core_step_authorities(order_by: [{ tenant_id: asc }, { process: asc }, { step: asc }, { above: asc_nulls_first }]) {
    tenant_id app process step title rule variable above role scope default_role default_above choices
    tenant { name }
  }
}`;

// Cùng điều kiện lọc với quyền select của Hasura: có ít nhất một dòng là người này sửa được bảng của một tenant con.
export const AUTHORITY_PROBE = "query { core_step_authorities(limit: 1) { tenant_id } }";
export type ProbeData = { core_step_authorities: { tenant_id: string }[] };

export const SET_AUTHORITY = `mutation SetAuthority($tenant: String!, $process: String!, $step: String!, $rule: String!,
    $role: String!, $above: numeric) {
  update_core_step_authorities_by_pk(
    pk_columns: { tenant_id: $tenant, process: $process, step: $step, rule: $rule }
    _set: { role: $role, above: $above }
  ) { tenant_id process step rule role above }
}`;

/**
 * Hiện trang trên menu khi nào: có vai trò tenant_admin và Hasura trả ít nhất một dòng, tức đúng luật của quyền
 * (tenant của dòng có cha là tenant trong token). Chỉ để hiện hay ẩn; quyền thật do Hasura kiểm.
 */
export function canEditAuthorities(roles: string[], probe: ProbeData | undefined): boolean {
  return roles.includes("tenant_admin") && (probe?.core_step_authorities.length ?? 0) > 0;
}

export type Unit = { tenant: string; name: string };

/** Các tenant con có dòng, theo tên. */
export function unitsOf(rows: AuthorityRow[]): Unit[] {
  const names = new Map<string, string>();
  for (const row of rows) names.set(row.tenant_id, row.tenant?.name ?? row.tenant_id);
  return [...names].map(([tenant, name]) => ({ tenant, name })).sort((a, b) => a.name.localeCompare(b.name, "vi"));
}

export type Step = { key: string; app: string; process: string; step: string; title: string; rows: AuthorityRow[] };

/** Các bước có dòng của một tenant, mỗi bước kèm dòng gốc trước rồi các dòng ngưỡng theo ngưỡng tăng dần. */
export function stepsOf(rows: AuthorityRow[], tenant: string): Step[] {
  const steps = new Map<string, Step>();
  for (const row of rows.filter((candidate) => candidate.tenant_id === tenant)) {
    const key = `${row.process}/${row.step}`;
    const step = steps.get(key) ?? {
      key,
      app: row.app,
      process: row.process,
      step: row.step,
      title: row.title ?? row.step,
      rows: [],
    };
    step.rows.push(row);
    steps.set(key, step);
  }
  for (const step of steps.values()) step.rows.sort((a, b) => numberOf(a.above, -1) - numberOf(b.above, -1));
  return [...steps.values()];
}

const numberOf = (value: number | string | null, missing: number) => (value === null ? missing : Number(value));

// Vai trò của lõi (token, ADR 0015); vai trò khác do gói đặt thì hiện đúng mã, vì platform không biết tên nghiệp vụ.
const CORE_ROLES: Record<string, string> = {
  manager: "Người duyệt",
  tenant_admin: "Quản trị đơn vị",
  user: "Cán bộ",
  rollup_reader: "Người đọc tổng hợp",
};

/** Tên vai trò cho người đọc; dòng `parent` giao cho người của đơn vị cha (ADR 0029). */
export function roleLabel(role: string, scope: AuthorityRow["scope"]): string {
  const label = CORE_ROLES[role] ?? role;
  return scope === "parent" ? `${label} của đơn vị cha` : label;
}

/**
 * Dòng áp cho hồ sơ nào, theo luật chọn dòng của workflow-api (ADR 0028). Biến đem so là tên kỹ thuật trong quy trình
 * và gói không khai nhãn cho nó, nên câu chỉ nói ngưỡng; tên bước ở đầu khung đã cho biết hồ sơ loại gì.
 */
export function ruleText(row: AuthorityRow): string {
  if (row.above === null) return "Hồ sơ không vượt ngưỡng nào";
  return `Hồ sơ vượt ngưỡng ${formatNumber(Number(row.above))}, hay chưa có số để so`;
}

/** Bước này thuộc ứng dụng nào; quy trình mẫu của nền tảng (gói "core") không thuộc ứng dụng nào. */
export function appText(app: string, names: Map<string, string>): string {
  return app === "core" ? "Quy trình mẫu của nền tảng" : `Ứng dụng ${names.get(app) ?? app}`;
}

/** Dòng đang đúng mặc định gói khai; null khi bộ cài chưa ghi mặc định (dòng nạp trước ADR 0086, chưa cài lại gói). */
export function isDefault(row: AuthorityRow): boolean | null {
  if (row.default_role === null) return null;
  return row.role === row.default_role && numberOf(row.above, -1) === numberOf(row.default_above, -1);
}

/** Vai trò chọn được: danh sách gói khai; gói chưa khai thì không đổi được, chỉ còn vai trò hiện tại. */
export function optionsOf(row: AuthorityRow): string[] {
  return row.choices ?? [row.role];
}

export type Change = { row: AuthorityRow; role: string; above: number | string | null };

/**
 * Câu xác nhận nói đúng điều xảy ra: workflow-api ghi vai trò vào hồ sơ lúc lập (biến authority_<bước>), nên hồ sơ đã
 * lập giữ vai trò chọn lúc đó, có thể khác cả vai trò hiện tại của dòng. Bước đọc bảng luôn cần OTP (ADR 0028).
 */
export function effectText(unit: string, step: string, change: Change): string[] {
  const { row } = change;
  const before = roleLabel(row.role, row.scope);
  const after = roleLabel(change.role, row.scope);
  const lines = [`${unit}, bước "${step}", dòng "${ruleText(row)}": từ ${before} sang ${after}.`];
  if (numberOf(change.above, -1) !== numberOf(row.above, -1)) {
    lines.push(`Ngưỡng của dòng đổi từ ${formatNumber(Number(row.above))} về ${formatNumber(Number(change.above))}.`);
  }
  lines.push(
    `Hồ sơ lập từ lúc lưu theo dòng mới. Hồ sơ đã lập trước đó, kể cả hồ sơ chưa tới bước này, giữ vai trò đã chọn lúc lập hồ sơ.`,
    "Hoàn thành bước này cần đăng nhập có OTP: tài khoản nhận bước mà chưa phải nhập OTP thì báo quản trị của đơn vị có " +
      'tài khoản đó bật ô "Bắt tài khoản này nhập OTP khi đăng nhập" ở trang Người dùng.',
  );
  return lines;
}

/** Lời từ chối của CSDL hay Hasura, viết lại cho người đọc khi là ràng buộc đã biết. */
export function refusalOf(error: CombinedError | undefined): string | null {
  const message = error?.graphQLErrors[0]?.message;
  if (!message) return error ? "Không gửi được yêu cầu; thử lại sau ít phút." : null;
  if (message.includes("step_authorities_choices")) return "Gói không cho chọn vai trò này ở dòng này.";
  return message;
}
