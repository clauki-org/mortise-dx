// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần không có React của màn hình "Giám sát trợ lý" (ADR 0091): truy vấn GraphQL đọc platform.assistant_runs bằng vai
// trò tenant_admin (Hasura chỉ trả dòng của đơn vị trong token), điều kiện lọc, các ngày của khoảng lọc và câu đếm theo
// ngày, theo kết quả, cùng nhãn tiếng Việt của loại, kết quả và mã lý do. Bảng không có câu hỏi hay câu trả lời nên
// màn hình cũng không. AssistantRunsPage.tsx vẽ.

import { rolesOf } from "./menu";

const ADMIN_ROLE = "tenant_admin";
// Lượt hỏi mới đến liên tục: mở lại trang thì hỏi lại máy chủ, không chỉ hiện bản đã nhớ.
export const RUNS_CONTEXT = { role: ADMIN_ROLE, requestPolicy: "cache-and-network" as const };
export const RUNS_PAGE_SIZE = 50;
// Mỗi ngày ba câu đếm trong một yêu cầu; giới hạn để một yêu cầu không thành hàng trăm câu đếm.
export const MAX_DAYS = 31;
const DEFAULT_DAYS = 7;

/** Mọi quản trị đơn vị xem được lượt hỏi của đơn vị mình, kể cả đơn vị con; không cần là quản trị org. */
export const canMonitorAssistant = (accessToken: string | undefined) => rolesOf(accessToken).includes(ADMIN_ROLE);

export const KINDS = ["documents", "data", "drafts"] as const;
export const OUTCOMES = ["answered", "refused", "error"] as const;
export type Kind = (typeof KINDS)[number];
export type Outcome = (typeof OUTCOMES)[number];

export const KIND_LABEL: Record<Kind, string> = {
  documents: "Hỏi văn bản",
  data: "Hỏi dữ liệu",
  drafts: "Soạn ứng dụng",
};
export const OUTCOME_LABEL: Record<Outcome, string> = { answered: "Trả lời", refused: "Từ chối", error: "Lỗi" };
export const REASON_LABEL: Record<string, string> = {
  no_evidence: "Không đủ căn cứ trong văn bản",
  model_declined: "Mô hình nói không trả lời được",
  unverified: "Câu trả lời không qua bước kiểm",
  guard: "Câu truy vấn bị chặn",
  hasura: "Ngoài quyền dữ liệu",
  rules_k1: "Hỏi lại vì chưa rõ phạm vi",
  rules_k2: "Ngoài phạm vi tài khoản",
  rules_k3: "Câu hỏi chưa hỗ trợ",
  partial_draft: "Bản nháp dùng được một phần",
  invalid_draft: "Bản nháp không dùng được",
  unexpected: "Lỗi không lường trước",
  upstream_error: "Dịch vụ phía sau trả lỗi",
  unavailable: "Mô hình chưa sẵn sàng hay đang bận",
  timeout: "Quá giờ",
};

export type Run = {
  id: string;
  ran_at: string;
  asked_by: string;
  kind: Kind;
  outcome: Outcome;
  reason_code: string | null;
  model: string | null;
  model_provider: string | null;
  duration_ms: number;
};

export type RunsData = {
  platform_assistant_runs: Run[];
  platform_assistant_runs_aggregate: { aggregate: { count: number } };
};

export const RUNS_QUERY = `query AssistantRuns($where: platform_assistant_runs_bool_exp!, $limit: Int!, $offset: Int!) {
  platform_assistant_runs(where: $where, order_by: { ran_at: desc }, limit: $limit, offset: $offset) {
    id ran_at asked_by kind outcome reason_code model model_provider duration_ms
  }
  platform_assistant_runs_aggregate(where: $where) { aggregate { count } }
}`;

export type RunFilter = { kind: Kind | null; outcome: Outcome | null; from: string; to: string };

const pad = (value: number) => String(value).padStart(2, "0");
/** Ngày YYYY-MM-DD theo giờ của trình duyệt. */
export const localDay = (date: Date) => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
const startOf = (day: string) => new Date(`${day}T00:00:00`);
const nextDay = (day: string) => {
  const date = startOf(day);
  date.setDate(date.getDate() + 1);
  return localDay(date);
};

