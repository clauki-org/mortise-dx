// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Nhóm "Hồ sơ" của trang tìm chung (ADR 0093): hồ sơ người xem đã lập, tìm theo tên và dòng thông tin qua
// GET /v1/workflow/cases?q= với đúng luật thấy của trang theo dõi (ADR 0032). Chỉ hỏi các quy trình của mục theo dõi
// hồ sơ người xem thấy trên menu, để mỗi kết quả có trang mở được. Phần không có React; SearchCases.tsx vẽ.

import { callApi } from "./api";
import type { CaseSummary, CasesConfig } from "./cases";
import { itemPath, type MenuItem } from "./menu";

export type CaseHits = { total: number; items: CaseSummary[]; partial?: boolean };

const SLUG = /^[a-z0-9]+(-[a-z0-9]+)*$/;

const processesOf = (entry: MenuItem) => {
  const processes = (entry.config as CasesConfig | null)?.processes;
  return Array.isArray(processes)
    ? processes.filter((process) => typeof process === "string" && SLUG.test(process))
    : [];
};

/** Mục theo dõi hồ sơ người xem thấy; mục bị quản trị org ẩn thì không tìm, như danh mục. */
export const caseEntries = (items: MenuItem[]) =>
  items.filter((entry) => entry.component === "cases" && !entry.hidden && processesOf(entry).length > 0);

/** Quy trình của mọi mục theo dõi, mỗi quy trình một lần; workflow-api nhận tối đa 20. */
export const caseProcesses = (entries: MenuItem[]) => [...new Set(entries.flatMap(processesOf))].slice(0, 20);

/** Trang một hồ sơ: mục theo dõi đầu tiên có quy trình của hồ sơ, theo thứ tự menu. */
export function casePath(entries: MenuItem[], item: CaseSummary): string | undefined {
  const entry = entries.find((candidate) => processesOf(candidate).includes(item.process));
  return entry ? `${itemPath(entry)}/${encodeURIComponent(item.id)}` : undefined;
}

export function searchCases(token: string | undefined, processes: string[], q: string, limit: number) {
  const query = new URLSearchParams(processes.map((process) => ["process", process]));
  // workflow-api nhận tối đa 200 ký tự; cắt ở đây để câu dán dài không làm riêng nhóm này báo lỗi.
  query.set("q", q.slice(0, 200));
  query.set("state", "all");
  query.set("limit", String(limit));
  return callApi<CaseHits>(`/v1/workflow/cases?${query}`, token);
}
