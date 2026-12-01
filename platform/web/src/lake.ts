// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Phần không có React của trang "Kho dữ liệu" (ADR 0095): gọi lake-api (/v1/lake, contracts/lake-api.openapi.json),
// đổi dòng tổng hợp thành dòng của biểu đồ cột dùng chung (ChartView của bảng điều hành), nhãn tiếng Việt. Tenant và
// quyền do lake-api lấy từ token; trang chỉ chọn bảng, phạm vi, khoảng ngày. LakePage.tsx vẽ.

import { callApi } from "./api";
import type { Chart, Row } from "./dashboardConfig";

export type Scope = "own" | "children";
export type AggregateInfo = {
  name: string;
  label: string;
  period: "day" | "month";
  columns: { name: string; label: string }[];
};
export type Catalog = { tenant: string; children: string[]; aggregates: AggregateInfo[]; archive: boolean };
export type AggregateRows = {
  name: string;
  rows: Row[];
  truncated: boolean;
  files: { tenant: string; built_at: string; sha256: string }[];
};
export type ArchiveSource = { source: string; files: number; hidden: boolean };
export type ArchiveRow = {
  key: string;
  at: string;
  row: string | null;
  row_hash: string;
  row_ok: boolean;
  file: string;
};
export type ArchiveFile = { id: number; object_key: string; sha256: string; created_at: string };
export type ArchiveRows = { source: string; page: number; more: boolean; rows: ArchiveRow[]; files: ArchiveFile[] };
export type FileCheck = { id: number; object_key: string; sha256: string; ok: boolean; problem: string | null };

export const ARCHIVE_PAGE_SIZE = 50;
const DEFAULT_DAYS = 90;

export const fetchCatalog = (token: string | undefined) => callApi<Catalog>("/v1/lake/catalog", token);

export const fetchAggregate = (token: string | undefined, name: string, scope: Scope, from: string, to: string) =>
  callApi<AggregateRows>(
    `/v1/lake/aggregates/${encodeURIComponent(name)}?${new URLSearchParams({ scope, from, to })}`,
    token,
  );

export const fetchSources = (token: string | undefined) => callApi<ArchiveSource[]>("/v1/lake/archive/sources", token);

export const fetchArchive = (token: string | undefined, source: string, page: number) =>
  callApi<ArchiveRows>(
    `/v1/lake/archive/rows?${new URLSearchParams({ source, page: String(page), size: String(ARCHIVE_PAGE_SIZE) })}`,
    token,
  );

export const checkFile = (token: string | undefined, id: number) =>
  callApi<FileCheck>(`/v1/lake/archive/files/${id}/check`, token);

const isoDay = (date: Date) => date.toISOString().slice(0, 10);

/**
 * Khoảng mặc định: 90 ngày tới ngày mai theo UTC. Ngày của bảng tổng hợp theo giờ địa phương, sớm hơn UTC, nên tới
 * hôm nay theo UTC thì buổi tối số của hôm nay giờ Việt Nam bị lọc mất.
 */
export function defaultRange(now = new Date()): { from: string; to: string } {
  const from = new Date(now.getTime() - DEFAULT_DAYS * 86_400_000);
  return { from: isoDay(from), to: isoDay(new Date(now.getTime() + 86_400_000)) };
}

export const PERIOD_LABEL = { day: "Ngày", month: "Tháng" } as const;

/** Nhãn của nguồn dòng gốc: số đo, hay `closed:<gói>/<bảng>` thành "Bản ghi đã đóng: <gói>/<bảng>". */
export const sourceLabel = (source: string) =>
  source === "readings" ? "Số đo thiết bị" : `Bản ghi đã đóng: ${source.replace(/^closed:/, "")}`;

/**
 * Dòng của biểu đồ: cộng cột `n` (số lần đo, số bản ghi, số thay đổi) theo kỳ khi xem đơn vị mình, theo đơn vị khi
 * xem đơn vị con, để tỉnh thấy ngay các xã khác nhau thế nào. Thứ tự theo kỳ hay theo mã đơn vị.
 */
export function chartRows(rows: Row[], period: AggregateInfo["period"], scope: Scope): Row[] {
  const by = scope === "children" ? "tenant_id" : period;
  const sums = new Map<string, number>();
  for (const row of rows) {
    const group = String(row[by] ?? "");
    sums.set(group, (sums.get(group) ?? 0) + Number(row.n ?? 0));
  }
  return [...sums.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([group, n]) => ({ group, n }));
}

export function chartOf(info: AggregateInfo, scope: Scope): Chart {
  const count = info.columns.find((column) => column.name === "n")?.label ?? "Số";
  return {
    type: "bar",
    x: { column: "group", label: scope === "children" ? "Đơn vị" : PERIOD_LABEL[info.period] },
    y: [{ column: "n", label: count, color: "blue" }],
  };
}

/** Mã băm rút gọn để đọc nhanh; bản đủ nằm trong title của ô. */
export const shortHash = (hash: string) => `${hash.slice(0, 12)}…`;