/** Bộ lọc mặc định: bảy ngày gần nhất, tính cả hôm nay. */
export function defaultFilter(today = new Date()): RunFilter {
  const from = new Date(today);
  from.setDate(from.getDate() - (DEFAULT_DAYS - 1));
  return { kind: null, outcome: null, from: localDay(from), to: localDay(today) };
}

const range = (from: string, to: string) => ({
  ran_at: { _gte: startOf(from).toISOString(), _lt: startOf(nextDay(to)).toISOString() },
});

/** Điều kiện `where` của danh sách; `from`, `to` là ngày theo giờ của trình duyệt, tính cả ngày `to`. */
export function runsWhere(filter: RunFilter): Record<string, unknown> {
  const and: Record<string, unknown>[] = [range(filter.from, filter.to)];
  if (filter.kind) and.push({ kind: { _eq: filter.kind } });
  if (filter.outcome) and.push({ outcome: { _eq: filter.outcome } });
  return { _and: and };
}

/** Các ngày của khoảng lọc, mới nhất trước; quá MAX_DAYS thì chỉ lấy MAX_DAYS ngày cuối. Khoảng ngược thì rỗng. */
export function daysOf(filter: Pick<RunFilter, "from" | "to">): string[] {
  const days: string[] = [];
  for (let day = filter.to; day >= filter.from && days.length < MAX_DAYS; ) {
    days.push(day);
    const date = startOf(day);
    date.setDate(date.getDate() - 1);
    day = localDay(date);
  }
  return days;
}

/** Khoảng lọc dài hơn MAX_DAYS: ô số và bảng theo ngày chỉ tính các ngày cuối, danh sách vẫn tính cả khoảng. */
export const isTruncated = (filter: Pick<RunFilter, "from">, days: string[]) =>
  days.length === MAX_DAYS && (days.at(-1) ?? "") > filter.from;

const alias = (index: number, outcome: Outcome) => `d${index}_${outcome}`;

/** Một yêu cầu đếm số lượt của từng ngày theo từng kết quả; Hasura không có GROUP BY nên mỗi ô một câu đếm. */
export function dailyQuery(days: string[]): string {
  const cells = days.flatMap((_, index) => OUTCOMES.map((outcome) => alias(index, outcome)));
  const variables = cells.map((name) => `$${name}: platform_assistant_runs_bool_exp!`).join(", ");
  const counts = cells
    .map((name) => `${name}: platform_assistant_runs_aggregate(where: $${name}) { aggregate { count } }`)
    .join("\n  ");
  return `query AssistantRunDays(${variables}) {\n  ${counts}\n}`;
}

/** Biến của dailyQuery: lọc loại như danh sách, không lọc kết quả vì mỗi kết quả là một cột. */
export function dailyVariables(filter: RunFilter, days: string[]): Record<string, unknown> {
  const variables: Record<string, unknown> = {};
  days.forEach((day, index) => {
    for (const outcome of OUTCOMES) {
      const and: Record<string, unknown>[] = [range(day, day), { outcome: { _eq: outcome } }];
      if (filter.kind) and.push({ kind: { _eq: filter.kind } });
      variables[alias(index, outcome)] = { _and: and };
    }
  });
  return variables;
}

export type DayCounts = { day: string; total: number } & Record<Outcome, number>;
type Counted = Record<string, { aggregate: { count: number } } | undefined>;

export function dailyCounts(days: string[], data: Counted): DayCounts[] {
  return days.map((day, index) => {
    const row = { day, total: 0 } as DayCounts;
    for (const outcome of OUTCOMES) {
      row[outcome] = data[alias(index, outcome)]?.aggregate.count ?? 0;
      row.total += row[outcome];
    }
    return row;
  });
}

/** Tổng của cả khoảng theo từng kết quả, cho các ô số trên đầu trang. */
export function totals(rows: DayCounts[]): Record<Outcome | "total", number> {
  const sum = { total: 0, answered: 0, refused: 0, error: 0 };
  for (const row of rows) {
    for (const key of ["total", ...OUTCOMES] as const) sum[key] += row[key];
  }
  return sum;
}

export const reasonText = (code: string | null) => (code ? (REASON_LABEL[code] ?? code) : null);
